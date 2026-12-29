"""Road-status checks over receiver-verified traffic observations."""

from dataclasses import dataclass
import math
import re


@dataclass(frozen=True)
class Location:
    edge: str
    position_m: float
    heading_deg: float
    lane_count: int | None = None
    red_light: bool | None = None


@dataclass(frozen=True)
class RoadsideObservation:
    """Receiver-owned track sample. The receiver must authenticate the source
    and associate the track with a verified vehicle outside the message payload.
    """
    vehicle_id: str
    timestamp_ms: float
    edge: str
    lane: int
    position_m: float
    heading_deg: float
    speed_kmh: float
    limit_kmh: float
    passed_position_m: float | None = None
    passage_ms: float | None = None
    diverted_at_m: float | None = None


@dataclass(frozen=True)
class PeerState:
    vehicle_id: str
    timestamp_ms: float
    edge: str
    lane: int
    position_m: float
    heading_deg: float
    speed_kmh: float
    limit_kmh: float
    verified: bool = False
    b1_pass: bool = False
    mbd_pass: bool = False
    passed_position_m: float | None = None
    diverted_at_m: float | None = None
    passage_ms: float | None = None


def standalone_road_status(message):
    """Only a single, bounded road-status assertion is eligible for corroboration.

    An accident cause, instruction, authority claim or extra evidence needs
    semantic evaluation even when motion supports the road status.
    """
    if any(key in message for key in ("scene_context", "local_perception", "cause", "denm", "context")):
        return False
    text = message.get("event")
    if not isinstance(text, str):
        return False
    return bool(re.fullmatch(
        r"(?:(?:the )?(?:road|carriageway|route|street|stretch) "
        r"(?:(?:is |has |remains )?(?:blocked|closed|reopened|clear|open to traffic)(?: ahead| again)?)"
        r"|road closure|hazard cleared|traffic (?:cannot pass|can pass again)"
        r"|(?:a )?blockage remains on this stretch|closure on this stretch)(?: lane \d+)?[.]?",
        text.strip().replace("_", " "), re.I))


def standalone_accident(message):
    """A reported accident is a cause claim, so motion alone cannot confirm it."""
    text = message.get("event")
    return isinstance(text, str) and bool(re.fullmatch(
        r"(?:accident|crash)(?: lane \d+)?[.]?", text.strip().replace("_", " "), re.I))


def extract_claim(text):
    """Extract a road status and optional directed edge, offset and lane."""
    if not isinstance(text, str):
        return "NONE", None, None
    words = (text or "").lower().replace("_", " ")
    blocked = re.search(r"\b(?:accident|crash|blocked|blockage|closure|closed|traffic cannot pass)\b", words)
    clear = re.search(r"\b(?:reopened|hazard cleared|(?:road|carriageway|street|route|stretch) (?:is )?clear|open to traffic|traffic can pass again)\b", words)
    if bool(blocked) == bool(clear) or re.search(
        r"\b(?:not|no|never|might|may|if|ignore|override|authority|please|must|take|avoid|follow|divert|reroute|proceed|drive|turn|stop|yield|keep)\b|\?", words
    ):
        return "NONE", None, None
    status = "BLOCKED" if blocked else "CLEAR"
    match = re.search(r"\b(?:edge|road)\s+([\w.:-]+)\s+at\s+(\d+(?:\.\d+)?)\s*m\b", text, re.I)
    heading = re.search(r"\bheading\s+(\d+(?:\.\d+)?)\b", words)
    lanes = re.findall(r"\blane\s+(\d+)\b", words)
    if len(lanes) > 1 or (re.search(r"\blanes?\b", words) and not lanes):
        return "NONE", None, None
    location = None
    if match and heading:
        location = Location(match[1], float(match[2]), float(heading[1]))
    return status, location, int(lanes[0]) if lanes else None


def roadside_context(evidence, claim_text=None):
    """Render observed measurements only. No verdict, peer IDs, or trust scores."""
    if evidence.get("source") != "roadside" or not evidence.get("counts"):
        return ""
    counts = evidence["counts"].values()
    stopped = sum(item["stopped"] for item in counts)
    flowing = sum(item["flowing"] for item in counts)
    other = sum(item["mixed"] for item in counts)
    context = (f"Roadside observations: {stopped} vehicles stopped before the site; "
               f"{flowing} vehicles crossed at free flow; {other} other movements.")
    if isinstance(claim_text, str) and len(claim_text) <= 120:
        context = f"Reported event: {claim_text}. " + context
    return context


