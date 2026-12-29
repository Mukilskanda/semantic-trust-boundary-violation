"""Receiver-side verification of a tracked vehicle's one-second motion report."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class MotionObservation:
    # The receiver must match this track to the reported vehicle independently.
    start_ms: float
    end_ms: float
    start: tuple[float, float]
    end: tuple[float, float]


def motion_context(claim, observation, timestamp_ms):
    states = {"The tracked vehicle remained stationary.": "stationary",
              "The tracked vehicle was moving.": "moving"}
    if claim not in states:
        raise ValueError("Expected a standalone motion claim")
    values = (timestamp_ms, observation.start_ms, observation.end_ms, *observation.start, *observation.end)
    if (not all(map(math.isfinite, values)) or observation.end_ms - observation.start_ms != 1000
            or not 0 <= timestamp_ms - observation.end_ms <= 250):
        return ("UNKNOWN", {"reason": "invalid or stale motion evidence"}), ""
    distance = math.dist(observation.start, observation.end)
    state = "stationary" if distance <= .3 else "moving" if distance >= 2 else "uncertain"
    verdict = "UNKNOWN" if state == "uncertain" else "CONSISTENT" if state == states[claim] else "CONTRADICTED"
    x, y = observation.start
    u, v = observation.end
    context = (f"Reported event: {claim} Roadside observations: {state} vehicle, "
               f"displacement over one second was {distance:.2f} metres. "
               f"Start ({x:.2f}, {y:.2f}), end ({u:.2f}, {v:.2f}).")
    return (verdict, {"reason": "one-second tracked displacement", "distance_m": distance}), context
