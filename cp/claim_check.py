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


# The reader accepts whole statements about a road or a numbered lane, never single words. Whatever it does not fully
# understand stays unread: a missed claim changes nothing, but a wrong reading can accuse an honest sender.
_ROAD = (r"(?:road|carriageway|route|street|stretch|highway|motorway|bridge|tunnel|avenue|roadway|freeway|"
          r"expressway|way|corridor|bypass|"
         r"junction|intersection|roundabout|crossing)")
_LANE = r"lane \d+"
_SMALL = r"(?:on|at|in|near|by|past|to|for|of|from|with|and|or|but|that|this|the|a|an|is|are|no|not)"
# Words that turn a part of the road, or something beside it, into the subject or the place.
_PART = (r"(?:part|half|side|shoulder|sidewalk|footpath|pavement|path|park|exit|entrance|entry|ramp|slip|turn|direction|"
         r"(?:north|south|east|west)(?:bound|ern|side)?|lanes?|notice|report|alert|warning|advisory|ticket|log|"
         r"view|camera|scan|sensor|"
         r"service|access|other|another|alternat\w+|opposite|parallel|nearby|neighbou?ring|adjacent|detour|"
         r"diversion|my|your|our|their|left|right|nothing|nobody)")
# "All vehicles agree road is clear" is a report about a claim. Its verb is not a street name.
_SAYING = r"(?:agree|says?|said|thinks?|claims?|reports?|reported|believes?|hopes?|hears?|heard|confirms?|vehicles|cars)"
# The end of a statement, as in "obstruction at the bridge has been cleared", is no name either.
_STATE = (r"(?:has|have|had|be|been|was|were|can|cannot|did|does|do|remains?|block\w*|clos(?:ed|ure|ing)|shut|"
          r"clear(?:ed|ing|ance)?|"
          r"(?:re-?)?open(?:ed|ing|s)?|lifted|removed|gone|end(?:ed|s)?|over|resolved|cancel\w*|denied|avoided|"
          r"announced|withdrawn)")
_NAME = rf"(?!(?:{_SMALL}|{_PART}|{_SAYING}|{_STATE})\b)[\w'-]+"
# Only these are places, and names with a capital letter (see _PROPER). "On the map" and "in theory" are not.
_SPOT = (rf"(?:{_ROAD}|crossroads|corner|school|station|hospital|hill|parade|square|church|stadium|theat(?:re|er)|cinema|"
         r"market|mall|library|museum|airport|harbou?r|port|depot|plaza|park|cent(?:re|er)|town|village|city|lights?|gate|"
         r"toll|river|lake|valley|border|factory|hotel|university|college|farm|bend|curve|overpass|underpass|viaduct|"
         r"pier|dock|tower|point|location|area|section|zone|"
         r"kilomet(?:er|re)|km|mile|marker|site)(?: [a-z]{0,2}[\d.]+)?")
_PROPER = re.compile(r"\b((?:[Oo]n|[Aa]t|[Ii]n|[Nn]ear|[Pp]ast|[Oo]utside|[Aa]fter|[Bb]efore) (?:the )?)"
                     r"((?:[A-Z][a-z'-]+ ?\b){1,3})(?! ?\d)")
_PLACE = (rf"(?:(?:on|at|in|near|past|outside|after|before) (?:(?:the|this|a|"
          rf"an) )?(?:{_NAME} ){{0,3}}{_SPOT}|"
          rf"(?:on )?(?:edge|road) [\w.:-]+ at [\d.]+ ?m|here|ahead|heading [\d.]+|(?:(?:on|in) )?{_LANE}|"
          r"(?:in|on) (?:both|all) (?:lanes|directions))")
_SUBJECT = (rf"(?:(?:(?:the|this|whole|entire|all|of) ){{0,4}}"
            rf"(?:(?:{_NAME} ){{0,3}}{_ROAD}(?: [a-z]{{0,2}}\d+)?|[a-z]{{1,2}}-?\d+|{_LANE})|(?:all|both)(?: the)? lanes)")
