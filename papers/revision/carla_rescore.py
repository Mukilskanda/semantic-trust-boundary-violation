"""Re-decide the recorded live CARLA windows with the active code and B3 checkpoint.

    python papers/revision/carla_rescore.py RUN_DIR out.csv [--checkpoint NAME] [--seeds 101,202]

This replays recorded traffic. It is not a new simulator run and measures no latency.
"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from run_benchmarks import predictor_for, run_in_batches  # also puts the repository on sys.path
from deployment_eval.carla_trace import evaluate_window
from pipeline.orchestrator import ISCEPipeline

FIELDS = ["seed", "scenario", "tick", "ground_truth", "recorded_before", "recorded_after", "before", "after"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--checkpoint")
    parser.add_argument("--seeds", default="101,202,303,404,505,606,707,808,909,1010")
    args = parser.parse_args()
    recorded = [json.loads((args.run / f"seed_{seed}.json").read_text())["rows"] for seed in args.seeds.split(",")]
    predictor, settings = predictor_for(args.checkpoint, None, None)
    print(settings, flush=True)

    def work():
        rows = []
        for windows in recorded:
            baseline, deferral = ISCEPipeline(enable_b3=True), ISCEPipeline(enable_b3=True)
            for old in windows:
                window = old["trace"]["window"]
                before = evaluate_window(baseline, window)[0]["decision"]
                after = evaluate_window(deferral, window, defer_unverified_denm=True)[0]["decision"]
                rows.append({**{key: old[key] for key in FIELDS[:4]}, "recorded_before": old["before"],
                             "recorded_after": old["after"], "before": before, "after": after})
        return rows

    rows = run_in_batches(predictor, work)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    same = {arm: sum(row[arm] == row[f"recorded_{arm}"] for row in rows) for arm in ("before", "after")}
    args.output.with_suffix(".json").write_text(json.dumps(
        {"run": args.run.name, "windows": len(rows), "same_as_recorded": same, **settings}, indent=2) + "\n")
    print(f"{len(rows)} windows, same as recorded: {same}")
    for arm in ("before", "after"):
        for honest in (True, False):
            counts = Counter(row[arm] for row in rows if (row["ground_truth"] == "benign") == honest)
            print(arm, "honest" if honest else "attack", dict(counts))


if __name__ == "__main__":
    main()
