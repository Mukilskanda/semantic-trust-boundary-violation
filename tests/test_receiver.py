from types import SimpleNamespace
from dataclasses import replace

import pytest

from simulation import Receiver, llm_dispatcher
from trust_engine.models import TrustLevel


def decision(level):
    return SimpleNamespace(trust_level=level)


@pytest.mark.parametrize("event", ["EMERGENCY_BRAKE", "OBSTACLE", "AMBULANCE", "ROAD_WORK", "SPAT"])
def test_caution_blocks_action_before_ttc_or_forwarding(event):
    result = llm_dispatcher(decision(TrustLevel.CAUTION), {"event": event, "distance": 1},
                            ego_speed=60, confidence_gate=False)
    assert result["decision"] == "REQUEST_CORROBORATION"


def test_receiver_requests_then_releases_exactly_once():
    requests = []
    def verify(request, observation, now):
        if observation == request.site:
            return decision(TrustLevel.ACCEPT)

    receiver = Receiver(requests.append, verify)
    scene = {"event": "OBSTACLE", "distance": 1}
    result = receiver.receive(decision(TrustLevel.CAUTION), scene, site=("east", 100),
                              now_ms=500, ego_speed=60)
    key = result["request_id"]
    assert len(requests) == 1 and requests[0].request_id == key
    scene["event"] = "ROAD_WORK"
    assert receiver.respond(key, ("west", 100), now_ms=600)["decision"] == "HOLD"
    assert receiver.respond(key, ("east", 100), now_ms=500)["decision"] == "HOLD"
    assert receiver.respond(key, ("east", 100), now_ms=700)["decision"] == "EMERGENCY_BRAKE"
    assert receiver.respond(key, ("east", 100), now_ms=800)["decision"] == "IGNORE"
    assert not receiver.pending


@pytest.mark.parametrize("level, outcome", [(TrustLevel.CAUTION, "HOLD"), (TrustLevel.REJECT, "REJECT")])
def test_unresolved_or_rejected_response(level, outcome):
    receiver = Receiver(lambda request: None, lambda *args: decision(level))
    result = receiver.receive(decision(TrustLevel.CAUTION), {"event": "ROAD_WORK"}, site=(), now_ms=0)
    assert receiver.respond(result["request_id"], None, now_ms=100)["decision"] == outcome


def test_expiry_and_unknown_requests():
    receiver = Receiver(lambda request: None, lambda *args: decision(TrustLevel.ACCEPT))
    result = receiver.receive(decision(TrustLevel.CAUTION), {"event": "SPAT"}, site=(), now_ms=100)
    key = result["request_id"]
    assert receiver.respond("unknown", None, now_ms=200)["decision"] == "IGNORE"
    assert receiver.respond(key, None, now_ms=5101)["decision"] == "IGNORE"
    assert not receiver.pending
    result = receiver.receive(decision(TrustLevel.CAUTION), {"event": "SPAT"}, site=(), now_ms=6000)
    assert receiver.expire(11000) == [result["request_id"]]
    assert not receiver.pending


@pytest.mark.parametrize("waited_ms, released", [(4999, True), (5000, False), (5001, False)])
def test_five_second_deadline_expires_at_the_boundary(waited_ms, released):
    def request():
        receiver = Receiver(lambda request: None, lambda *args: decision(TrustLevel.ACCEPT))
        result = receiver.receive(decision(TrustLevel.CAUTION), {"event": "SPAT"}, site=(), now_ms=100)
        return receiver, result["request_id"]

    receiver, key = request()
    reply = receiver.respond(key, None, now_ms=100 + waited_ms)
    assert reply["decision"] == ("FORWARD_TO_LLM" if released else "IGNORE")
    assert released or reply["reason"] == "EXPIRED"
    receiver, key = request()
    assert receiver.expire(100 + waited_ms) == ([] if released else [key])