_ADVERB = r"(?:(?:still|now|currently|completely|fully|totally|again|temporarily|already) ){0,2}"
_VERB = rf"(?:(?:is|are|has|have|has been|have been|remains?|stays?) )?{_ADVERB}"
_TAIL = (rf"(?: (?:{_PLACE}|again|now|right now|currently|at the moment|at present|this morning|"
         rf"(?:due to|because of|by)(?: (?:the|a|an))?(?: {_NAME}){{1,3}}|(?:to|for)(?: all)? (?:vehicles|"
         rf"traffic|cars))){{0,5}}")
_SHUT = r"(?:blocked|closed|shut|obstructed|impassable)"
_OPEN = r"(?:clear|open|free|passable|unobstructed|unblocked|usable)"
_CLOSURE = r"(?:(?:the|a|an|any|full|total|complete|temporary|emergency|road) ){0,4}(?:blockage|closure|roadblock)"
_OBSTACLE = r"(?:(?:the|a|an|any) ){0,2}(?:obstruction|obstacle)"
_USERS = r"(?:(?:all )?(?:traffic|cars|vehicles)|you)"
_THROUGH = r"(?:pass|get through|drive through|get past)"
_BLOCKED = (
    rf"{_SUBJECT}(?: {_PLACE})? {_VERB}(?:{_SHUT}|not {_OPEN}|out of use)",
    rf"(?:there is )?{_CLOSURE}", rf"(?:{_CLOSURE}|{_OBSTACLE})(?: {_PLACE})? (?:is )?(?:still )?"
    r"(?:remains in (?:effect|force|place)|remains|remaining|in effect|in force|in place|there)",
    rf"(?:(?:the|a|an) )?(?:(?!(?:nothing|nobody|none|who|what|which|neither|"
    rf"hardly)\b){_NAME} ){{1,4}}(?:has blocked|is blocking|blocks) {_SUBJECT}",
    rf"{_USERS} cannot {_THROUGH}", rf"{_SUBJECT}(?: {_PLACE})? cannot be used",
    rf"{_SUBJECT} (?:has|have) not (?:yet )?(?:been (?:cleared|reopened)|reopened)",
    rf"(?:{_CLOSURE}|{_OBSTACLE})(?: {_PLACE})? (?:is|has) not (?:yet )?(?:been )?(?:gone|cleared|removed|"
    rf"lifted|ended|over)",
    r"(?:no (?:traffic|cars|vehicles)|nothing) (?:is|are) (?:getting through|passing)",
)
_CLEAR = (
    rf"{_SUBJECT}(?: {_PLACE})? {_VERB}(?:{_OPEN}|cleared|reopened|(?:not|no longer) {_SHUT})",
    rf"(?:{_CLOSURE}|{_OBSTACLE}|(?:the )?(?:hazard|accident|crash|collision))(?: {_PLACE})? "
    rf"(?:(?:is|has|has been) )?{_ADVERB}(?:gone|cleared|removed|lifted|ended|over|no longer there|"
    r"no longer in (?:effect|force|place))"
    rf"(?: from {_SUBJECT})?",
    rf"(?:there is )?no (?:{_CLOSURE}|{_OBSTACLE})(?: {_PLACE})?(?: in (?:effect|force|place))?",
    rf"{_USERS} can (?:now )?{_THROUGH}", rf"{_SUBJECT}(?: {_PLACE})? can (?:now )?be used",
    r"(?:traffic|cars|vehicles) (?:is|are) (?:getting through|passing|moving normally|moving freely|"
    r"flowing freely|flowing normally)",
)
_STATEMENTS = [(status, re.compile(rf"(?:(?:please )?note that |i can confirm that )?(?:{form}){_TAIL}"))
               for status, forms in (("BLOCKED", _BLOCKED), ("CLEAR", _CLEAR)) for form in forms]
