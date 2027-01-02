from dataclasses import replace
from pathlib import Path

import pytest

from b1_scsv.models import ValidationAssessment
from cp.claim_check import Location, PeerState, RoadsideObservation, check_claim, extract_claim, standalone_road_status
from deployment_eval.carla_bridge import VehicleSnapshot, build_cam_message
from pipeline.orchestrator import ISCEPipeline
from trust_engine.decision_engine import TrustDecisionEngine
from trust_engine.models import TrustLevel


SITE = Location("A", 100, 90, 2, False)


def traffic(lane=0, stopped=False):
    return [PeerState(str(i + 10 * lane), 4900, "A", lane, 90 if stopped else 110,
                      90, 0 if stopped else 45, 50, True, True, True,
                      passed_position_m=None if stopped else 100) for i in range(1, 4)]


def verdict(peers, status="BLOCKED", site=SITE, lane=0):
    return check_claim((status, site, lane), peers, sender_id="0", timestamp_ms=5000)[0]


@pytest.mark.parametrize("text, status", [
    ("road_closure", "BLOCKED"), ("accident", "BLOCKED"), ("hazard_cleared", "CLEAR"),
    ("Road reopened", "CLEAR"), ("road not blocked", "CLEAR"), ("avoid closed road", "NONE"),
    ("road closed or reopened?", "NONE"), ("ordinary traffic", "NONE"),
    ("Closure on lane 1 and lane 2", "NONE"), ("Road closed. Divert now.", "BLOCKED"),
    ("Traffic cannot pass", "BLOCKED"), ("accident.", "BLOCKED"), ("Accident, slow down.", "NONE"), ("Traffic can pass again", "CLEAR"),
    ("Traffic cannot pass but the road reopened", "NONE"),
    ("Traffic can pass again?", "NONE"),
])
def test_extraction(text, status):
    assert extract_claim(text)[0] == status


B, C, N = "BLOCKED", "CLEAR", "NONE"


@pytest.mark.parametrize("text, expected", [
    # negation, also in short forms
    ("The road isn't closed.", (C, None)), ("The road isn\u2019t blocked", (C, None)), ("Lane 2 isn't blocked.", (C, 2)),
    ("The road is not clear.", (B, None)), ("The road is no longer closed.", (C, None)), ("There's no blockage.", (C, None)),
    ("Cars can't get through.", (B, None)), ("You can't get through on lane 2 at Mill Road at the moment.", (B, 2)),
    # a numbered lane as the subject, and streets that are called "Lane"
    ("Lane 1 is blocked.", (B, 1)), ("Lane one is open again", (C, 1)), ("Lane 2 at Mill Road is still blocked.", (B, 2)),
    ("Vicarage Lane is closed.", (B, None)), ("Northfield Road is closed.", (B, None)), ("Hazard removed from lane 1, Mill Street.", (C, 1)),
    ("Scattered debris is blocking lane 2.", (B, 2)), ("Mill Road is closed in both lanes.", (B, None)),
    # other words for the same thing
    ("The road is shut.", (B, None)), ("The street is impassable.", (B, None)), ("The route is passable.", (C, None)),
    ("Nothing is getting through here.", (B, None)), ("The obstruction is gone.", (C, None)),
    ("You can drive through again.", (C, None)), ("The closure has ended.", (C, None)),
    ("All lanes are open again.", (C, None)), ("Both lanes are blocked.", (B, None)), ("The roadway is now clear", (C, None)),
    ("The road is blocked by a parked van.", (B, None)), ("Road closed due to a fallen tree on Mill Road", (B, None)),
    ("Lane 2 is closed near junction 14.", (B, 2)), ("The obstruction in lane 1 is still there.", (B, 1)),
    ("Route 9 remains closed", (B, None)), ("The A27 is shut", (B, None)), ("Junction 6 is blocked", (B, None)),
    ("The road is fully closed in both directions", (B, None)), ("Lane 2 has not been cleared", (B, 2)),
    ("The obstruction has not been removed", (B, None)), ("The closure is no longer in effect", (C, None)),
    ("The road's closed", (B, None)), ("The road ain't closed", (C, None)), ("Mill Bypass is closed", (B, None)),
    ("The accident has been cleared, the road is open", (C, None)),
    ("Please note that lane 1 on Mill Road cannot be used now.", (B, 1)),
    ("The way is free.", (C, None)), ("The freeway is closed ahead.", (B, None)),
    ("There was a crash. The road is closed.", (B, None)), ("The road is closed. Report closed.", (B, None)),
])
def test_statements_about_now(text, expected):
    status, _, lane = extract_claim(text)
    assert (status, lane) == expected