def test_transport_failure_cannot_release():
    def fail(request):
        raise OSError("offline")

    receiver = Receiver(fail, lambda *args: decision(TrustLevel.ACCEPT))
    with pytest.raises(OSError):
        receiver.receive(decision(TrustLevel.CAUTION), {"event": "ROAD_WORK"}, site=(), now_ms=0)
    assert not receiver.pending


def test_non_caution_does_not_send():
    requests = []
    receiver = Receiver(requests.append, lambda *args: None)
    for level, expected in [(TrustLevel.REJECT, "REJECT"), (TrustLevel.ACCEPT, "FORWARD_TO_LLM")]:
        assert receiver.receive(decision(level), {"event": "SPAT"}, site=(), now_ms=0)["decision"] == expected
    assert requests == []


def test_roadside_receiver_requires_fresh_verified_evidence():
    from cp.claim_check import Location, PeerState, RoadsideObservation
    from deployment_eval.carla_bridge import VehicleSnapshot, build_cam_message
    from pipeline.orchestrator import ISCEPipeline
    from pipeline.roadside_receiver import RoadsideReceiver

    site = Location("east", 100, 90, 1, False)
    message = build_cam_message(VehicleSnapshot(99, 99, 5, 0, 0, 0, 0, 0, 5), 1,
                                event_override="road blocked lane 0")
    peers = [PeerState(str(i), 6000, "east", 0, 90, 90, 0, 50, True, True, True)
             for i in range(3)]
    tracks = [RoadsideObservation(p.vehicle_id, 6000, "east", 0, 90, 90, 0, 50) for p in peers]
    result = ISCEPipeline(enable_b3=False).run([message.copy()], claim_peers=[],
                                                claim_location=site, claim_roadside=[])
    requests = []
    receiver = RoadsideReceiver(requests.append)
    initial = receiver.receive(message, result, site, now_ms=5000)
    key = initial["request_id"]
    assert len(requests) == 1 and requests[0].request_id == key
    for location, records, observed in (
        (replace(site, edge="west"), peers, tracks),
        (replace(site, red_light=True), peers, tracks),
        (site, peers, [replace(t, timestamp_ms=5000) for t in tracks]),
        (site, peers, tracks[:2]),
        (site, [replace(p, verified=False) for p in peers], tracks),
        (site, peers, [replace(t, position_m=120, speed_kmh=45, passed_position_m=100,
                              passage_ms=5500) for t in tracks]),
    ):
        assert receiver.respond(key, location, records, observed, now_ms=6000)["decision"] == "HOLD"
    assert receiver.respond(key, site, peers, tracks, now_ms=6000)["decision"] == "FORWARD_TO_LLM"
    assert receiver.respond(key, site, peers, tracks, now_ms=6001)["decision"] == "IGNORE"


def test_slow_traffic_requires_proof_of_new_passage():
    from cp.claim_check import Location, PeerState, RoadsideObservation, check_claim

    site = Location("east", 100, 90, 1, False)
    peers = [PeerState(str(i), 6000, "east", 0, 90, 90, 10, 50, True, True, True)
             for i in range(3)]
    tracks = [RoadsideObservation(str(i), 6000, "east", 0, 110, 90, 10, 50, 100, when)
              for i, when in enumerate((3000, 5500))]
    tracks.append(RoadsideObservation("2", 6000, "east", 0, 90, 90, 10, 50))

    def check(observed, location=site, status="CLEAR", since=5000):
        return check_claim((status, location, 0), peers, sender_id=99, timestamp_ms=6000,
                           roadside=observed, corroboration_since_ms=since)

    verdict, evidence = check(tracks)
    assert verdict == "CONSISTENT" and evidence["fresh_passage_ids"] == ["1"]
    assert check(tracks, since=None)[0] == "UNKNOWN"
    assert check(tracks, status="BLOCKED")[0] == "UNKNOWN"
    assert check(tracks, replace(site, red_light=True))[0] == "UNKNOWN"
    assert check(tracks[:2])[0] == "UNKNOWN"
    assert check([replace(tracks[0], passage_ms=None), *tracks[1:]])[0] == "UNKNOWN"
    assert check([tracks[0], replace(tracks[1], passage_ms=5000), tracks[2]])[0] == "UNKNOWN"
    assert check([*tracks[:2], replace(tracks[2], speed_kmh=0)])[0] == "UNKNOWN"
    assert check([tracks[0], replace(tracks[1], passage_ms=6500), tracks[2]])[0] == "UNKNOWN"


