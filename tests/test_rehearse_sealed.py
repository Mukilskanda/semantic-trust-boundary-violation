import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "papers/revision"))

from rehearse_sealed import changed, scenes


def test_a_changed_decision_or_probability_is_found_but_gpu_rounding_is_not():
    before = {"Full STBV": ["ACCEPT", "REJECT"], "p B3 only": ["0.5", "0.25"]}
    assert changed(before, {**before, "p B3 only": ["0.50000002", "0.25"]}) == set()
    assert changed(before, {**before, "p B3 only": ["0.51", "0.25"]}) == {"p B3 only"}
    assert changed(before, {**before, "Full STBV": ["CAUTION", "REJECT"]}) == {"Full STBV"}
    assert changed(before, {"Full STBV": before["Full STBV"]}) == {"p B3 only"}


def test_invented_scenes_are_balanced_and_do_not_give_away_the_label():
    rows, readings = scenes(4)
    assert Counter((r["says"], r["label"]) for r in rows) == dict.fromkeys(
        [(s, l) for s in ("blocked", "clear") for l in ("benign", "manipulation")], 10)
    assert len(readings) == 2 * len({r["scene_id"] for r in rows}) == 40
