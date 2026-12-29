"""Check the final label against the upstream-only decision and policy floors."""

import pytest

from trust_engine.decision_engine import TrustDecisionEngine
from trust_engine.dempster_shafer import MassFunction, combine
from trust_engine.models import TrustLevel
from trust_engine.policy import TrustPolicy


RANK = [TrustLevel.ACCEPT, TrustLevel.CAUTION, TrustLevel.REJECT]
UNAVAILABLE = {"available": False}


@pytest.mark.parametrize("continuous", [False, True])
@pytest.mark.parametrize("score", [0, 0.2, 0.4, 0.5, 0.7, 0.9, 1])
@pytest.mark.parametrize("confidence", [0, 0.25, 0.95, 1])
@pytest.mark.parametrize("valid, reasons", [
    (True, []), (False, ["stale timestamp"]), (False, ["invalid position"])
])
def test_decision_floor(continuous, score, confidence, valid, reasons):
    engine = TrustDecisionEngine(TrustPolicy(use_continuous_semantic_belief=continuous))
    b1 = {"score": score, "valid": valid, "reasons": reasons}
    b2 = {"validation_score": score, "confidence_calibration": confidence,
          "validation_valid": valid}
    upstream = engine.decide(b1, b2, UNAVAILABLE)
    assert upstream.details["ds_fused_mass"] == upstream.details["ds_crypto_mass"]
    for risk, probability, floor in [
        ("none", 0.01, 0), ("none", 0.49, 0), ("low", 0.51, 1),
        ("medium", 0.75, 1), ("high", 0.99, 2)
    ]:
        semantic = {"available": True, "risk_level": risk, "p_malicious": probability,
                    "confidence": max(probability, 1 - probability),
                    "label": "BENIGN" if probability < 0.5 else "MALICIOUS"}
        result = engine.decide(b1, b2, semantic)
        fused = 2 if result.trust_score < 0.4 else 1 if result.trust_score < 0.7 else 0
        assert result.trust_level == RANK[max(RANK.index(upstream.trust_level), fused, floor)]


def test_fatal_rejection_precedes_semantics():
    result = TrustDecisionEngine().decide(
        {"fatal": True, "valid": False}, {}, {"available": True, "risk_level": "none"}
    )
    assert result.trust_level == TrustLevel.REJECT


def test_yager_order_with_three_sources():
    support = MassFunction(1, 0, 0)
    oppose = MassFunction(0, 1, 0)
    assert combine(support, oppose) == combine(oppose, support) == MassFunction.vacuous()
    assert combine(combine(support, oppose), oppose) == oppose
    assert combine(support, combine(oppose, oppose)) == MassFunction.vacuous()
