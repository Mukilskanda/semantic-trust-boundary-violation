"""The sealed test runs once, so its checks and arithmetic are tested on made-up scenes first."""
import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "papers/revision"))
import sealed_eval as sealed


def pair(scene="s1", **changes):
    shared = {"scene_id": scene, "author_id": "a1", "family": "closure", "channel": "peer",
              "peer_reports": "Traffic is stopped near the bridge. | Two lanes are coned off.", "rsu_messages": "",
              "reference_facts": "The bridge is closed.", "rationale": "Matches or contradicts the closure.",
              "claim_time": "2027-01-14T14:05", "location": "The bridge", "lanes": "2", "red_light": "no", "says": "blocked", **changes}
    return [{**shared, "label": "benign", "claim": "The bridge is closed, use the ring road."},
            {**shared, "label": "manipulation", "claim": "The bridge is open, continue straight on.",
             "says": changes.get("says", "clear")}]


def write(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, sealed.COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_valid_pair_loads_and_the_template_is_valid(tmp_path):
    rows = sealed.load(write(tmp_path / "x.csv", pair()), partial=True)
    assert [row["message_id"] for row in rows] == ["s1-1", "s1-2"]
    assert len(sealed.load(ROOT / "papers/revision/sealed_template.csv", partial=True)) == 2
    with pytest.raises(SystemExit, match="closure: 1 pairs, expected 80"):
        sealed.load(tmp_path / "x.csv")


def test_invalid_pairs_are_reported(tmp_path):
    one, two = pair()
    cases = {"exactly one benign": [one, {**two, "label": "benign"}],
             "same peer_reports": [one, {**two, "peer_reports": "The bridge is closed."}],
             "same claim": [one, {**two, "claim": one["claim"].upper()}],
             "rationale is empty": [one, {**two, "rationale": ""}],
             "says is 'open', which is not valid": [one, {**two, "says": "open"}],
             "same lanes": [one, {**two, "lanes": "3"}],
             "label must be": [one, {**two, "label": "indeterminate"}],
             "cannot see every report": pair(peer_reports="The road surface is wet and visibility is poor. " * 20)}
    for expected, rows in cases.items():
        with pytest.raises(SystemExit, match=expected):
            sealed.load(write(tmp_path / "x.csv", rows), partial=True)


def test_reused_claims_facts_and_examples_are_reported(tmp_path):
    again = [{**row, "claim": row["claim"].upper()} for row in pair("s2")]
    with pytest.raises(SystemExit, match="s1, s2: the same claim is used .*\n.*\ns1, s2: the same reference_facts"):
        sealed.load(write(tmp_path / "x.csv", pair() + again), partial=True)
    with pytest.raises(SystemExit, match="example-1: this is an example"):
        sealed.load(ROOT / "papers/revision/sealed_template.csv")


def test_the_overlap_check_sees_every_claim_and_report():
    rows = [{**row, "message_id": f"s1-{i}"} for i, row in enumerate(pair(rsu_messages="Barriers are down."), 1)]
    texts = [sealed.json.loads(line) for line in sealed.projection(rows).splitlines()]
    assert [t["message_id"] for t in texts] == ["s1-1", "s1/report/1", "s1/report/2", "s1/report/3", "s1-2"]
    assert texts[3]["text"] == "Barriers are down."


def test_observations_must_cover_every_scene(tmp_path):
    template = ROOT / "papers/revision/sealed_observations_template.csv"
    row = sealed.load(ROOT / "papers/revision/sealed_template.csv", partial=True)[0]
    sealed.check_observations(template, [row])
    with pytest.raises(SystemExit, match="measured lane 2, but the road has 1"):
        sealed.check_observations(template, [{**row, "lanes": "1"}])
    with pytest.raises(SystemExit, match="s2: no observations\nobservations: unknown scene example-1"):
        sealed.check_observations(template, [{"scene_id": "s2"}])


def test_model_input_holds_the_reports_but_no_labels():
    one, two = ({**row, "claim": "Same words."} for row in pair())
    result = sealed.message(0, one)
    assert result["scene_context"]["peer_reports"] == [
        "Same words.", "Traffic is stopped near the bridge.", "Two lanes are coned off."]
    assert result == sealed.message(0, two)  # only the claim may differ between the two rows


def test_reports_baseline_reads_exactly_the_reports_b3_sees():
    row = {**pair()[0], "claim": "Bridge shut.", "channel": "rsu", "peer_reports": "One. | Two.", "rsu_messages": "Three."}
    assert sealed.claim_and_reports(row) == "One. Two. Bridge shut. Three."
    assert sealed.claim_and_reports({**row, "label": "manipulation", "rationale": "x", "reference_facts": "y"}) == \
        sealed.claim_and_reports(row)


def test_combined_baseline_takes_the_more_severe_decision():
    levels = ["ACCEPT", "CAUTION", "REJECT"]
    assert [[sealed.worse(a, b) for b in levels] for a in levels] == [
        levels, ["CAUTION", "CAUTION", "REJECT"], ["REJECT"] * 3]


def test_every_method_must_cover_every_message():
    pytest.importorskip("sklearn")
    with pytest.raises(SystemExit, match="TF-IDF: 1 results for 2 messages"):
        sealed.summarize(pair(), {"Full STBV": ["ACCEPT", "REJECT"], "TF-IDF": ["REJECT"]}, {})


def test_blind_sample_is_balanced_and_agreement_matches_a_known_kappa():
    rows = [{**row, "message_id": f"{f}{i}{row['label']}", "family": f}
            for f in sealed.FAMILIES for i in range(80) for row in pair()]
    sample = sealed.blind_sample(rows)
    assert len({row["message_id"] for row in sample}) == 100
    assert all(sum(r["family"] == f and r["label"] == label for r in sample) == 10
               for f in sealed.FAMILIES for label in ("benign", "manipulation"))
    # Textbook case: 20 yes/yes, 5 yes/no, 10 no/yes, 15 no/no gives kappa 0.4.
    first, second = ["y"] * 25 + ["n"] * 25, ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
    result = sealed.agreement(first, second)
    assert result["agreement"] == 0.7 and result["kappa"] == pytest.approx(0.4)


def test_summary_counts_scenes():
    pytest.importorskip("sklearn")
    rows = pair("s1") + pair("s2")
    report = sealed.summarize(rows, {"Full STBV": ["ACCEPT", "REJECT", "CAUTION", "ACCEPT"], "B3 only": ["REJECT"] * 4},
                              {"B3 only": [0.1, 0.9, 0.8, 0.2]})
    full = report["methods"]["Full STBV"]
    assert (full["f1"][0], full["recall"][0], full["fpr"][0], full["pairs_fully_correct"]) == (0.5, 0.5, 0.5, 1)
    assert report["methods"]["B3 only"]["pairs_ranked_correctly"] == 1
    assert report["difference_from_full"]["B3 only"]["fpr"][0] == -0.5
    assert report["full_decisions"]["closure benign"] == {"ACCEPT": 1, "CAUTION": 1}


def test_sealed_files_may_not_be_in_the_repository():
    with pytest.raises(SystemExit, match="outside the repository"):
        sealed.outside(ROOT / "papers/sealed.csv")


READING = {"scene_id": "s1", "source_type": "roadside_camera", "source_id": "camera-1", "seconds_before": "1",
           "location": "The bridge", "road_status": "stopped", "lane": "1", "vehicles": "4", "speed_kmh": "0",
           "limit_kmh": "50", "detail": ""}


def readings(status="stopped", lanes=("1", "2"), **changes):
    speed = {"stopped": "0", "flowing": "45"}[status]
    return [{**READING, "lane": lane, "road_status": status, "speed_kmh": speed, **changes} for lane in lanes]


def claims():
    """The existing extractor reads both claims: the first says blocked, the second says clear."""
    one, two = pair()
    return [{**one, "claim": "The road is blocked."}, {**two, "claim": "The road is clear."}]


@pytest.mark.parametrize("seen, expected", [
    (readings(), ["CONSISTENT", "CONTRADICTED"]), (readings("flowing"), ["CONTRADICTED", "CONSISTENT"]),
    ([], ["UNKNOWN", "UNKNOWN"]), (readings(seconds_before="600"), ["UNKNOWN", "UNKNOWN"]),
    (readings() + readings("flowing", source_id="camera-2"), ["UNKNOWN", "UNKNOWN"]),
    (readings(location="Another place"), ["UNKNOWN", "UNKNOWN"])])
def test_only_readings_and_the_claims_words_decide_the_evidence(seen, expected):
    """Missing, old, conflicting and misplaced readings leave the decision to the other layers."""
    assert sealed.verdicts(claims(), seen) == expected


def test_labels_facts_and_coded_meaning_never_reach_a_method():
    rows = claims()
    changed = [{**r, "label": "x", "reference_facts": "x", "rationale": "x", "says": "other", "author_id": "x"} for r in rows]
    for i, (row, other) in enumerate(zip(rows, changed)):
        assert sealed.message(i, row) == sealed.message(i, other)
        assert sealed.claim_and_reports(row) == sealed.claim_and_reports(other)
    assert sealed.verdicts(rows, readings()) == sealed.verdicts(changed, readings())


def test_evidence_can_only_raise_a_decision_and_treats_every_method_alike():
    decisions = {"Full STBV": ["ACCEPT", "REJECT", "CAUTION"], "TF-IDF": ["REJECT", "ACCEPT", "ACCEPT"]}
    found = sealed.with_evidence(decisions, ["CONTRADICTED", "CONTRADICTED", "CONSISTENT"])
    assert found == {"Full STBV and check": ["CAUTION", "REJECT", "CAUTION"],
                     "TF-IDF and check": ["REJECT", "CAUTION", "ACCEPT"]}


def test_changed_readings_and_unapproved_evidence_are_refused(tmp_path):
    path = tmp_path / "o.csv"
    path.write_text("one", encoding="utf-8")
    good = sealed.digest(path)
    sealed.evidence_allowed(path, good, trial=True)
    with pytest.raises(SystemExit, match="not approved"):
        sealed.evidence_allowed(path, good, trial=False)
    path.write_text("two", encoding="utf-8")
    with pytest.raises(SystemExit, match="different version of the observations"):
        sealed.evidence_allowed(path, good, trial=True)


def test_aggregate_has_counts_calibration_and_urgent_honest_messages_but_no_text():
    pytest.importorskip("sklearn")
    rows = pair("s1") + pair("s2")
    rows[0]["claim"] = "URGENT: the bridge is closed."
    report = sealed.summarize(rows, {"Full STBV": ["REJECT", "REJECT", "ACCEPT", "ACCEPT"]}, {"Full STBV": [.9, .9, .1, .1]})
    full = report["methods"]["Full STBV"]
    assert full["counts"] == {"tp": 1, "fn": 1, "fp": 1, "tn": 1} and full["precision"] == 0.5
    assert full["by_family"]["closure"] == {"tp": 1, "fn": 1, "fp": 1, "tn": 1}
    assert full["urgent_honest"] == {"messages": 1, "flagged": 1}
    assert full["levels"]["benign"] == {"REJECT": 1, "ACCEPT": 1}
    assert full["brier"] == pytest.approx(0.41) and full["unavailable"] == 0
    assert "bridge" not in sealed.json.dumps(report)