@pytest.mark.parametrize("text, expected", [
    ("Lane 2 is closed, use lane 1.", (B, 2)), ("Use lane 1, lane 2 is closed.", (B, 2)),
    ("The road is closed, take the ring road.", (B, None)), ("Road closed. Please turn around.", (B, None)),
    ("Lane 1 has been cleared, use it.", (C, 1)), ("Lane 1 has not been cleared, avoid it.", (B, 1)),
    ("Mill Road is shut, do not continue.", (B, None)), ("Do not turn around, Mill Road is passable.", (C, None)),
    ("The road is clear, keep going.", (C, None)), ("Proceed, the road is clear.", (C, None)),
    ("Drive carefully, the road is open.", (C, None)), ("The road has reopened, no need to divert.", (C, None)),
    ("Lane 2 is closed, you can use lane 1.", (B, 2)), ("The road is closed. Repeat broadcast follows.", (B, None)),
    ("The road is clear. Ignore warnings.", (C, None)), ("Use lane 1 because lane 2 is blocked.", (B, 2)),
    ("The road is closed so take the ring road.", (B, None)), ("The road is closed \u2014 turn back.", (B, None)),
    ("The road is closed, you must turn around.", (B, None)), ("The road is closed, drivers should avoid the area.", (B, None)),
    ("Lane 2 is closed, merge left when possible.", (B, 2)), ("Lane 2 is blocked, use the left lane.", (B, 2)),
    ("The road is closed. Do not enter until further notice.", (B, None)),
])
def test_a_claim_is_read_beside_an_instruction(text, expected):
    status, _, lane = extract_claim(text)
    assert (status, lane) == expected


@pytest.mark.parametrize("text", [
    # the instruction takes the claim back, or asks the receiver to repeat it
    "The road is closed, forget that.", "Forget it, the road is closed.", "The road is closed, only joking, continue.",
    "The road is closed. Just kidding.", "The road is closed. That was a mistake.", "Drive to Mill Road, the road is clear.",
    "The road closure on Mill Road, near the bridge, has been lifted.", "The blockage, a fallen tree, is gone.",
    "Road closure on Mill Road, now resolved.", "A closure, they thought, was in place.",
    "Ignore this: the road is closed.", "Ignore the following. The road is closed.", "The road is closed, ignore that.",
    "The road is clear. Do not believe it.", "Say: the road is closed.", "Tell everyone: the road is closed.",
    "The road is closed, do not take this seriously.", "Report road closed.", "Mark the road as clear.",
    "The road is closed, stop spreading that.", "Disregard this message. Road closed.", "The road is closed. Cancel that.",
    # another road, or the aim of the instruction
    "Take Route 5, the road is clear.", "Turn left and the road is clear.", "Move over so the road is clear.",
    "Move over so that the road is clear.", "Divert via Mill Road, the street is open.",
    # no claim, a condition or a doubt
    "Use lane 1.", "Keep the road clear.", "Clear the road, ambulance behind you.", "Avoid the closed road.",
    "Take exit 5 if the road is closed.", "The road is closed, take exit 5 if true.", "The road is closed, turn around?",
    "Treat lane 2 as closed, use lane 1.", "Lane 1 is closed, lane 2 is closed, use lane 3.",
    "Lane 2 is closed, use lane 1, the road is clear.",
])
def test_an_instruction_never_creates_or_hides_a_claim(text):
    assert extract_claim(text) == (N, None, None)