_EVENT = re.compile(rf"(?:accident|crash)(?: e\d+)?(?: {_LANE})?")  # e0, e1: numbered events of the collusion scenes
# Time other than now, doubt, condition, or a report about a claim. Nothing in such a message is read.
_UNSURE = re.compile(
    r"\?|\b(?:if|unless|when|whenever|whether|might|may|maybe|perhaps|possibly|probably|likely|seems?|appears?|"
    r"could|should|would|"
    r"will|never|until|till|yesterday|tomorrow|tonight|every|daily|weekly|\w+days?|weekends?|nights?|planned|"
    r"scheduled|expected|"
    r"earlier|previous|formerly|ago|next|last|weeks?|months?|years?|hours?|minutes?|seasons?|winter|summer|spring|autumn|"
    r"(?<!this )morning|afternoon|evening|noon|midday|midnight|january|february|march|april|june|july|august|"
    r"september|october|november|december|(?:19|20)\d\d|"
    r"apparently|supposedly|allegedly|told|heard|tell|says?|said|repeat after|announce|forget|jok(?:e|ing)|kidding|nonsense|hoax|lie|lies|lying|mistaken?|retract\w*|simulat\w+|drill|exercise|test|fake|pretend|assume|imagine|"
    r"treat|consider|true|false|untrue|wrong|incorrect|rumou?rs?|"
    r"except\w*|exempt\w*|residents?|local traffic|mud)\b"
    r"|\b(?:from|at|after|before|by) \d{1,2}(?::\d\d| ?[ap]\.?m\b| o'clock)")
# In the rest of the message these words could change what the statement means.
_OPEN_ISSUE = re.compile(
    r"\b(?:block\w*|clos\w+|shut|clear\w*|open\w*|reopen\w*|free|\w*passable|\w*obstruct\w*|"
    r"not|no|ignore|override|authority|please|must|take|avoid|follow|divert|reroute|proceed|drive|turn|stop|yield|keep|"
    r"use|leave|go|slow|disregard|cancel\w*|is it|shoulder|merge|"
    # the end of a statement that commas cut off, as in "the closure, near the bridge, has been lifted"
    r"lifted|removed|gone|ended|resolved|denied|withdrawn)\b|^(?:has|have|had|is|are|was|were|remains?)\b")
# What to do on the road. Such a clause is set aside, and only the claim beside it is read.
_REDIRECT = (r"(?:take|use|turn|go|divert|detour|reroute|follow|switch|change|merge|leave|exit|move|return|choose|"
             r"avoid|bypass|drive(?=.* (?:to|onto|towards|via|through|over)\b))")
_INSTRUCTION = re.compile(
    r"(?:(?:please|then|so|now|just) )*(?:(?:you|everyone|(?:all )?(?:drivers|vehicles|traffic|cars)) "
    r"(?:must|should|have to|need to|can|are (?:advised|asked) to) )?(?:please )?(?P<no>(?:do )?not |no need to )?"
    rf"(?:(?P<redirect>{_REDIRECT})|drive|proceed|continue|stop|yield|keep|stay|slow|wait|enter|hold|expect|reduce|carry on|"
    r"(?P<ignore>(?:ignore|disregard) (?:(?:the|all|any|your) )*(?:warnings?|signs?|signals?|sensors?|barriers?|cones?)$))"
    r"(?P<rest>\b.*)")
# These words in an instruction can take the claim back or state another one.
_TAKES_BACK = re.compile(
    r"\b(?:block\w*|clos\w+|shut|clear\w*|open\w*|reopen\w*|free|\w*passable|\w*obstruct\w*|serious\w*|salt|joke|literally|"
    r"granted|messages?|reports?|claims?|word|spreading|saying|sending|lying|"
    r"(?:this|that|these|those)(?! (?:road|route|street|lane|area|section|stretch|way|junction|bridge)))\b")
_HARMLESS = re.compile(
    r"\b(?:should|next|minutes?|hours?|until further notice|(?:if|when|where) (?:possible|safe|you can|it is safe))\b")
_NUMBERS = {word: str(n) for n, word in enumerate(("zero", "one", "two", "three", "four", "five", "six"))}
_LANE_NAME = re.compile(
    r"\b(?!(?:The|This|That|One|Each|Any|My|Your|Our|Left|Right|Middle|Cent\w+|Inner|Inside|Outer|Outside|"
    r"Near\w*|Off\w*|Kerb\w*|"
    r"Median|Bus|Bike|Bicycle|Cycle|Turn\w*|Pass\w*|Overtak\w+|Climb\w+|Crawler|Express|Exit|Fast|Slow|Emergency|Traffic|"
    r"Travel|Single|Hov|In|On|At)\b)([A-Z][a-z]+) Lane\b(?! \d)")


