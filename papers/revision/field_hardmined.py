"""The 511NY and V2X-Seq field studies with the active checkpoint. The mixed-model results are not changed.

    python papers/revision/field_hardmined.py papers/revision/results/field_hardmined.json

Needs STBV_Research_Assets. These inputs were inspected before, so this is a regression and not a new test. Labels
and the vehicle-side reference are joined to the outcomes only after every decision.
"""
import json
import sys
from collections import Counter

from run_benchmarks import predictor_for  # also puts the repository on sys.path

import numpy as np
from b3_format import score
from check_overlap import ROOT
from cluster_ci import intervals
from deployment_eval import replay_motion_history as replay
from deployment_eval.validate_motion import dispatch
from sklearn.metrics import roc_auc_score

ASSETS = ROOT / "STBV_Research_Assets"
FIELD = ASSETS / "b3_eval/v25_finetune/data/field"


def scoring(predictor):
    rows = [json.loads(line) for line in (FIELD / "test.jsonl").open(encoding="utf-8")]
    old = json.loads((FIELD / "test_results.json").read_text(encoding="utf-8"))["predictions"]
    assert [(r["pair"], r["label"]) for r in rows] == [(o["pair"], o["label"]) for o in old]
    new, _ = score(predictor, [r["text"] for r in rows])
    claim, _ = score(predictor, [r["claim"] for r in rows])
    report = {}
    for source in ("511NY", "V2X-Seq"):
        keep = [i for i, r in enumerate(rows) if r["source"] == source]
        truth = np.array([rows[i]["label"] for i in keep]) == 1
        methods = {"hard-mined, claim and evidence": new, "mixed, claim and evidence": [o["scores"]["current"] for o in old],
                   "hard-mined, claim only": claim, "direct rule": [o["scores"]["evidence_rule"] for o in old]}
        values = {name: np.array(p)[keep] for name, p in methods.items()}
        flags = {name: p >= 0.5 for name, p in values.items()}
        report[source] = {name: {"modified_claims": int(truth.sum()), "flagged_modified": int(f[truth].sum()),
                                 "accurate_claims": int((~truth).sum()), "flagged_accurate": int(f[~truth].sum()),
                                 "auroc": float(roc_auc_score(truth, values[name]))} for name, f in flags.items()}
        with np.errstate(invalid="ignore"):
            report[source]["hard-mined minus mixed"] = intervals(
                [rows[i]["group"] for i in keep], truth, dict(list(flags.items())[:2]))[
                "hard-mined, claim and evidence - mixed, claim and evidence"]
    return report


def why(claim, outcome, truth_moving, observation):
    """The reason for a timeout. The vehicle-side reference is used here, after the decision."""
    if outcome == "FORWARD_TO_LLM":
        return "released"
    seen = np.hypot(observation.end[0] - observation.start[0], observation.end[1] - observation.start[1])
    if claim.endswith("stationary."):
        return "stationary claim, one track cannot confirm it" if not truth_moving else "false stationary claim"
    if not truth_moving:
        return "false moving claim"
    return "roadside track contradicts the movement" if seen < 0.3 else "ambiguous track"


def motion():
    replay.DATA, replay.ROOT = FIELD, ASSETS
    rows, report = replay.records("test"), {}
    tracks = replay.observations(rows)
    for name, allow in (("two sources (default)", False), ("trajectory check (optional)", True)):
        outcomes, reasons = Counter(), Counter()
        for row in rows:
            first, history = tracks[row["pair"]]
            outcome = dispatch(row["claim"], first, history if allow else None, allow_positive_motion=allow)
            moving = row["claim"].endswith("moving.") != bool(row["label"])
            outcomes["false" if row["label"] else "honest", outcome] += 1
            if allow and not row["label"]:
                reasons[why(row["claim"], outcome, moving, first.observation)] += 1
        report[name] = {"outcomes": {" ".join(k): n for k, n in sorted(outcomes.items())},
                        **({"honest_reasons": dict(reasons)} if allow else {})}
    saved = json.loads((ROOT / "deployment_eval/results/motion_policy/history_test_units.json").read_text())["totals"]
    return {**report, "mixed_model_trajectory_check": saved}


def main(output):
    predictor, settings = predictor_for(None, None, None)
    report = {**settings, "scoring": scoring(predictor), "motion": motion()}
    with open(output, "x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
