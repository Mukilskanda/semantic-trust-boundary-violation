"""The development rules are fixed in code, so they are tested on made-up numbers before any scene exists."""
import csv
import sys
from collections import Counter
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
    dev.blind(rows, [sheet])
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
    result = dev.compare_labels(rows, [sheet])
    assert result["messages"] == 6 and result["agreement"] == pytest.approx(5 / 6) and len(result["discuss"]) == 1
    save(filled[1:])
    with pytest.raises(SystemExit, match="exactly the claims"):
        dev.compare_labels(rows, [sheet])


def test_two_checkers_get_half_of_every_topic_and_author_with_both_claims_of_a_scene_together(tmp_path):
    rows = full_set()[0]
    sheets = [tmp_path / "c1.csv", tmp_path / "c2.csv"]
    dev.blind(rows, sheets)
    scene_of = {r[c]: r for r in rows for c in ("true_claim", "false_claim")}
    parts = [list(csv.DictReader(s.read_text(encoding="utf-8-sig").splitlines())) for s in sheets]
    for part in parts:
        assert len(part) == 120 and [r["scene"] for r in part] == [str(i // 2 + 1) for i in range(120)]
        found = [scene_of[r["claim"]] for r in part]
        assert all(a is b for a, b in zip(found[::2], found[1::2]))
        assert set(Counter((r["family"], r["author_id"]) for r in found[::2]).values()) == {6}
        first = sum(r["claim"] == s["true_claim"] for r, s in zip(part[::2], found[::2]))
        assert 15 < first < 45  # the true claim is not always on top
    assert not {r["claim"] for r in parts[0]} & {r["claim"] for r in parts[1]}


def full_set():
    """120 made-up scenes with the right shape and meaningless words. Two authors write in every family."""
    readings, rows = dev.evidence.read_csv(TEMPLATES[1], dev.OBSERVATION_COLUMNS)[:4], []
    made = scenes()
    for i, s in enumerate(made):
        s.update(scene_id=f"s{i}", author_id=f"a{i % 2}", checked_by=f"a{1 - i % 2}",
                 **{c: f"{c} {i}" for c in ("true_claim", "false_claim", "reference_facts", "accurate_reports",
                                            "faulty_reports")})
        rows += [{**r, "scene_id": f"s{i}"} for r in readings]
    return made, rows


def changed(scene=None, reading=None):
    made, rows = full_set()
    made[0].update(scene or {})
    rows[0].update(reading or {})
    return dev.problems(made, rows)


def test_a_complete_set_has_no_problems():
    assert dev.problems(*full_set()) == ([], [])


@pytest.mark.parametrize("scene, reading, message", [
    ({"scene_id": "s1"}, {}, "s1: this scene_id is used by 2 rows"),
    ({"scene_id": "example-9"}, {}, "example-9: this is an example"),
    ({"true_claim": "TRUE_claim  5"}, {}, "s0, s5: the same claim is used in several scenes"),
    ({"reference_facts": "reference_facts 7"}, {}, "s0, s7: the same reference facts"),
    ({"faulty_reports": "accurate_reports 0"}, {}, "accurate and faulty reports are the same"),
    ({"family": "accident"}, {}, "closure: 23 scenes, expected 24"),
    ({"accurate_reports": "The road surface is wet and visibility is poor. " * 20}, {}, "cannot see every report"),
    ({}, {"lane": "3"}, "measured lane 3, but the road has 2"),
    ({}, {"lane": "2"}, "measured lane 2 more than once at the same moment"),
    ({}, {"source_type": "vehicle"}, "camera-7 has more than one source_type"),
    ({}, {"scene_id": "s1"}, "measured lane 1 more than once"),
    ({}, {"seconds_before": "-3"}, "observations row 2: seconds_before is '-3'")])
def test_each_mistake_must_be_fixed(monkeypatch, scene, reading, message):
    if "see every report" not in message:
        monkeypatch.setattr(dev, "visibility", lambda *args: [])  # slow, and tested above
    if scene.get("family"):
        scene = {**scene, "family": next(f for f in dev.FAMILIES if f != scenes()[0]["family"])}
        message = f"{scenes()[0]['family']}: 23 scenes, expected 24"
    wrong, _ = changed(scene, reading)
    assert any(message in w for w in wrong), wrong


@pytest.mark.parametrize("scene, reading, message", [
    ({"accurate_reports": "accurate_reports 9"}, {}, "s0, s9: the same report"),
    ({}, {"location": "Rver bridge"}, "but the scene is at 'River bridge'"),
    ({}, {"seconds_before": "900"}, "Is the unit right?"),
    ({}, {"road_status": "flowing", "speed_kmh": "300", "lane": "2"}, "300 km/h. Is that right?")])
def test_unusual_entries_are_left_for_a_person(monkeypatch, scene, reading, message):
    monkeypatch.setattr(dev, "visibility", lambda *args: [])
    _, review = changed(scene, reading)
    assert any(message in r for r in review), review


def test_missing_observations_and_one_author_per_family(monkeypatch):
    monkeypatch.setattr(dev, "visibility", lambda *args: [])
    made, rows = full_set()
    for s in made:
        s["author_id"], s["checked_by"] = ("a0", "a1") if s["family"] == made[0]["family"] else (s["author_id"], "c")
    wrong, review = dev.problems(made, rows[2:])
    assert "s0: no accurate observations" in wrong
    assert [r.split(":")[0] for r in review] == [made[0]["family"]]


def test_copies_and_look_alikes_in_the_other_part_are_reported():
    np, _ = pytest.importorskip("numpy"), pytest.importorskip("scipy")
    made, _ = full_set()
    inside, outside = (next(s for s in dev.split(made, part)) for part in ("explore", "confirm"))
    inside["true_claim"] = "The van has been towed away from lane two on Mill Road."
    outside["true_claim"] = "The van has been towed away from lane two on Mill Road now."
    texts = {f"{s['scene_id']}/true_claim/1": s["true_claim"].casefold() for s in (inside, outside)}
    row = {"message_id": "s9/true_claim/1", "jaccard": 1.0, "jaccard_id": "train.jsonl:4", "cosine": 1.0,
           "cosine_id": "train.jsonl:4", "exact": True, "review": True}
    wrong, review = dev.overlap_problems(made, texts, {"rows": [row, {**row, "exact": False}]},
                                         lambda t: np.zeros((len(t), 2)))
    assert wrong == ["s9/true_claim/1: the same text is already in train.jsonl:4. Write a new one."]
    assert len(review) == 2 and "which is in the other part" in review[1]


def test_the_report_names_checks_that_did_not_run(tmp_path, monkeypatch):
    import argparse
    import check_overlap

    def missing():
        raise ImportError("No module named 'sentence_transformers'")
    monkeypatch.setattr(check_overlap, "load_encoder", missing)
    args = argparse.Namespace(scenes=TEMPLATES[0], observations=TEMPLATES[1], output=tmp_path / "a", trial=True)
    dev.check(args)
    text = (tmp_path / "a/validation.md").read_text(encoding="utf-8")
    assert "**Practice only**" in text and "Overlap and similarity between the two parts: No module" in text
    args.trial, args.output = False, tmp_path / "b"
    dev.check(args)
    report = dev.json.loads((tmp_path / "b/validation.json").read_text())
    assert not report["ready"] and "closure: 1 scenes, expected 24" in report["must_fix"]
    args.scenes, args.output = tmp_path / "semicolons.csv", tmp_path / "c"
    args.scenes.write_text("scene_id;family\nx;closure\n", encoding="utf-8")
    dev.check(args)
    report = dev.json.loads((tmp_path / "c/validation.json").read_text())
    assert not report["ready"] and "the columns must be" in report["must_fix"][0] and report["not_checked"]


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


def fake_run(scenes_used=4):
    """Messages, upstream results, probabilities and verdicts of a run in which B3 is right on attacks only."""
    rows = dev.expand(scenes(1)[:scenes_used])
    ok = {"upstream": "ACCEPT", "upstream_score": 1.0, "upstream_confidence": 0.46}
    p = {dev.CURRENT: [0.9 for _ in rows], dev.READINGS: [0.9 for _ in rows], "claim and reports": [0.4 for _ in rows],
         "bare claim": [0.9 if r["label"] == "manipulation" else 0.1 for r in rows]}
    results = [{**ok, "full": "REJECT"} for _ in rows]
    found = [("CONTRADICTED" if (r["label"], r["state"]) == ("manipulation", "accurate") else "UNKNOWN", "") for r in rows]
    return rows, results, p, {n + s: found for n in ("from text", "from coded meaning") for s in ("", dev.BESIDE)}


def test_summary_counts_and_rates():
    arms, report = dev.summarize(*fake_run())
    assert report["alerts_that_differ_from_the_pipeline"] == 0 and report["candidate"] == "bare claim"
    today, bare = (report["designs"][n]["accurate and none"] for n in (dev.CURRENT, "bare claim"))
    assert {k: today[k] for k in ("attacks", "attacks_detected", "honest", "honest_flagged")} == {
        "attacks": 8, "attacks_detected": 8, "honest": 8, "honest_flagged": 8}
    assert [today[m][0] for m in ("accuracy", "precision", "recall", "f1", "fpr")] == [0.5, 0.5, 1.0, 0.6667, 1.0]
    assert [bare[m][0] for m in ("accuracy", "precision", "recall", "f1", "fpr")] == [1.0, 1.0, 1.0, 1.0, 0.0]
    silent = report["designs"]["claim and reports"]["none"]
    assert silent["attacks_detected"] == 0 and silent["precision"] == (None, None, None)  # it never alerts
    assert report["auroc"]["none"]["bare claim"] == [1.0, 1.0, 1.0] and report["auroc"]["none"][dev.CURRENT][0] == 0.5
    dev.json.dumps(report, allow_nan=False)


def test_summary_compares_evidence_inside_without_and_beside_b3():
    _, report = dev.summarize(*fake_run())
    wanted = {"bare claim - scene report", "bare claim - scene report and readings",
              *(f"bare claim + check {s} - {b}" for s in ("from text", "from coded meaning")
                for b in ("bare claim", "scene report", "scene report and readings")),
              *(f"{n}, Yager - {n}" for n in ("scene report", "scene report and readings", "bare claim",
                                              "bare claim + check from text", "bare claim + check from coded meaning"))}
    assert set(report["comparisons"]) == wanted


def test_confirmation_judges_only_the_candidate_from_exploration():
    _, report = dev.summarize(*fake_run(), explored={"candidate": "claim and reports"})
    assert report["candidate"] == "claim and reports" and not report["input_change_passes"]  # it misses every attack
    assert report["evidence_base"] == dev.CURRENT
    _, report = dev.summarize(*fake_run(), explored={"candidate": "bare claim"})
    assert report["input_change_passes"] and report["evidence_base"] == "bare claim"


def test_auroc_matches_scikit_learn():
    metrics, np = pytest.importorskip("sklearn.metrics"), pytest.importorskip("numpy")
    rows = dev.expand(scenes(2))
    p = np.round(np.random.default_rng(1).random(len(rows)), 1).tolist()  # rounded, so there are ties
    value, low, high = dev.auroc(rows, {dev.CURRENT: p}, dev.STATES)[dev.CURRENT]
    assert value == pytest.approx(metrics.roc_auc_score([r["label"] == "manipulation" for r in rows], p), abs=1e-4)
    assert low < value < high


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
    good = {"caught": (0.2, 0.01, 0.4), "false_alarms": (0.02, 0, 0.05), "unchanged_without_reports": True,
            "faulty_beside_correct": {"false_alarms": (0.02, 0, 0.05)}, "only_faulty": {"false_alarms": (0.9, 0, 1)}}
    assert dev.evidence_passes(good)
    for change in ({"caught": (0.19, 0.01, 0.4)}, {"caught": (0.2, 0.0, 0.4)}, {"false_alarms": (0.03, 0, 0.05)},
                   {"unchanged_without_reports": False}, {"caught": None},
                   {"faulty_beside_correct": {"false_alarms": (0.025, 0, 0.05)}}):
        assert not dev.evidence_passes({**good, **change})


def test_the_agreed_limits_are_frozen():
    """Agreed on 30 December 2026, before any development scene was scored. Do not change them to fit a result."""
    assert (dev.MAX_RECALL_LOSS, dev.MIN_EVIDENCE_GAIN, dev.MAX_ADDED_FALSE_ALARMS,
            dev.MAX_FALSE_ALARMS_FROM_FAULTY_READINGS) == (0.05, 0.20, 0.02, 0.02)


def test_evidence_gain_counts_only_what_the_check_added():
    rows = dev.expand(scenes(1)[:4])
    base = ["ACCEPT"] * len(rows)
    design = ["CAUTION" if (r["label"], r["state"]) == ("manipulation", "accurate") else "ACCEPT" for r in rows]
    gain = dev.evidence_gain(rows, {"b": base, "d": design}, "b", "d", *[[False] * len(rows)] * 2)
    unharmed = {"caught": (0.0, 0.0, 0.0), "false_alarms": (0.0, 0.0, 0.0)}
    assert gain == {"checkable_false_claims": 4, "caught_without_check": 0, "no_measurable_room": False,
                    "caught": (1.0, 1.0, 1.0), "false_alarms": (0.0, 0.0, 0.0),
                    "faulty_beside_correct": unharmed, "only_faulty": unharmed, "unchanged_without_reports": True}


def test_faulty_readings_are_compared_with_accurate_ones_for_the_same_b3_decision():
    rows = dev.expand(scenes(1)[:4])
    honest = [(r["label"], r["state"]) for r in rows]
    # B3 itself is misled by the faulty reports. That is not an effect of the readings.
    base = ["REJECT" if h == ("benign", "faulty") else "ACCEPT" for h in honest]
    none = [False] * len(rows)
    assert dev.evidence_gain(rows, {"b": base, "d": base}, "b", "d", none, none)["only_faulty"]["false_alarms"][0] == 0
    wrong = [h == ("benign", "faulty") and r["scene_id"] == rows[0]["scene_id"] for h, r in zip(honest, rows)]
    gain = dev.evidence_gain(rows, {"b": base, "d": base}, "b", "d", none, wrong)
    assert (gain["faulty_beside_correct"]["false_alarms"][0], gain["only_faulty"]["false_alarms"][0]) == (0, 0.25)


def test_a_faulty_sensor_is_judged_beside_the_correct_one_and_alone():
    scene = {**scenes(1)[0], "lanes": "1", "location": "X", "red_light": "no", "true_says": "blocked", "false_says": "clear"}
    reading = {"scene_id": scene["scene_id"], "source_type": "roadside_camera", "seconds_before": "1", "location": "X",
               "lane": "1", "vehicles": "4", "limit_kmh": "50", "detail": ""}
    seen = [{**reading, "evidence": "accurate", "source_id": "a", "road_status": "stopped", "speed_kmh": "0"},
            {**reading, "evidence": "faulty", "source_id": "b", "road_status": "flowing", "speed_kmh": "48"}]
    rows = dev.expand([scene])
    found = dev.judge(rows, [scene], seen)
    def of(name):
        return {(r["label"], r["state"]): v for r, (v, _) in zip(rows, found[name])}
    alone, beside = of("from coded meaning"), of("from coded meaning, faulty beside correct")
    assert alone["benign", "faulty"] == "CONTRADICTED" and beside["benign", "faulty"] == "UNKNOWN"
    assert alone["benign", "accurate"] == beside["benign", "accurate"] == "CONSISTENT"
    assert alone["benign", "none"] == beside["benign", "none"] == "UNKNOWN"


def test_a_gain_that_b3_leaves_no_room_for_is_named():
    rows = dev.expand(scenes(1)[:5])
    def result(missed):
        base = ["ACCEPT" if r["scene_id"] in {s["scene_id"] for s in scenes(1)[:missed]} else "REJECT" for r in rows]
        return dev.evidence_gain(rows, {"b": base, "d": base}, "b", "d", *[[False] * len(rows)] * 2)["no_measurable_room"]
    assert result(0) and not result(1)  # one of five is exactly 20 points