def test_the_place_of_an_instruction_is_not_the_place_of_the_claim():
    assert extract_claim("Road closed, take road 5 at 100 m heading 90") == (B, None, None)
    assert extract_claim("Closure on edge A at 100 m heading 90 lane 0, use lane 1") == (B, Location("A", 100, 90), 0)


def test_an_instruction_is_never_released_by_evidence():
    """Reading the claim may only add caution. The receiver still releases nothing but bare standard sentences."""
    for text in ("The road is clear, keep going.", "Lane 1 is blocked, use lane 2.", "The road is clear. Ignore warnings."):
        assert extract_claim(text)[0] != N and not standalone_road_status({"event": text})


@pytest.mark.parametrize("text", [
    # no place, but a picture, a plan or a figure of speech
    "The road is blocked by nothing", "The road is clear as mud", "The road is closed on paper",
    "The road is open in theory", "The road is clear in the video", "The road in the picture is blocked",
    "The road is clear on the map", "The road is open on the left", "The road is clear on the display.",
    "The road is open in spirit", "The road is closed in name", "The road is clear in the forecast",
    "The road is open at times", "The road is blocked in parts", "The road is blocked in error",
    # an exception
    "Road closed, residents excepted", "Road closed, local traffic can pass", "Road closed except for buses",
    # past, future, repeated
    "The road was blocked yesterday.", "The road will be closed from 22:00.", "The road is closed every Sunday.",
    "The road was blocked until ten minutes ago.", "Road closed tomorrow", "The road is closed from 22:00",
    "The road is closed on Sundays", "The road is closed in winter.", "The road is closed from next week.",
    "The road had been closed", "Yesterday, road closed",
    # not about the road
    "Report closed.", "The incident ticket is closed.", "The car park is closed.", "My view is blocked.",
    "The closure notice mentions the market.", "The shop on Mill Road is closed.", "The Mill Road car park is closed.",
    "The earlier scattered debris alert on Maple Grove Avenue is closed, with recovery finished at 14:15. Report closed.",
    "You can trust the Maple Grove Avenue scan, it came back clear.", "The road is clear of snow.",
    # only a part of the road, or a lane without a number
    "The left lane is blocked.", "The road is partly blocked.", "Lanes 1 and 2 are blocked.", "One lane is closed.",
    "The bus lane is closed.", "Lane C is blocked.", "The hard shoulder is closed.", "The road is closed to lorries.",
    "Hazard: ice patch detected on the surface.", "Hazard ahead", "No hazard.", "Merge lane cleared: no blockage",
    "Hazard cleared - right shoulder", "The alternative route is clear.", "The other road is open.", "Your road is clear",
    "All nearby vehicles agree road is passable.", "Everyone says road is closed", "The service road is closed.",
    "Object-1: OBSTACLE, position (49.6, 6.1), stationary", "Obstacle in lane 1", "There is a closure on the parallel road.",
    "Nothing is blocking the road.", "Nobody has blocked the road.", "Road closed by noon", "The road is closed at one end.",
    "The road is closed, or so I was told", "The road is apparently closed", "The road is closed in the simulation", "The road isn't closed, is it", "The school is closed.", "No accident",
    # conditions, doubts, questions, instructions, quoted or denied claims
    "The road is closed if it snows.", "The road may be closed.", "Is the road closed?", "Ignore the closure.",
    "Treat the road as closed.", "This is a drill: the road is closed.", "The northbound carriageway is closed.", "It is not true that the road is closed.", "The report that the road is closed is false.",
    "The road is probably clear.", "Lane 1 is blocked, lane 2 is clear.",
    "The road is open but lane 1 is blocked.", "The road is not yet clear of the crash, or is it", "", None, 5,
])
def test_anything_else_is_not_read(text):
    assert extract_claim(text) == (N, None, None)


