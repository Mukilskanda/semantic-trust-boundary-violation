"""Corroborate a bounded motion report using two receiver-owned sensor records."""
from copy import deepcopy
from dataclasses import dataclass
from math import dist, isfinite

from cp.motion_claim import MotionObservation, motion_context
from cp.track_continuity import TrackFrame, positive_motion
from simulation import Receiver
from trust_engine.decision_engine import TrustDecisionEngine


def motion_report(message):
    return message.get("event") in ("The tracked vehicle remained stationary.",
                                    "The tracked vehicle was moving.")


def standalone_motion(message):
    from bridges.message_adapter import kinematics_only_cam
    return motion_report(message) and kinematics_only_cam({k: v for k, v in message.items() if k != "event"})


def observe_motion(message, observation):
    timestamp = message.get("timestamp")
    if (not isinstance(observation, MotionObservation) or not isinstance(timestamp, (int, float))
            or message.get("cam", {}).get("generation_delta_time") != timestamp):
        return ("UNKNOWN", {"reason": "missing or mismatched motion time"}), ""
    if any(not isinstance(point, tuple) or len(point) != 2 for point in (observation.start, observation.end)):
        return ("UNKNOWN", {"reason": "invalid track coordinates"}), ""
    try:
        return motion_context(message["event"], observation, timestamp)
    except (TypeError, OverflowError):
        return ("UNKNOWN", {"reason": "invalid track values"}), ""


@dataclass(frozen=True)
class VerifiedTrack:
    """Produced by the receiver's authenticated sensor adapter.

    The adapter resolves physical sensor identity and vehicle association in a
    common coordinate frame. These identifiers never come from the CAM.
    """
    sensor: str
    vehicle: str
    observation: MotionObservation


@dataclass(frozen=True)
class TrackHistory:
    """The original sensor's intermediate samples, retrieved for this request."""
    sensor: str
    vehicle: str
    frames: tuple[TrackFrame, ...]


class MotionReceiver:
    def __init__(self, pipeline, send_request, *, timeout_ms=5000, allow_positive_motion=False):
        self.pipeline = pipeline
        self.allow_positive_motion = allow_positive_motion
        self.receiver = Receiver(send_request, self._verify, timeout_ms)
        self.pending = {}
        self.conflicts = set()

    def receive(self, message, primary, *, now_ms):
        if not standalone_motion(message):
            raise ValueError("Expected a standalone motion report")
        if "_validation_assessment" in message:
            raise ValueError("Expected an unvalidated report")
        if not isinstance(primary, VerifiedTrack) or not isinstance(primary.observation, MotionObservation):
            raise ValueError("Expected a receiver-owned track")
        timestamp = message.get("timestamp")
        if (not isinstance(timestamp, (int, float)) or not isfinite(now_ms)
                or not 0 <= now_ms - timestamp <= 250):
            return {"decision": "IGNORE", "reason": "STALE_REPORT"}
        report = deepcopy(message)
        result = self.pipeline.run([report], motion_observation=primary.observation)
        decision = result["final_trust_decision"]
        if decision.trust_level.value == "ACCEPT":
            raise RuntimeError("Motion report bypassed corroboration")
        key = None

        def register(request_id):
            nonlocal key
            key = request_id
            self.pending[key] = (report, primary, result)

        try:
            return self.receiver.receive(decision, {"event": report["event"]},
                                         site=(primary.vehicle, primary.observation.start_ms,
                                               primary.observation.end_ms), now_ms=now_ms,
                                         on_registered=register)
        except Exception:
            self.pending.pop(key, None)
            self.conflicts.discard(key)
            raise

    def _verify(self, request, secondary, now_ms):
        pending = self.pending.get(request.request_id)
        if pending is None or request.request_id in self.conflicts:
            return None
        report, primary, result = pending
        if not isinstance(secondary, (TrackHistory, VerifiedTrack)):
            return None
        if not all(isinstance(name, str) and name.strip()
                   for name in (primary.sensor, secondary.sensor, primary.vehicle, secondary.vehicle)):
            return None
        if (primary.vehicle != secondary.vehicle
                or not result["b1"]["valid"] or not result["b2"]["validation_valid"]
                or not result["fusion"]["details"].get("motion_deferred")):
            return None
        if isinstance(secondary, TrackHistory):
            if (not self.allow_positive_motion or report["event"] != "The tracked vehicle was moving."
                    or primary.sensor != secondary.sensor or not isinstance(secondary.frames, tuple)):
                return None
            evidence = positive_motion(primary.observation, secondary.frames)
            if not evidence:
                return None
            check = observe_motion(report, primary.observation)[0]
            if check[0] != "CONSISTENT":
                return None
            return self._release(result, check, {"method": "single_track_positive_motion",
                                                 "sensors": [primary.sensor], "vehicle": primary.vehicle,
                                                 **evidence})
        if (not isinstance(secondary.observation, MotionObservation)
                or primary.sensor.strip().casefold() == secondary.sensor.strip().casefold()):
            return None
        a, b = primary.observation, secondary.observation
        if (a.start_ms, a.end_ms) != (b.start_ms, b.end_ms):
            return None
        checks = [observe_motion(report, track)[0] for track in (a, b)]
        if checks[1][0] == "CONTRADICTED":
            self.conflicts.add(request.request_id)
            return None
        if any(verdict != "CONSISTENT" for verdict, _ in checks):
            return None
        if max(dist(a.start, b.start), dist(a.end, b.end)) > 1.0:
            self.conflicts.add(request.request_id)
            return None
        return self._release(result, checks[1], {"sensors": [primary.sensor, secondary.sensor],
                                             "vehicle": primary.vehicle, "window_ms": [a.start_ms, a.end_ms],
                                             "displacements_m": [check[1]["distance_m"] for check in checks]})

    def _release(self, result, check, evidence):
        decision = self.pipeline.trust_engine.decide(result["b1"], result["b2"], {"available": False},
                                                      claim_check=check)
        decision.details["corroboration"] = evidence
        return decision

    def respond(self, request_id, secondary, *, now_ms):
        reply = self.receiver.respond(request_id, secondary, now_ms=now_ms)
        if request_id not in self.receiver.pending:
            self.pending.pop(request_id, None)
            self.conflicts.discard(request_id)
        return reply

    def expire(self, now_ms):
        expired = self.receiver.expire(now_ms)
        for key in expired:
            self.pending.pop(key, None)
            self.conflicts.discard(key)
        return expired
