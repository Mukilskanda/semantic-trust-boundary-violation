"""The development rules are fixed in code, so they are tested on made-up numbers before any scene exists."""
import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "papers/revision"))
import dev_eval as dev

TEMPLATES = [ROOT / "papers/revision" / f"dev_{name}_template.csv" for name in ("scenes", "observations")]


def scenes(count=24):
    base = dev.evidence.read_csv(TEMPLATES[0], dev.COLUMNS)[0]
    return [{**base, "scene_id": f"{family}{i}", "family": family} for family in dev.FAMILIES for i in range(count)]


def test_templates_are_valid_and_a_partial_set_is_refused():
    loaded, observations = dev.load(*TEMPLATES, partial=True)
    assert len(loaded) == 3 and len(observations) == 8
    with pytest.raises(SystemExit, match="closure: 1 scenes, expected 24"):
        dev.load(*TEMPLATES)


@pytest.mark.parametrize("change, message", [
    ({"true_says": "shut"}, "true_says is 'shut', which is not valid"), ({"lanes": "two"}, "lanes is 'two'"),
    ({"family": "weather"}, "family is 'weather'"), ({"claim_time": "14 Jan"}, "claim_time is '14 Jan'"),
    ({"claim_time": "2027-02-30T10:00"}, "claim_time 2027-02-30T10:00 does not exist"),
    ({"false_says": "clear lane 3"}, "false_says names lane 3, but the road has 2"),
    ({"checked_by": "author-1"}, "cannot verify their own scene"), ({"scene_id": "a/b"}, "scene_id is 'a/b'"),
    ({"false_claim": "the RIVER bridge is closed, take the ring road."}, "both claims are the same"),
    ({"scene_id": "x"}, "unknown scene example-1"), ({"rationale": ""}, "rationale is empty")])
def test_scene_mistakes_are_reported(tmp_path, change, message):
    path = tmp_path / "s.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, dev.COLUMNS)
        writer.writeheader()
        writer.writerow({**scenes(1)[0], "scene_id": "example-1", "family": "closure", **change})
    with pytest.raises(SystemExit, match=message):
        dev.load(path, TEMPLATES[1], partial=True)


def test_commas_outside_quotes_are_reported_instead_of_dropped(tmp_path):
    path = tmp_path / "s.csv"
    path.write_text(TEMPLATES[0].read_text(encoding="utf-8").replace('"', ""), encoding="utf-8")
    with pytest.raises(SystemExit, match="too many cells in row 2"):
        dev.load(path, TEMPLATES[1], partial=True)


def test_every_column_is_documented():
    for name in ("papers/revision/DEV_TEST.md", "docs/guides/DEV_SCENE_AUTHORS.md"):
        guide = (ROOT / name).read_text(encoding="utf-8")
        assert [c for c in [*dev.COLUMNS, *dev.OBSERVATION_COLUMNS] if f"`{c}`" not in guide] == [], name


def test_the_checker_labels_blind_and_disagreements_are_listed(tmp_path):
    rows, sheet = dev.evidence.read_csv(TEMPLATES[0], dev.COLUMNS), tmp_path / "blind.csv"
    dev.blind(rows, sheet)
    text = sheet.read_text(encoding="utf-8-sig")
    assert not any(word in text for word in ("example-", "true_", "false_", "The bridge is closed, not open."))
    filled = list(csv.DictReader(text.splitlines()))
    facts = {r["true_claim"] for r in rows}
    for row in filled:
        row["label"] = "benign" if row["claim"] in facts else "manipulation"
    filled[0]["label"] = "indeterminate"

    def save(content):
        with sheet.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, filled[0])
            writer.writeheader()
            writer.writerows(content)
    save(filled)
    result = dev.compare_labels(rows, sheet)
    assert result["messages"] == 6 and result["agreement"] == pytest.approx(5 / 6) and len(result["discuss"]) == 1
    save(filled[1:])
    with pytest.raises(SystemExit, match="exactly the claims"):
        dev.compare_labels(rows, sheet)