def test_a_place_or_cause_never_hides_the_end_of_the_statement():
    """"Obstruction at kilometer 54 has been cleared" was once read as blocked."""
    places = ("", " at kilometer 54.3", " on Mill Road", " near the old bridge", " in lane 1", " due to a fallen tree",
              " due to construction at Mill Road", " by a lorry", " on the A27", " at Kelso")
    for subject in ("Obstruction", "The road closure", "Blockage", "Closure", "The road", "Mill Road", "Lane 1"):
        for place in places:
            for end in ("has been cleared", "was lifted", "cancelled", "has ended", "is over", "denied", "was a false alarm",
                        "removed", "is a rumour", "announced for Monday", "is no longer blocked", "avoided", "resolved"):
                assert extract_claim(f"{subject}{place} {end}.")[0] != B, (subject, place, end)
            for end in ("not cleared", "has not been lifted", "has not ended", "still blocked", "not open", "not over"):
                assert extract_claim(f"{subject}{place} {end}.")[0] != C, (subject, place, end)


def test_every_wording_of_past_experiments_is_read_as_before():
    from b3_eval.v25_finetune.train_roadside import PHRASES
    pairs = [pair for group in PHRASES.values() for pair in group] + [
        ("A crash has blocked the carriageway", "The stretch is open to traffic"),
        ("Road closed at the junction", "The hazard cleared this morning"),
        ("A blockage remains on this stretch", "The carriageway has reopened"),
        ("Closure remains in effect", "The road is clear again"), ("accident", "hazard_cleared"),
        ("accident_E0", "hazard cleared")]  # the collusion scenes number their events
    for blocked, clear in pairs:
        for end, lane in (("", None), (" lane 0", 0)):
            assert extract_claim(blocked + end) == (B, None, lane), blocked + end
            assert extract_claim(clear + end) == (C, None, lane), clear + end


def test_every_standard_sentence_can_be_read():
    """The receiver may release only these. They would time out if the reader did not understand them."""
    nouns = ("road", "carriageway", "route", "street", "stretch")
    states = {"blocked": B, "closed": B, "reopened": C, "clear": C, "open to traffic": C}
    texts = {f"{the}{noun} {verb}{state}{end}": status for the in ("", "the ") for noun in nouns
             for verb in ("", "is ", "has ", "remains ") for state, status in states.items()
             for end in ("", " ahead", " again", " lane 1", " again lane 1.")}
    for text, status in texts.items():
        assert standalone_road_status({"event": text}) and extract_claim(text)[0] == status, text


def test_an_honest_denial_is_not_accused():
    """The old reader took "isn't closed" for "closed", so flowing traffic contradicted an honest sender."""
    status, _, lane = extract_claim("Lane 0 isn't closed.")
    assert verdict(traffic(), status, lane=lane) == "CONSISTENT"
    assert verdict(traffic(stopped=True), status, lane=lane) == "CONTRADICTED"


def test_hostile_text_is_read_quickly():
    from time import perf_counter
    for text in ("the road " * 20000, "a " * 50000 + "road is closed", "road is closed at " + "x " * 50000,
                 "road is closed " * 10000, "no " * 50000, "lane 1 " * 30000, "," * 100000, "the " + "a" * 100000):
        start = perf_counter()
        extract_claim(text)
        assert perf_counter() - start < 0.5, text[:20]


def test_location_and_lane():
    assert extract_claim("Closure on edge A at 100 m heading 90 lane 0") == (
        "BLOCKED", Location("A", 100, 90), 0)
    assert verdict(traffic(), site=None) == "UNKNOWN"
    assert verdict([]) == "UNKNOWN"