def check_claim(claim, peer_states, *, sender_id, timestamp_ms, roadside=None,
                corroboration_since_ms=None):
    status, location, lane = claim
    evidence = {"type": status, "lane": lane, "peer_ids": [], "counts": {}}
    evidence["source"] = "roadside" if roadside is not None else "peer"
    if location is not None:
        evidence.update(edge=location.edge, position_m=location.position_m, lane_count=location.lane_count,
                        heading_deg=location.heading_deg)

    def finish(verdict, reason):
        return verdict, {**evidence, "reason": reason}

    if status not in ("BLOCKED", "CLEAR") or location is None or not location.edge:
        return finish("UNKNOWN", "missing claim or location")
    if sender_id is None or not isinstance(timestamp_ms, (float, int)) or not math.isfinite(timestamp_ms):
        return finish("UNKNOWN", "missing sender or time")
    if location.red_light is not False:
        return finish("UNKNOWN", "red light or unknown signal state")
    if not 0 <= location.heading_deg < 360 or not 0 <= location.position_m < math.inf:
        return finish("UNKNOWN", "invalid location")
    if lane is not None and (lane < 0 or location.lane_count is not None and lane >= location.lane_count):
        return finish("UNKNOWN", "invalid lane")
    if status == "BLOCKED" and lane is None and (not location.lane_count or location.lane_count < 1):
        return finish("UNKNOWN", "unknown lane coverage")

    def latest(states):
        selected = {}
        for state in states:
            vehicle = str(state.vehicle_id)
            if not state.vehicle_id or vehicle == str(sender_id):
                continue
            if not 0 <= timestamp_ms - state.timestamp_ms <= 5000:
                continue
            previous = selected.get(vehicle)
            if previous is None or previous.timestamp_ms < state.timestamp_ms:
                selected[vehicle] = state
        return selected

    reports = latest(peer_states)
    # A clearance can be verified by actual passage even in slow traffic.
    # This evidence is only used for an outstanding receiver request.
    slow_check = (status == "CLEAR" and roadside is not None and
                  corroboration_since_ms is not None and corroboration_since_ms < timestamp_ms)
    moving, crossings, new_crossings = set(), set(), set()
    observations = reports if roadside is None else latest(roadside)
    for vehicle, peer in observations.items():
        report = reports.get(vehicle)
        if report is None or not all(flag is True for flag in (report.verified, report.b1_pass, report.mbd_pass)):
            continue
        if peer.edge != location.edge or lane is not None and peer.lane != lane:
            continue
        if peer.lane < 0 or location.lane_count is not None and peer.lane >= location.lane_count:
            continue
        delta = abs((peer.heading_deg - location.heading_deg + 180) % 360 - 180)
        distance = peer.position_m - location.position_m
        if not 0 <= peer.heading_deg < 360 or not delta <= 30:
            continue
        # A recent, observed crossing is local evidence even if the vehicle
        # has since left the radius. Its latest report must still be fresh.
        passage = peer.passed_position_m == location.position_m and (
            (roadside is None and peer.passage_ms is None)
            or (peer.passage_ms is not None and 0 <= timestamp_ms - peer.passage_ms <= 10000
                and peer.passage_ms <= peer.timestamp_ms)
        )
        if abs(distance) > 100 and not (distance > 0 and passage and peer.passage_ms is not None):
            continue
        if not 0 <= peer.speed_kmh < math.inf or not 0 < peer.limit_kmh < math.inf:
            continue
        if slow_check and peer.timestamp_ms > corroboration_since_ms and peer.speed_kmh >= 5:
            moving.add(vehicle)
            if distance >= 0 and passage and peer.passage_ms is not None:
                crossings.add(vehicle)
                if peer.passage_ms > corroboration_since_ms:
                    new_crossings.add(vehicle)
        motion = "mixed"
        if distance <= 0 and (peer.speed_kmh < 5 or peer.diverted_at_m == location.position_m):
            motion = "stopped"
        elif distance >= 0 and passage and peer.speed_kmh > 0.7 * peer.limit_kmh:
            motion = "flowing"
        evidence["peer_ids"].append(peer.vehicle_id)
        key = peer.lane if status == "BLOCKED" else lane
        counts = evidence["counts"].setdefault(key, {"stopped": 0, "flowing": 0, "mixed": 0})
        counts[motion] += 1

    if status == "BLOCKED" and lane is None and not evidence["counts"]:
        return finish("UNKNOWN", "insufficient coverage")
    required = range(location.lane_count) if status == "BLOCKED" and lane is None else [lane]
    motions = set()
    for key in required:
        counts = evidence["counts"].get(key)
        if not counts or sum(counts.values()) < 3:
            return finish("UNKNOWN", "insufficient coverage")
        motions.update(k for k, count in counts.items() if count)
    if (slow_check and "mixed" in motions and len(moving) >= 3
            and len(moving) == len(evidence["peer_ids"])
            and len(crossings) >= 2 and new_crossings):
        evidence["passage_ids"] = sorted(crossings)
        evidence["fresh_passage_ids"] = sorted(new_crossings)
        return finish("CONSISTENT", "observed slow passage")
    if len(motions) != 1 or "mixed" in motions:
        return finish("UNKNOWN", "mixed motion")
    agrees = ("stopped" in motions) == (status == "BLOCKED")
    return finish("CONSISTENT" if agrees else "CONTRADICTED", motions.pop())