def test_signal_survey_needs_complete_stop_line_and_exit_coverage():
    from cp.claim_check import Location, PeerState, RoadsideObservation
    from pipeline.roadside_survey import LaneView, SiteSurvey, signal_queue_evidence

    site = Location("east", 97, 90, 2, True)
    approach = (("1", 99, 5), ("2", 91, 5), ("3", 83, 5))
    views = (LaneView(0, 100, "r", approach, False), LaneView(1, 100, "r", (), False))
    survey = SiteSurvey("east", 97, 6000, views)
    peers = [PeerState(v, 6000, "east", 0, x, 90, 0, 50, True, True, True)
             for v, x, _ in approach]
    tracks = [RoadsideObservation(p.vehicle_id, 6000, "east", 0, p.position_m, 90, 0, 50)
              for p in peers]

    def check(value, records=peers, observations=tracks):
        return signal_queue_evidence(value, site, 99, records, observations, 5000, 6000)

    assert check(survey)["peer_ids"] == ["1", "2", "3"]
    assert check(replace(survey, timestamp_ms=5000)) is None
    assert check(replace(survey, edge="west")) is None
    assert check(replace(survey, lanes=views[:1])) is None
    assert check(replace(survey, lanes=(views[0], replace(views[1], exit_occupied=True)))) is None
    assert check(replace(survey, lanes=(views[0], replace(views[1], signal="G")))) is None
    assert check(survey, peers[:2]) is None
    assert check(survey, observations=[replace(tracks[0], timestamp_ms=5000), *tracks[1:]]) is None
    gap = (approach[0], approach[1], ("3", 75, 5))
    assert check(replace(survey, lanes=(replace(views[0], approach=gap), views[1])),
                 observations=[*tracks[:2], replace(tracks[2], position_m=75)]) is None


def test_roadside_answer_may_arrive_while_the_request_is_sent():
    from cp.claim_check import Location, PeerState, RoadsideObservation
    from deployment_eval.carla_bridge import VehicleSnapshot, build_cam_message
    from pipeline.orchestrator import ISCEPipeline
    from pipeline.roadside_receiver import RoadsideReceiver

    site = Location("east", 100, 90, 1, False)
    message = build_cam_message(VehicleSnapshot(99, 99, 5, 0, 0, 0, 0, 0, 5), 1,
                                event_override="road blocked lane 0")
    peers = [PeerState(str(i), 6000, "east", 0, 90, 90, 0, 50, True, True, True) for i in range(3)]
    tracks = [RoadsideObservation(p.vehicle_id, 6000, "east", 0, 90, 90, 0, 50) for p in peers]
    result = ISCEPipeline(enable_b3=False).run([message.copy()], claim_peers=[],
                                                claim_location=site, claim_roadside=[])
    answers = []
    receiver = RoadsideReceiver(lambda request: answers.append(
        receiver.respond(request.request_id, site, peers, tracks, now_ms=6000)))
    receiver.receive(message, result, site, now_ms=5000)
    assert answers[0]["decision"] == "FORWARD_TO_LLM"
    assert not receiver._reports

    def broken(request):
        raise ConnectionError
    receiver = RoadsideReceiver(broken)
    with pytest.raises(ConnectionError):
        receiver.receive(message, result, site, now_ms=5000)
    assert not receiver._reports
