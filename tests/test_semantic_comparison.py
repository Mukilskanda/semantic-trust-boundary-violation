import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "papers/revision"))

from semantic_comparison import LEVELS, SIMPLE, rules


def row(upstream="ACCEPT", b3="ACCEPT", p="0.1", trust="1.0", sure="0.5"):
    return {"upstream": upstream, "b3_only": b3, "p_malicious": p, "upstream_score": trust, "upstream_confidence": sure}


def test_floors_never_relax_the_upstream_decision():
    # A confident benign B3 score would otherwise lift a weakly supported rejection.
    found = rules(row(upstream="REJECT", p="0.01", trust="0.3", sure="0.2"))
    assert found["Yager, no floors"] != "REJECT"
    for name in SIMPLE:
        assert found[name.removesuffix(", no floors") + ", with floors"] == "REJECT"


def test_floors_only_add_severity():
    for p in ("0.05", "0.55", "0.99"):
        found = rules(row(b3="REJECT" if p == "0.99" else "ACCEPT", p=p))
        for name in SIMPLE:
            assert LEVELS.index(found[name.removesuffix(", no floors") + ", with floors"]) >= LEVELS.index(found[name])


def test_fatal_upstream_failure_rejects_under_every_rule():
    assert set(rules(row(upstream="REJECT", b3="REJECT", p="")).values()) == {"REJECT"}
