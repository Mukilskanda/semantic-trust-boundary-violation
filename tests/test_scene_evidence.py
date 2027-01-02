"""Which claims the existing road-status check can judge, and what missing or poor evidence does."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "papers/revision"))
import scene_evidence as ev

SCENE = {"location": "River bridge", "lanes": "2", "red_light": "no"}


def seen(status="stopped", lane=1, vehicles=3, source="roadside_camera", **changes):
    speed = {"stopped": "0", "slow": "20", "flowing": "48"}[status]
    return {"scene_id": "s", "source_type": source, "source_id": "c1", "seconds_before": "1", "location": "river bridge",
            "road_status": status, "lane": str(lane), "vehicles": str(vehicles), "speed_kmh": speed, "limit_kmh": "50",
            "detail": "", **changes}


BOTH = [seen(lane=1), seen(lane=2)]


@pytest.mark.parametrize("says, rows, expected", [
    ("blocked", BOTH, "CONSISTENT"),
    ("clear", BOTH, "CONTRADICTED"),
    ("clear", [seen("flowing")], "CONSISTENT"),
    ("blocked lane 1", [seen("flowing")], "CONTRADICTED"),
    ("blocked lane 1", [seen("flowing", source="vehicle")], "CONTRADICTED"),
    ("blocked lane 2", [seen(lane=2)], "CONSISTENT"),  # lanes are counted from 1
])
def test_road_status_claims_are_judged(says, rows, expected):
    assert ev.verdict(ev.meaning(says), SCENE, rows)[0] == expected


@pytest.mark.parametrize("rows, scene, reason", [
    ([], {}, "insufficient coverage"),
    ([seen(vehicles=2)], {}, "insufficient coverage"),
    ([seen(vehicles=2), seen(vehicles=2, source="roadside_radar", source_id="r1")], {}, "insufficient coverage"),
    ([seen(seconds_before="5.1")], {}, "insufficient coverage"),
    ([seen(location="Mill road")], {}, "insufficient coverage"),
    ([seen(lane=2)], {}, "insufficient coverage"),
    ([seen("slow")], {}, "mixed motion"),
    ([seen(), seen("flowing", source="roadside_radar")], {}, "mixed motion"),
    ([seen()], {"red_light": "yes"}, "red light or unknown signal state"),
    ([seen(road_status="other", detail="ambulance with lights on")], {}, "insufficient coverage"),
])
def test_missing_or_poor_evidence_gives_no_verdict(rows, scene, reason):
    assert ev.verdict(ev.meaning("blocked lane 1"), {**SCENE, **scene}, rows) == ("UNKNOWN", reason)


def test_other_claims_and_old_observations_give_no_verdict():
    assert ev.verdict(ev.meaning("other"), SCENE, BOTH)[0] == "UNKNOWN"
    assert ev.verdict(ev.meaning("clear"), SCENE, BOTH, extra_age_s=10)[0] == "UNKNOWN"


def test_b3_can_be_given_the_same_counts_as_the_check():
    assert ev.readings_text(ev.meaning("clear"), SCENE, BOTH) == (
        "Roadside observations: 6 vehicles stopped before the site; 0 vehicles crossed at free flow; 0 other movements.")
    assert ev.readings_text(ev.meaning("other"), SCENE, BOTH) == ev.readings_text(ev.meaning("clear"), SCENE, []) == ""


def test_the_claim_is_read_from_its_words():
    assert ev.read_text("Road closure lane 2") == ("BLOCKED", 2)
    assert ev.read_text("The river bridge is shut, take the ring road.") == ("BLOCKED", None)
    assert ev.read_text("Take the ring road, the river bridge is shut on Sundays.") == ("NONE", None)


def test_observation_mistakes_are_reported():
    assert ev.observation_problems([seen()]) == []
    problems = ev.observation_problems([seen(speed_kmh="40"), seen(lane="left"), seen(road_status="other"),
                                        seen(source_type="satellite"), seen(seconds_before="-1"),
                                        seen(vehicles="")])
    for text in ("is 'flowing', not 'stopped'", "lane is 'left'", "detail is empty", "must be empty for other",
                 "source_type is 'satellite'", "seconds_before is '-1'", "are needed"):
        assert any(text in p for p in problems), text