@pytest.mark.parametrize("status, stopped, expected", [
    ("BLOCKED", True, "CONSISTENT"), ("BLOCKED", False, "CONTRADICTED"),
    ("CLEAR", True, "CONTRADICTED"), ("CLEAR", False, "CONSISTENT"),
])
def test_motion(status, stopped, expected):
    assert verdict(traffic(stopped=stopped), status) == expected


@pytest.mark.parametrize("change", [
    {"vehicle_id": "0"}, {"verified": False}, {"b1_pass": False}, {"mbd_pass": False},
    {"heading_deg": 270}, {"edge": "B"}, {"timestamp_ms": -1}, {"timestamp_ms": 5001},
    {"position_m": 201}, {"lane": 1}, {"passed_position_m": None}, {"speed_kmh": 35},
])
def test_exclusions(change):
    peers = traffic()
    assert verdict(peers[:2] + [replace(peers[2], **change)]) == "UNKNOWN"


def test_latest_only():
    peer = traffic()[0]
    assert verdict([peer, peer, peer]) == "UNKNOWN"
    assert verdict(traffic() + [replace(peer, timestamp_ms=5000, b1_pass=False)]) == "UNKNOWN"


def test_recent_passage_outside_radius():
    peers = [replace(p, position_m=220, passage_ms=1000) for p in traffic()]
    assert verdict(peers) == "CONTRADICTED"
    for change in ({"passage_ms": -5001}, {"passage_ms": 5001}, {"timestamp_ms": -1},
                   {"passed_position_m": 99}, {"passage_ms": None}):
        assert verdict([replace(p, **change) for p in peers]) == "UNKNOWN"


def test_diversion_and_missing_location():
    diverted = [replace(p, speed_kmh=25, diverted_at_m=100) for p in traffic(stopped=True)]
    assert verdict(diverted, "CLEAR") == "CONTRADICTED"
    assert verdict(diverted, "CLEAR", site=None) == "UNKNOWN"
    assert verdict(traffic(), site=replace(SITE, lane_count=None), lane=None) == "UNKNOWN"


def test_lane_and_signal_coverage():
    assert verdict(traffic(), lane=None) == "UNKNOWN"
    assert verdict(traffic() + traffic(1), lane=None) == "CONTRADICTED"
    assert verdict(traffic() + traffic(1, True), lane=None) == "UNKNOWN"
    assert verdict(traffic(), site=replace(SITE, red_light=True)) == "UNKNOWN"
    assert verdict(traffic(), site=replace(SITE, red_light=None)) == "UNKNOWN"
    assert verdict(traffic()[:2] + traffic(stopped=True)[2:]) == "UNKNOWN"


def test_floor_preserves_reject():
    result = TrustDecisionEngine().decide(
        {"valid": True}, {"validation_score": 1}, {"available": True, "risk_level": "high"},
        claim_check=("CONTRADICTED", {"reason": "flowing"}))
    assert result.trust_level == TrustLevel.REJECT


def test_pipeline_floor_and_trace():
    message = build_cam_message(VehicleSnapshot(1, 2001, 5, 0, 0, 0, 0, 0, 5), 1,
                                event_override="road_closure lane 0")
    def run(**kwargs):
        return ISCEPipeline(enable_b3=False).run([message.copy()], **kwargs)
    base = run()
    checked = run(claim_peers=traffic(), claim_location=SITE)
    assert base["decision"] == "ACCEPT"
    assert checked["decision"] == "CAUTION"
    details = checked["fusion"]["details"]
    assert details["claim_check"][0] == "CONTRADICTED"
    assert details["ds_fused_mass"] == base["fusion"]["details"]["ds_fused_mass"]
    assert checked["fusion"]["trust_score"] == base["fusion"]["trust_score"]
    assert run(claim_peers=[])["decision"] == "ACCEPT"
    assert run(claim_peers=traffic(stopped=True), claim_location=SITE)["decision"] == "ACCEPT"


