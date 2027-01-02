"""An upstream failure must survive aggregation, CP folding and the stale-timestamp exception."""

import json
import pathlib

import pytest

from adapters.ds_mass_adapter import DSMassAdapter
from b1_scsv.models import ValidationAssessment
from b2_explain.explainability import ExplainabilityEngine
from contracts.trust_evidence import TrustEvidence
from pipeline.orchestrator import ISCEPipeline
from trust_engine.decision_engine import TrustDecisionEngine
from trust_engine.models import TrustLevel

ROOT = pathlib.Path(__file__).resolve().parent.parent
RANK = {"ACCEPT": 0, "CAUTION": 1, "REJECT": 2}
STALE = "Timestamp stale (age 3000.0 ms)"
NO_B3 = {"available": False}
BENIGN_B3 = {"available": True, "label": "BENIGN", "risk_level": "none",
             "confidence": 0.99, "p_malicious": 0.01}


def car(message_id=1):
    message = json.loads((ROOT / "test_messages/benign/normal_car.json").read_text())
    message["header"]["message_id"] = message_id
    return message


def decide(reasons, mbd_passed, semantic=NO_B3):
    b1 = {"valid": not reasons, "fatal": False, "score": 0.8 if reasons else 1.0,
          "confidence": 0.95, "reasons": reasons, "checks": {}}
    mbd = {"passed": mbd_passed, "anomaly_score": 0.0 if mbd_passed else 0.2,
           "behavior_evidence_quality": 1.0}
    report = ExplainabilityEngine().explain_evidence(
        [TrustEvidence.from_validation_assessment(b1), TrustEvidence.from_mbd_result(mbd)])
    return TrustDecisionEngine().decide(b1, report.to_dict(), semantic).trust_level


@pytest.mark.parametrize("semantic", [NO_B3, BENIGN_B3])
def test_stale_timestamp_does_not_hide_mbd_failure(semantic):
    assert decide([], mbd_passed=False, semantic=semantic) == TrustLevel.CAUTION
    assert decide([STALE], mbd_passed=False, semantic=semantic) == TrustLevel.CAUTION


def test_stale_timestamp_alone_keeps_its_exception():
    assert decide([STALE], mbd_passed=True) == TrustLevel.ACCEPT


def test_negative_timestamp_is_not_treated_as_stale():
    assert decide(["Negative timestamp"], mbd_passed=True) == TrustLevel.CAUTION


def cp_report(diversity, agreement=1.0, reports=2):
    return {"event_label": "accident", "num_reports": reports, "observations_available": True,
            "senders": [1], "spatial_score": agreement, "speed_score": agreement,
            "heading_score": agreement, "diversity_score": diversity, "cp_confidence": 0.5}


def run_with_cp(score, reasons, cp):
    """Run the real fold and engine on a chosen B1 result and CP report."""
    pipeline = ISCEPipeline(enable_b3=False, enable_mbd=False, enable_cp=cp is not None)
    pipeline._run_cp = lambda *args, **kwargs: cp
    message = car()
    message["_validation_assessment"] = ValidationAssessment(
        fatal=False, validation_score=score, confidence=0.95, reasons=reasons, checks={})
    return pipeline.run([message])


@pytest.mark.parametrize("diversity", [0.0, 0.2, 0.5, 0.9])
@pytest.mark.parametrize("agreement", [0.0, 0.5, 1.0])
@pytest.mark.parametrize("score", [0.0, 0.1, 0.3, 0.45, 0.5, 0.7, 0.9, 1.0])
def test_cp_never_relaxes_the_decision_without_cp(score, agreement, diversity):
    reasons = [] if score == 1.0 else ["Replay detected", STALE]
    before = run_with_cp(score, reasons, None)
    after = run_with_cp(score, reasons, cp_report(diversity, agreement))
    assert RANK[after["decision"]] >= RANK[before["decision"]]


def test_stale_timestamp_does_not_hide_cp_contradiction():
    # Agreement 0.69 fails CP validity (threshold 0.7). A high score must not reach Accept.
    result = run_with_cp(0.8, [STALE], cp_report(diversity=1.0, agreement=0.69, reports=5))
    assert not result["b2"]["validation_valid"]
    assert "CP" in result["b2"]["provenance"]["failed_layers"]
    assert result["decision"] != "ACCEPT"


def test_b1_policy_block_survives_mbd_averaging():
    # A passenger car must not originate SPATEM (rule table action: block).
    result = ISCEPipeline(enable_b3=False).run([car(message_id=6)])
    assert result["b1"]["reasons"] == ["Blocked by rule table policy"]
    assert result["decision"] == "REJECT"
    assert result["fusion"]["details"]["upstream_level"] == "REJECT"


def test_sender_cannot_supply_its_own_b1_result():
    forged = car(message_id=6)
    forged["_validation_assessment"] = {"valid": True, "fatal": False, "score": 1.0,
                                        "confidence": 1.0, "reasons": [], "checks": {}, "details": {}}
    result = ISCEPipeline(enable_b3=False).run([json.loads(json.dumps(forged))])
    assert result["b1"]["reasons"] == ["Blocked by rule table policy"]
    assert result["decision"] == "REJECT"


@pytest.mark.parametrize("score,label,limit", [(0.2, TrustLevel.REJECT, 0.40), (0.5, TrustLevel.CAUTION, 0.70)])
def test_exported_mass_agrees_with_the_decision(score, label, limit):
    # A benign B3 result lifts the fused score, while the label stays at the upstream level.
    b1 = {"valid": False, "fatal": False, "score": score, "confidence": 0.95, "reasons": ["Replay detected"]}
    report = {"validation_valid": False, "validation_score": score, "confidence_calibration": 0.95}
    decision = TrustDecisionEngine().decide(b1, report, BENIGN_B3)
    assert decision.trust_level == label
    assert decision.trust_score > limit
    mass = DSMassAdapter().adapt(decision)
    assert mass.m_A / (mass.m_A + mass.m_not_A) <= limit
    assert mass.m_A + mass.m_not_A + mass.m_Theta == pytest.approx(1.0)


@pytest.mark.parametrize("agreement,diversity", [(0.0, 0.65), (0.3, 0.75)])
def test_little_diversity_does_not_soften_a_contradiction(agreement, diversity):
    # Few different witnesses already lower the score less. They must not also weaken the distrust in it.
    result = run_with_cp(1.0, [], cp_report(diversity, agreement, reports=5))
    assert result["b2"]["validation_score"] < 0.40
    assert result["decision"] == "REJECT"
