"""Physical observations from a trusted roadside unit, independent of V2X reports."""

from dataclasses import dataclass


@dataclass(frozen=True)
class LaneView:
    lane: int
    stop_line_m: float
    signal: str
    approach: tuple[tuple[str, float, float], ...]  # ID, front position, length
    exit_occupied: bool


@dataclass(frozen=True)
class SiteSurvey:
    edge: str
    position_m: float
    timestamp_ms: float
    lanes: tuple[LaneView, ...]


def signal_queue_evidence(survey, location, sender, peers, tracks, issued_ms, now_ms):
    """A current clear-road report can be corroborated by an intact signal queue.

    This requires a complete local view and an unobstructed exit. It says
    nothing about historical reopening or permission to cross a red signal.
    """
    if (survey is None or location.red_light is not True or survey.edge != location.edge
            or survey.position_m != location.position_m or survey.timestamp_ms != now_ms
            or now_ms <= issued_ms or not location.lane_count
            or len(survey.lanes) != location.lane_count
            or {v.lane for v in survey.lanes} != set(range(location.lane_count))):
        return None
    reports = {str(p.vehicle_id): p for p in peers if p.timestamp_ms == now_ms}
    observed = {str(p.vehicle_id): p for p in tracks if p.timestamp_ms == now_ms}
    ids = set()
    for view in survey.lanes:
        if (view.signal != "r" or view.exit_occupied
                or not 0 <= view.stop_line_m - location.position_m <= 5):
            return None
        previous = view.stop_line_m
        for vehicle, front, length in sorted(view.approach, key=lambda v: -v[1]):
            peer, track = reports.get(vehicle), observed.get(vehicle)
            if (vehicle in ids or vehicle == str(sender) or not peer or not track
                    or not (peer.verified and peer.b1_pass and peer.mbd_pass)
                    or track.edge != location.edge or track.lane != view.lane
                    or abs(track.position_m - front) > 0.5 or not 0 <= track.speed_kmh < 5
                    or not 0 < length <= 20 or not 0 <= previous - front <= 4
                    or abs((track.heading_deg - location.heading_deg + 180) % 360 - 180) > 30):
                return None
            previous = front - length
            ids.add(vehicle)
    if len(ids) < 3:
        return None
    return {"source": "roadside", "reason": "signal queue with clear exit",
            "peer_ids": sorted(ids), "survey_ms": now_ms, "lanes": location.lane_count}