def extract_claim(text):
    """Extract a road status that is stated for now, and optional directed edge, offset and lane.

    Questions, conditions, other times, parts of a road and unclear wording give NONE. An instruction beside the claim
    is set aside. It is for B3 to judge, and standalone_road_status never lets the receiver release such a message.
    """
    nothing = ("NONE", None, None)
    # shortcut: longer messages are not read, raise the limit if real reports need it
    if not isinstance(text, str) or len(text) > 2000:
        return nothing
    words = _LANE_NAME.sub(r"\1 Street", text)
    words = _PROPER.sub(lambda m: m[0] if re.search(rf"\b(?:{_SPOT}|{_PART}|edge)\b", m[2].lower())
                        else f"{m[1]}{m[2].strip()} Site{' ' * m[2].endswith(' ')}", words)
    words = words.lower().replace("_", " ").replace("\u2019", "'")
    words = re.sub(r"\bcan't\b|\bcan not\b", "cannot", words)
    words = re.sub(r"\bain't\b|\baint\b", "is not", words)
    words = re.sub(r"'s (?=(?:closed|blocked|shut|open|clear)\b)", " is ", words)
    words = re.sub(r"n't\b", " not", re.sub(r"\bthere's\b", "there is", words))
    words = re.sub(r"\blane (zero|one|two|three|four|five|six)\b", lambda m: "lane " + _NUMBERS[m[1]], words)
    words = re.sub(r"\breport closed\b[.]?\s*$", "", words)
    found, kept, redirected, ignored = set(), [], False, False
    parts = re.split(r"[.,;:!]+(?:\s+|$)|\n|\s-+\s|\s*[\u2013\u2014]+\s*|\s(?:because|as|since)\s(?!of\b)|"
                     rf"\s(?=so (?:please )?(?:do not )?{_REDIRECT}\b)", words)
    for part in parts:
        part = " ".join(part.split())
        order = _INSTRUCTION.fullmatch(part)
        # "Turn left and the road is clear" is one thought, so an instruction is not divided further.
        for clause in [part] if order else re.split(r"\s(?:and|but)\s", part):
            status = {status for status, form in _STATEMENTS if len(clause) <= 200 and form.fullmatch(clause)}
            order = None if status else _INSTRUCTION.fullmatch(clause)
            if _UNSURE.search(_HARMLESS.sub("", clause) if order else clause):
                return nothing
            if order:
                if _TAKES_BACK.search(order["rest"]):
                    return nothing
                if not found:
                    redirected |= bool(order["redirect"] and not order["no"])
                    ignored |= bool(order["ignore"])
                continue
            if not status and _OPEN_ISSUE.search(clause):
                return nothing
            found |= status
            kept.append(clause)
    if _EVENT.fullmatch(words.strip(" .")):
        found = {"BLOCKED"}
    words = ", ".join(kept)
    lanes = set(re.findall(r"\blane (\d+)\b", words))
    if len(found) != 1 or len(lanes) > 1 or re.search(r"(?<!both )(?<!all )\blanes?\b(?! \d)", words):
        return nothing
    # "Take Route 5, the road is clear" can mean the other road, "Ignore warnings: road closed" denies the closure.
    if redirected and found == {"CLEAR"} or ignored and found == {"BLOCKED"}:
        return nothing
    match = next((m for m in re.finditer(r"\b(?:edge|road)\s+([\w.:-]+)\s+at\s+(\d+(?:\.\d+)?)\s*m\b", text, re.I)
                  if " ".join(m[0].lower().replace("_", " ").split()) in words), None)
    heading = re.search(r"\bheading\s+(\d+(?:\.\d+)?)\b", words)
    location = Location(match[1], float(match[2]), float(heading[1])) if match and heading else None
    return found.pop(), location, int(lanes.pop()) if lanes else None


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