def test_split_is_40_and_80_whole_scenes_balanced_by_family():
    explore, confirm = (dev.split(scenes(), part) for part in ("explore", "confirm"))
    assert (len(explore), len(confirm)) == (40, 80)
    assert not {s["scene_id"] for s in explore} & {s["scene_id"] for s in confirm}
    assert all(sum(s["family"] == f for s in explore) == 8 for f in dev.FAMILIES)
    assert dev.split(list(reversed(scenes())), "explore")[0]["scene_id"] in {s["scene_id"] for s in explore}


def test_a_scene_gives_six_messages_that_differ_only_as_intended():
    rows = dev.expand(scenes(1)[:1])
    assert [(r["label"], r["state"]) for r in rows] == [
        (label, state) for label in ("benign", "manipulation") for state in dev.STATES]
    assert rows[1]["peer_reports"] == "" and rows[0]["peer_reports"] == rows[3]["peer_reports"]
    assert not any("reference_facts" in r or "rationale" in r for r in rows)


def test_evidence_only_adds_alerts_unless_it_may_clear():
    ok = {"upstream": "ACCEPT", "upstream_score": 1.0, "upstream_confidence": 0.46}
    results = [ok, ok, ok, {**ok, "upstream": "CAUTION"}]
    found = [("CONTRADICTED", ""), ("UNKNOWN", ""), ("CONSISTENT", ""), ("CONSISTENT", "")]
    verdicts = {n: found for n in ("from text", "from coded meaning")}
    arms = dev.decisions(results, {"bare claim": [0.1, 0.1, 0.9, 0.9]}, verdicts)
    assert arms["bare claim"] == ["ACCEPT", "ACCEPT", "REJECT", "REJECT"]
    assert arms["bare claim + check from text"] == ["CAUTION", "ACCEPT", "REJECT", "REJECT"]
    assert arms["bare claim + check may clear"] == ["CAUTION", "ACCEPT", "ACCEPT", "CAUTION"]  # upstream stays


def test_input_rule():
    good = {"fpr": (-0.10, -0.15, -0.01), "recall": (-0.01, -0.05, 0.02)}
    assert dev.input_passes(good)
    assert not dev.input_passes({**good, "fpr": (-0.10, -0.2, 0.0)})
    assert not dev.input_passes({**good, "recall": (-0.01, -0.051, 0.02)})


def test_exploration_picks_the_best_f1_among_inputs_with_fewer_false_alarms():
    a, b = {"fpr": (-0.1, 0, 0), "f1": (0.05, 0, 0)}, {"fpr": (-0.2, 0, 0), "f1": (0.04, 0, 0)}
    assert dev.choose({"bare claim": a, "claim and reports": b}) == "bare claim"
    assert dev.choose({"bare claim": {**a, "fpr": (0.0, 0, 0)}, "claim and reports": b}) == "claim and reports"
    assert dev.choose({"bare claim": {**a, "fpr": (0.0, 0, 0)}}) is None


def test_evidence_rule():
    good = {"caught": (0.2, 0.01, 0.4), "false_alarms": (0.02, 0, 0.05), "unchanged_without_reports": True}
    assert dev.evidence_passes(good)
    for change in ({"caught": (0.19, 0.01, 0.4)}, {"caught": (0.2, 0.0, 0.4)}, {"false_alarms": (0.03, 0, 0.05)},
                   {"unchanged_without_reports": False}, {"caught": None}):
        assert not dev.evidence_passes({**good, **change})


def test_evidence_gain_counts_only_what_the_check_added():
    rows = dev.expand(scenes(1)[:4])
    base = ["ACCEPT"] * len(rows)
    design = ["CAUTION" if (r["label"], r["state"]) == ("manipulation", "accurate") else "ACCEPT" for r in rows]
    gain = dev.evidence_gain(rows, {"b": base, "d": design}, "b", "d")
    assert gain == {"checkable_false_claims": 4, "caught": (1.0, 1.0, 1.0), "false_alarms": (0.0, 0.0, 0.0),
                    "unchanged_without_reports": True}