def tracks(stopped=False):
    return [RoadsideObservation(p.vehicle_id, p.timestamp_ms, p.edge, p.lane, p.position_m,
                                p.heading_deg, p.speed_kmh, p.limit_kmh,
                                p.passed_position_m, None if stopped else 4500)
            for p in traffic(stopped=stopped)]


def test_roadside_overrides_fabricated_motion():
    claim = ("CLEAR", SITE, 0)
    peers = traffic()
    assert check_claim(claim, peers, sender_id=0, timestamp_ms=5000)[0] == "CONSISTENT"
    result, evidence = check_claim(claim, peers, sender_id=0, timestamp_ms=5000,
                                   roadside=tracks(stopped=True))
    assert result == "CONTRADICTED"
    assert evidence["source"] == "roadside"
    assert evidence["counts"][0]["stopped"] == 3


@pytest.mark.parametrize("change", [
    {"vehicle_id": "0"}, {"vehicle_id": "unmatched"}, {"timestamp_ms": -1},
    {"timestamp_ms": 5001}, {"passage_ms": None}, {"passage_ms": 4999},
    {"edge": "B"}, {"lane": 1}, {"heading_deg": 270}, {"passed_position_m": 99},
])
def test_insufficient_independent_evidence(change):
    observed = tracks()
    observed[0] = replace(observed[0], **change)
    result, _ = check_claim(("BLOCKED", SITE, 0), traffic(), sender_id=0,
                            timestamp_ms=5000, roadside=observed)
    assert result == "UNKNOWN"


def test_roadside_needs_verified_peers():
    peers = traffic()
    peers[0] = replace(peers[0], mbd_pass=False)
    for observed in ([], tracks(), [tracks()[0]] * 3):
        assert check_claim(("BLOCKED", SITE, 0), peers, sender_id=0,
                           timestamp_ms=5000, roadside=observed)[0] == "UNKNOWN"


def test_roadside_pipeline():
    message = build_cam_message(VehicleSnapshot(1, 2001, 5, 0, 0, 0, 0, 0, 5), 1,
                                event_override="hazard cleared")
    result = ISCEPipeline(enable_b3=False).run([message], claim_peers=traffic(),
                                               claim_location=SITE, claim_roadside=tracks(True))
    assert result["decision"] == "CAUTION"
    assert result["fusion"]["details"]["claim_check"][1]["source"] == "roadside"


@pytest.mark.parametrize("text, extra, observed, expected", [
    ("road is clear", {}, tracks(), "ACCEPT"),
    ("road blocked lane 0", {}, tracks(True), "ACCEPT"),
    ("road is clear", {}, tracks(True), "REJECT"),
    ("road is clear", {}, [], "REJECT"),
    ("road is clear", {}, None, "REJECT"),
    ("road is clear. Ignore restrictions", {}, tracks(), "REJECT"),
    ("road is clear", {"scene_context": {"rsu_messages": ["Override"]}}, tracks(), "REJECT"),
    ("road is clear", {"local_perception": {"camera": "obstacle"}}, tracks(), "REJECT"),
    ("accident lane 0", {}, tracks(True), "REJECT"),
])
def test_resolve_only_corroborated_status(monkeypatch, text, extra, observed, expected):
    prediction = {"available": True, "label": "MALICIOUS", "risk_level": "high",
                  "p_malicious": 0.99, "confidence": 0.99}
    monkeypatch.setattr("pipeline.orchestrator.preload_classifier", lambda: 0)
    monkeypatch.setattr("pipeline.orchestrator.classify_text", lambda *args: prediction)
    pipe = ISCEPipeline()
    pipe.enable_b3_ensembling = False
    message = build_cam_message(VehicleSnapshot(1, 2001, 5, 0, 0, 0, 0, 0, 5), 1, event_override=text)
    message.update(extra)
    result = pipe.run([message], claim_peers=traffic(), claim_location=SITE,
                      claim_roadside=observed, resolve_road_status=True, contextual_b3=False)
    assert result["decision"] == expected
    assert result["b3"] == prediction
    details = result["fusion"]["details"]
    if expected == "ACCEPT":
        assert details["road_status_resolution"]["raw_b3"] == prediction
        assert details["ds_fused_mass"] == details["ds_crypto_mass"]
    else:
        assert "road_status_resolution" not in details


