import importlib.util
import json
import re
from collections import Counter
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "b3_pilot_data", Path(__file__).resolve().parent.parent / "papers/revision/b3_pilot_data.py")
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)
ROWS = pilot.build()


def test_the_build_is_repeatable_and_passes_its_own_audit():
    assert ROWS == pilot.build()
    report = pilot.audit(ROWS)
    assert sum(report[s]["situations"] for s in pilot.PER_FAMILY) == 300


def test_every_block_needs_both_inputs():
    blocks = Counter((r["situation"], r["relation"], r["label"]) for r in ROWS)
    for name in {r["situation"] for r in ROWS}:
        assert [blocks[name, *k] for k in (("supported", 0), ("contradicted", 1), ("insufficient", 0),
                                           ("insufficient", 1))] == [2, 2, 1, 1]


@pytest.mark.parametrize("key", ["situation", "site", "claim"])
def test_the_audit_finds_leaks_between_splits(key):
    bad = json.loads(json.dumps(ROWS))
    first = next(r for r in bad if r["split"] == "train")
    next(r for r in bad if r["split"] == "test")[key] = first[key]
    with pytest.raises(SystemExit):
        pilot.audit(bad)


def test_undecided_evidence_does_not_hint_at_the_label():
    """Outdated or unrelated readings agree with the true claim about half of the time."""
    hints = []
    for row in ROWS:
        if row["reason"] != "outdated":
            continue
        shown = re.sub(r"Observed \d+ s", "", row["evidence"])
        state = int(any(w in shown for w in (" 0 passed", "500 m: 0", "0 vehicles in contact", "withdrawn")))
        hints.append((row["asserts"] != state) == row["label"])
    assert len(hints) > 100 and 0.35 < sum(hints) / len(hints) < 0.65


def test_evidence_never_carries_the_answer():
    for row in ROWS:
        assert row["claim"] not in row["evidence"]
        assert not re.search(r"support|contradict|insufficient|benign|manipul|true|false", row["evidence"], re.I)
    urgent = Counter((r["split"], r["label"]) for r in ROWS if r["urgent"])
    assert all(urgent[s, 0] == urgent[s, 1] > 0 for s in pilot.PER_FAMILY)
