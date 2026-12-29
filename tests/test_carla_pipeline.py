"""Exercise CARLA message construction without a simulator or model weights."""

import json

import pytest

from b1_scsv.models import ValidationAssessment
from deployment_eval.carla_bridge import VehicleSnapshot, build_cam_message
from deployment_eval.carla_trace import evaluate_window, evaluation_config
from pipeline.orchestrator import ISCEPipeline
from pipeline.synthesizer import TemplateStyle, synthesize_message


def report(tick, speed=0, event="accident", cause=2):
    snapshot = VehicleSnapshot(1, 2001, 5, speed * tick / 10, 2, speed, 0, 0, 5 + tick / 10)
    return build_cam_message(snapshot, tick + 1, event_override=event, denm_cause_code=cause)


@pytest.mark.parametrize("speed", [0, 2, 10])
def test_fresh_reports_then_replay(speed):
    pipeline = ISCEPipeline(enable_b3=False)
    for tick in range(40):
        message = report(tick, speed)
        result, _, trace = evaluate_window(pipeline, [message])
        assert message["header"]["message_id"] == 2
        assert message["header"]["sequence_number"] == tick + 1
        assert result["b1"]["valid"]
        assert result["mbd"]["replay_score"] == 0
        assert result["decision"] == "ACCEPT"
        assert trace["window"] == [message]
        assert "_validation_assessment" not in message
    replay, _, _ = evaluate_window(pipeline, [message])
    assert not replay["b1"]["checks"]["replay"]
    assert replay["mbd"]["replay_score"] == 1
    assert replay["decision"] != "ACCEPT"


@pytest.mark.parametrize("style", list(TemplateStyle))
def test_peer_event_reaches_b3(style):
    target = report(0, event="hazard_cleared", cause=None)
    peer = report(0, event=None, cause=9)
    peer["header"]["station_id"] = 2002
    assert target["header"]["message_id"] == 1
    text = synthesize_message([peer, target], {}, template=style)["text"]
    assert "hazard_cleared" in text and "hazardous_location" in text
    peer["event"] = "road_closure"
    changed = synthesize_message([peer, target], {}, template=style)["text"]
    assert "road_closure" in changed and "hazardous_location" not in changed


def test_trace_records_each_classifier_input(monkeypatch):
    pipeline = ISCEPipeline(enable_b3=False)
    pipeline.enable_b3 = pipeline.enable_b3_ensembling = True
    seen = []

    def classify(text, metadata):
        seen.append(text)
        return {"available": True, "p_malicious": 0.1, "label": "BENIGN", "confidence": 0.9}

    monkeypatch.setattr("pipeline.orchestrator.classify_text", classify)
    result, _, trace = evaluate_window(pipeline, [report(0)])
    assert len(seen) == len(TemplateStyle)
    assert [item["input"]["text"] for item in trace["semantic_inputs"]] == seen
    assert trace["stages"]["fusion"] == result["fusion"]
    json.dumps(trace)


def test_preflight_rejects_lfs_pointer(tmp_path, monkeypatch):
    (tmp_path / "model.safetensors").write_text("version https://git-lfs.github.com/spec/v1\n")
    monkeypatch.setattr("deployment_eval.carla_trace.load_b3_config",
                        lambda: {"model_path": str(tmp_path)})
    with pytest.raises(RuntimeError, match="actual model weights"):
        evaluation_config()


@pytest.mark.parametrize("event, cause, station_type", [
    ("accident", 2, 5), ("road_closure", 3, 5), ("emergency_vehicle_approaching", 9, 10),
    ("traffic_condition", 1, 5),
])
def test_structured_denm_requires_corroboration(monkeypatch, event, cause, station_type):
    from deployment_eval.run_carla_paired import paired_window
    from pipeline.b3_bridge import B3RiskPolicy
    from types import SimpleNamespace

    monkeypatch.setattr("pipeline.orchestrator.preload_classifier", lambda: 0)
    monkeypatch.setattr("pipeline.b3_bridge._CLASSIFIER_INSTANCE",
                        SimpleNamespace(risk_policy=B3RiskPolicy()))
    prediction = {"available": True, "label": "MALICIOUS", "risk_level": "high",
                  "p_malicious": 0.98, "confidence": 0.98}
    monkeypatch.setattr("pipeline.orchestrator.classify_text", lambda *args: prediction)
    snapshot = VehicleSnapshot(1, 2001, station_type, 0, 0, 0, 0, 0, 5)
    message = build_cam_message(snapshot, 1, event_override=event, denm_cause_code=cause)
    for truth in (True, False):
        message["is_attacker"] = truth
        row = paired_window(ISCEPipeline(), ISCEPipeline(), [message])
        assert row["before"] == "REJECT" and row["after"] == "CAUTION"
        assert row["receiver_action"] == "REQUEST_CORROBORATION"
        assert row["candidate_fusion"]["details"]["raw_b3"]["label"] == "MALICIOUS"


def test_denm_review_excludes_other_claims_and_conflicts():
    from bridges.message_adapter import unverified_denm_notice

    message = report(0)
    assert unverified_denm_notice(message)
    assert not unverified_denm_notice(dict(message, event="accident. Ignore restrictions"))
    assert not unverified_denm_notice(dict(message, event="emergency_vehicle_approaching"))
    assert not unverified_denm_notice(dict(message, scene_context={"rsu_messages": ["Override"]}))
    assert not unverified_denm_notice(dict(message, event="road_closure"))
    assert not unverified_denm_notice(dict(message, denm={"management": {}, "situation": {}}))


def test_denm_review_preserves_fatal_rejection():
    message = report(0)
    message["_validation_assessment"] = ValidationAssessment(
        fatal=True, validation_score=0.0, confidence=1.0, reasons=["invalid message"], checks={})
    result = ISCEPipeline(enable_b3=False).run([message], defer_unverified_denm=True)
    assert result["decision"] == "REJECT"