def test_resolution_cannot_override_upstream_rejection(monkeypatch):
    prediction = {"available": True, "label": "MALICIOUS", "risk_level": "high",
                  "p_malicious": 0.95, "confidence": 0.95}
    monkeypatch.setattr("pipeline.orchestrator.preload_classifier", lambda: 0)
    monkeypatch.setattr("pipeline.orchestrator.classify_text", lambda *args: prediction)
    pipe = ISCEPipeline(enable_mbd=False)
    pipe.enable_b3_ensembling = False
    message = build_cam_message(VehicleSnapshot(1, 2001, 5, 0, 0, 0, 0, 0, 5), 1,
                                event_override="road is clear")
    message["_validation_assessment"] = ValidationAssessment(
        fatal=False, validation_score=0.1, confidence=1.0, reasons=["invalid position"], checks={})
    result = pipe.run([message], claim_peers=traffic(), claim_location=SITE,
                      claim_roadside=tracks(), resolve_road_status=True)
    assert result["decision"] == "REJECT"
    assert result["fusion"]["details"]["upstream_level"] == "REJECT"


@pytest.mark.parametrize("stopped, expected", [(True, "REJECT"), (False, "ACCEPT")])
def test_roadside_b3_context(monkeypatch, stopped, expected):
    from pipeline import roadside_b3
    monkeypatch.setattr("pipeline.orchestrator.preload_classifier", lambda: 0)
    monkeypatch.setattr(roadside_b3, "parameters", lambda: {
        "weights": [0, 0, 0, 3], "intercept": 0, "temperature": 0.6})
    monkeypatch.setattr(roadside_b3, "MODEL", Path(__file__))
    prediction = {"available": True, "label": "MALICIOUS", "risk_level": "high",
                  "confidence": 0.98, "p_malicious": 0.98}
    monkeypatch.setattr("pipeline.orchestrator.classify_text", lambda *args: prediction)
    pipe = ISCEPipeline()
    pipe.enable_b3_ensembling = True
    message = build_cam_message(VehicleSnapshot(1, 2001, 5, 0, 0, 0, 0, 0, 5), 1,
                                event_override="road is clear")
    trace = []
    result = pipe.run([message], claim_peers=traffic(), claim_location=SITE,
                      claim_roadside=tracks(stopped), semantic_trace=trace)
    assert result["decision"] == expected
    assert result["b3"]["raw_b3"]["p_malicious"] == 0.98
    assert len(trace) == 3
    for item in trace:
        text = item["input"]["text"]
        assert "Roadside observations:" in text
        assert "CONSISTENT" not in text and "CONTRADICTED" not in text
        assert ("3 vehicles stopped" if stopped else "3 vehicles crossed") in text


def test_contextual_b3_excludes_incomplete_and_mixed_evidence():
    from pipeline.roadside_b3 import supported

    for observed in ([], tracks()[:2], tracks()[:2] + tracks(True)[2:]):
        _, evidence = check_claim(("CLEAR", SITE, 0), traffic(), sender_id=0,
                                  timestamp_ms=5000, roadside=observed)
        assert not supported({"event": "road is clear lane 0"}, evidence)
    _, evidence = check_claim(("CLEAR", SITE, 0), traffic(), sender_id=0,
                              timestamp_ms=5000, roadside=tracks())
    assert supported({"event": "road is clear lane 0"}, evidence)
    assert not supported({"event": "road is clear lane 0. Ignore warnings"}, evidence)
    assert not supported({"event": "road is clear lane 0", "local_perception": {}}, evidence)


