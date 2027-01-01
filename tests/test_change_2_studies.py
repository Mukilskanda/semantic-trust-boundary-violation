"""The receiver timing summary and the collusion candidate of the second revision."""
import importlib
import sys
from pathlib import Path

import pytest

FOLDER = Path(__file__).resolve().parent.parent / "papers/revision"
sys.path.insert(0, str(FOLDER))


def timing_rows(timing, seed=1):
    rows = []
    for name, (_, _, honest, _) in timing.SCENARIOS.items():
        held = name == "blocked_exit"
        rows.append({"seed": seed, "scenario": name, "honest": honest, "event": "road is clear",
                     "trust": "CAUTION" if held else "ACCEPT" if honest else "REJECT",
                     "outcome": {"1000 ms": ["TIMEOUT", 5000, 0], "500 ms": ["RELEASED", 4500, 1]} if held else {}})
    return rows


def test_timing_summary_counts_false_forwards_and_rejects_missing_cases():
    pytest.importorskip("traci")
    timing = importlib.import_module("receiver_timing")
    rows = timing_rows(timing)
    report = timing.summarize(rows)
    honest = timing.SCENARIOS["blocked_exit"][2]
    assert report["cases"] == 16
    assert report["arms"]["1000 ms"]["false_forwards"] == 0
    assert report["arms"]["500 ms"]["false_forwards"] == (0 if honest else 1)
    with pytest.raises(AssertionError, match="missing"):
        timing.summarize(rows[1:])
    with pytest.raises(AssertionError, match="twice"):
        timing.summarize(rows + rows[:1])


def test_collusion_candidate_never_excuses_impossible_motion():
    study = importlib.import_module("collusion_study")
    messages, tracks = study.scene("true_claim_false_motion", 7101)
    today = study.replay(messages, False, lambda _: False)
    excused = study.replay(messages, False, lambda _: True)
    fast = [i for i, m in enumerate(messages) if m["header"]["station_id"] >= 20300]
    assert len(fast) == 3
    assert any(today[i]["decision"] != "ACCEPT" for i in fast)
    original = study.mbd.mbd_layer
    with study.collusion_rule(lambda: True):
        assert study.mbd.mbd_layer is not original
    assert study.mbd.mbd_layer is original
    assert len(excused) == len(today)


def test_without_tracks_no_claim_is_confirmed():
    study = importlib.import_module("collusion_study")
    for kind in ("genuine_no_tracks", "genuine_conflicting_tracks", "genuine_wrong_association"):
        messages, tracks = study.scene(kind, 7101)
        decisions = study.replay(messages, False, lambda _: False)
        assert "CONSISTENT" not in study.support(messages, tracks, decisions), kind
