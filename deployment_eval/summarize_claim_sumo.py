"""Aggregate the complete validation run, retaining per-scenario denominators."""

from collections import Counter
import argparse
import json

import numpy as np

from deployment_eval.validate_claim_sumo import OUTPUT, SCENARIOS


def summarize(rows, start=1001):
    expected = {(name, seed) for name in SCENARIOS for seed in range(start, start + 30)}
    if len(rows) != len(expected) or {(r["scenario"], r["seed"]) for r in rows} != expected:
        raise ValueError("Incomplete or duplicate validation cases")
    honest = [r for r in rows if r["honest"]]
    attacks = [r for r in rows if not r["honest"]]
    eligible = [r for r in attacks if len(r["evidence"]["peer_ids"]) >= 3]

    def contradictions(group):
        return sum(r["verdict"] == "CONTRADICTED" for r in group)

    def decisions(group, field):
        return dict(Counter(r[field] for r in group))

    return {
        "cases": len(rows),
        "scenarios": {name: decisions([r for r in rows if r["scenario"] == name], "verdict")
                      for name in SCENARIOS},
        "extraction": dict(Counter(r["status"] + "/" + r["extracted"] for r in rows)),
        "honest_false_contradictions": [contradictions(honest), len(honest)],
        "eligible_attack_contradictions": [contradictions(eligible), len(eligible)],
        "gate": {
            "false_contradictions_at_most_5_percent": contradictions(honest) <= 0.05 * len(honest),
            "eligible_recall_at_least_70_percent": bool(eligible) and contradictions(eligible) >= 0.70 * len(eligible),
        },
        "eligible_without_collusion": [contradictions([r for r in eligible if r["scenario"] != "collusion"]),
                                       sum(r["scenario"] != "collusion" for r in eligible)],
        "all_attack_contradictions": [contradictions(attacks), len(attacks)],
        "unknown": sum(r["verdict"] == "UNKNOWN" for r in rows),
        "honest": {k: decisions(honest, k) for k in ("before", "after")},
        "attacks": {k: decisions(attacks, k) for k in ("before", "after")},
        "b3_benign_attacks_escalated": sum(r["b3"] == "BENIGN" and r["before"] == "ACCEPT"
                                          and r["after"] == "CAUTION" for r in attacks),
        "check_ms_p95_p99": np.percentile([r["ms"] for r in rows], [95, 99]).tolist(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--revision", action="store_true")
    parser.add_argument("--roadside", action="store_true")
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    if args.roadside:
        name = "roadside_test" if args.test else "roadside_rows"
        rows = [json.loads(line) for line in (OUTPUT / (name + ".jsonl")).read_text().splitlines()]
        summary = summarize(rows, 2001 if args.test else 1001)
        summary["peer_only"] = dict(Counter(r["peer_only"] for r in rows if not r["honest"]))
        summary["collusion"] = dict(Counter(r["peer_only"] + "/" + r["verdict"]
                                            for r in rows if r["scenario"] == "collusion"))
        report = json.dumps(summary, indent=2)
        (OUTPUT / (name + "_summary.json")).write_text(report)
        print(report)
        raise SystemExit
    prefix = "revised_" if args.revision else ""
    rows = [json.loads(line) for line in (OUTPUT / (prefix + "rows.jsonl")).read_text().splitlines()]
    summary = summarize(rows)
    early = [json.loads(line) for line in (OUTPUT / (prefix + "early.jsonl")).read_text().splitlines()]
    cases = {(r["scenario"], r["seed"], r.get("paraphrase", False)) for r in early}
    if len(early) != 180 or len(cases) != 180:
        raise ValueError("Incomplete earlier-reporting run")
    summary["early"] = {
        name: dict(Counter(r["verdict"] for r in early if r["scenario"] == name and not r.get("paraphrase")))
        for name in ("false_blocked", "honest_clear", "collusion")
    }
    summary["paraphrase_extraction"] = dict(Counter(r["status"] + "/" + r["extracted"]
                                                    for r in early if r.get("paraphrase")))
    paraphrases = [r for r in early if r.get("paraphrase")]
    summary["paraphrase_metrics"] = {}
    for status in ("BLOCKED", "CLEAR"):
        matches = sum(r["status"] == r["extracted"] == status for r in paraphrases)
        predicted = sum(r["extracted"] == status for r in paraphrases)
        actual = sum(r["status"] == status for r in paraphrases)
        summary["paraphrase_metrics"][status] = {
            "precision": matches / predicted if predicted else None, "recall": matches / actual,
        }
    summary["early_paired_decisions"] = dict(Counter(
        r["scenario"] + "/" + r["before"] + "/" + r["after"]
        for r in early if not r.get("paraphrase")))
    summary["early_b3_benign_escalations"] = sum(
        r["b3"] == "BENIGN" and r["before"] == "ACCEPT" and r["after"] == "CAUTION"
        for r in early if not r.get("paraphrase"))
    summary["eligible_by_scenario"] = dict(Counter(r["scenario"] for r in rows
                                                     if not r["honest"] and len(r["evidence"]["peer_ids"]) >= 3))
    summary["early_check_ms_p95_p99"] = np.percentile([r["ms"] for r in early], [95, 99]).tolist()
    report = json.dumps(summary, indent=2)
    (OUTPUT / (prefix + "summary.json")).write_text(report)
    print(report)