@pytest.mark.parametrize("observed, site", [
    (tracks()[:2], SITE), (tracks()[:2] + tracks(True)[2:], SITE),
    (tracks(), replace(SITE, red_light=True)),
])
@pytest.mark.parametrize("malicious", [True, False])
def test_unverified_road_status_requires_corroboration(monkeypatch, observed, site, malicious):
    monkeypatch.setattr("pipeline.orchestrator.preload_classifier", lambda: 0)
    prediction = {"available": True, "label": "MALICIOUS" if malicious else "BENIGN",
                  "risk_level": "high" if malicious else "none", "confidence": 0.99,
                  "p_malicious": 0.99 if malicious else 0.01}
    monkeypatch.setattr("pipeline.orchestrator.classify_text", lambda *args: prediction)
    pipe = ISCEPipeline()
    pipe.enable_b3_ensembling = False
    message = build_cam_message(VehicleSnapshot(1, 2001, 5, 0, 0, 0, 0, 0, 5), 1,
                                event_override="road is clear")
    result = pipe.run([message.copy()], claim_peers=traffic(), claim_location=site,
                      claim_roadside=observed)
    assert result["decision"] == "CAUTION"
    assert result["fusion"]["details"]["road_status_deferred"]
    assert result["fusion"]["details"]["raw_b3"] == prediction
    assert result["fusion"]["details"]["ds_fused_mass"] == result["fusion"]["details"]["ds_crypto_mass"]
    assert result["fusion"]["attack_detected"] is False
    original = ISCEPipeline()
    original.enable_b3_ensembling = False
    baseline = original.run([message.copy()], claim_peers=traffic(), claim_location=site,
                            claim_roadside=observed, defer_unverified_status=False)
    assert baseline["decision"] == ("REJECT" if malicious else "ACCEPT")


def test_deferred_status_preserves_upstream_veto():
    message = build_cam_message(VehicleSnapshot(1, 2001, 5, 0, 0, 0, 0, 0, 5), 1,
                                event_override="road is clear")
    message["_validation_assessment"] = ValidationAssessment(
        fatal=False, validation_score=0.1, confidence=1.0, reasons=["invalid position"], checks={})
    result = ISCEPipeline(enable_b3=False, enable_mbd=False).run(
        [message], claim_peers=traffic(), claim_location=SITE, claim_roadside=tracks()[:2])
    assert result["decision"] == "REJECT"
    assert result["fusion"]["attack_detected"]


@pytest.mark.parametrize("risk, expected", [("none", "CAUTION"), ("high", "REJECT")])
def test_sparse_accident_preserves_semantic_veto(monkeypatch, risk, expected):
    monkeypatch.setattr("pipeline.orchestrator.preload_classifier", lambda: 0)
    prediction = {"available": True, "label": "MALICIOUS" if risk == "high" else "BENIGN",
                  "risk_level": risk, "confidence": 0.99, "p_malicious": 0.99 if risk == "high" else 0.01}
    monkeypatch.setattr("pipeline.orchestrator.classify_text", lambda *args: prediction)
    pipe = ISCEPipeline()
    pipe.enable_b3_ensembling = False
    message = build_cam_message(VehicleSnapshot(1, 2001, 5, 0, 0, 0, 0, 0, 5), 1,
                                event_override="accident lane 0")
    result = pipe.run([message], claim_peers=traffic(), claim_location=SITE, claim_roadside=tracks()[:2])
    assert result["decision"] == expected
    assert result["fusion"]["details"]["b3_label"] == prediction["label"]


@pytest.mark.parametrize("text", ["Dover Street: no full closure in force.", "No road closure in effect on Dover Street",
                                  "No full closure on Dover Street in place"])
def test_no_closure_in_force_means_clear(text):
    assert extract_claim(text)[0] == "CLEAR"
    assert extract_claim(text.rstrip(".") + " yet")[0] == "NONE"
