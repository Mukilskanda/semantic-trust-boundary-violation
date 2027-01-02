"""Bind a pending road report to fresh receiver-owned motion evidence."""

from copy import deepcopy

from cp.claim_check import check_claim, extract_claim, standalone_road_status
from simulation import Receiver
from trust_engine.decision_engine import TrustDecisionEngine
from pipeline.roadside_survey import signal_queue_evidence


class RoadsideReceiver:
    def __init__(self, send_request, *, engine=None, timeout_ms=5000):
        self.engine = engine or TrustDecisionEngine()
        self.receiver = Receiver(send_request, self._verify, timeout_ms)
        self._reports = {}

    def receive(self, message, result, location, *, now_ms):
        site = (location.edge, location.position_m, location.heading_deg, location.lane_count)
        key = None

        def register(request_id):  # before sending, because the answer can arrive at once
            nonlocal key
            key = request_id
            self._reports[key] = deepcopy((message, result["b1"], result["b2"], result["fusion"]["details"]))

        try:
            return self.receiver.receive(result["final_trust_decision"], {"event": message.get("event")},
                                         site=site, now_ms=now_ms, on_registered=register)
        except Exception:
            self._reports.pop(key, None)
            raise

    def _verify(self, request, sample, now_ms):
        location, peers, tracks, survey = sample
        message, b1, b2, details = self._reports[request.request_id]
        if request.site != (location.edge, location.position_m, location.heading_deg, location.lane_count):
            return None
        if not details.get("road_status_deferred") or not standalone_road_status(message):
            return None
        if "b3_incomplete" in details:  # other text in the report is still unread
            return None
        if not b1.get("valid") or not b2.get("validation_valid"):
            return None
        sender = message.get("header", {}).get("station_id", message.get("sender"))
        status, _, lane = extract_claim(request.event)
        fresh_peers = [p for p in peers if p.timestamp_ms > request.issued_ms]
        fresh_tracks = [p for p in tracks if p.timestamp_ms > request.issued_ms]
        verdict, evidence = check_claim((status, location, lane), fresh_peers, sender_id=sender,
                                        timestamp_ms=now_ms, roadside=fresh_tracks,
                                        corroboration_since_ms=request.issued_ms)
        if (verdict == "UNKNOWN" and lane is None
                and request.event.strip().lower().rstrip(".") in ("road clear", "road is clear")):
            observation = signal_queue_evidence(survey, location, sender, fresh_peers, fresh_tracks,
                                                request.issued_ms, now_ms)
            if observation:
                verdict, evidence = "CONSISTENT", observation
        if verdict != "CONSISTENT":
            return None
        decision = self.engine.decide(b1, b2, {"available": False}, claim_check=(verdict, evidence))
        decision.details["corroboration"] = evidence
        return decision

    def respond(self, request_id, location, peers, tracks, *, now_ms, survey=None):
        response = self.receiver.respond(request_id, (location, peers, tracks, survey), now_ms=now_ms)
        if request_id not in self.receiver.pending:
            self._reports.pop(request_id, None)
        return response

    def expire(self, now_ms):
        expired = self.receiver.expire(now_ms)
        for key in expired:
            self._reports.pop(key, None)
        return expired
