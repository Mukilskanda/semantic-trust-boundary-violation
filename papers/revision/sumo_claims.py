"""Rerun the SUMO receiver or road-status claim study with a named B3 checkpoint.

    python papers/revision/sumo_claims.py receiver papers/revision/results/sumo_receiver.json
    python papers/revision/sumo_claims.py claims papers/revision/results/sumo_claims.json

Needs sumo and netconvert on PATH. The seeds and scenarios are those of the archived studies, so this
repeats inspected cases and is not a new frozen test. The archived files are only read. Rows go next to
the JSON summary as .jsonl.
"""
import argparse
import json
import tempfile
from collections import Counter
from pathlib import Path

from run_benchmarks import predictor_for  # also puts the repository on sys.path

import traci
from deployment_eval import validate_claim_sumo as claims
from deployment_eval import validate_receiver as receiver
from deployment_eval.summarize_claim_sumo import summarize as summarize_claims
from pipeline.orchestrator import ISCEPipeline

# archived rows, first seed, fields compared with the archive
STUDIES = {"receiver": [("receiver_survey.jsonl", 5001, ("trust", "outcome"))],
           "claims": [("roadside_rows.jsonl", 1001, ("verdict", "before", "after")),
                      ("roadside_test.jsonl", 2001, ("verdict", "before", "after"))]}


def run_seed(study, net, seed):
    if study == "receiver":
        for profile in sorted({case[0] for case in claims.SCENARIOS.values()}):
            yield from receiver.run_profile(net, seed, profile)
        return
    traffic = {profile: claims.simulate(net, seed, profile)
               for profile in sorted({case[0] for case in claims.SCENARIOS.values()})}
    for name, (profile, _, _, delay) in claims.SCENARIOS.items():
        yield claims.run_case(seed, name, traffic[profile][delay], ISCEPipeline(), delay, independent=True)


def compare(rows, archived, fields):
    """Count rows whose compared fields all equal the archived row, and list what changed."""
    old = {(row["seed"], row["scenario"]): row for row in archived}
    changed = Counter()
    for row in rows:
        before = old[row["seed"], row["scenario"]]
        for field in fields:
            if row[field] != before[field]:
                changed[f"{row['scenario']} {field}: {before[field]} -> {row[field]}"] += 1
    same = sum(all(row[f] == old[row["seed"], row["scenario"]][f] for f in fields) for row in rows)
    return {"rows": len(rows), "same_as_archived": same, "changed": dict(changed)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("study", choices=STUDIES)
    parser.add_argument("output", type=Path)
    parser.add_argument("--checkpoint")
    parser.add_argument("--seeds", type=int, default=30, help="fewer than 30 is a quick check without a summary")
    args = parser.parse_args()

    _, settings = predictor_for(args.checkpoint, None, None)
    report = {"study": args.study, **settings}
    with tempfile.TemporaryDirectory() as folder, \
            args.output.with_suffix(".jsonl").open("w", encoding="utf-8") as stream:
        net = claims.network(Path(folder))
        traci.start(["sumo", "-n", net, "--no-step-log"])
        try:
            for archive, start, fields in STUDIES[args.study]:
                rows = []
                for seed in range(start, start + args.seeds):
                    for row in run_seed(args.study, net, seed):
                        rows.append(row)
                        stream.write(json.dumps(row) + "\n")
                    print("Completed", seed, flush=True)
                archived = [json.loads(line) for line in (claims.OUTPUT / archive).open(encoding="utf-8")]
                part = {"comparison": compare(rows, archived, fields)}
                if args.seeds == 30:
                    part["summary"] = (receiver.summarize(rows) if args.study == "receiver"
                                       else summarize_claims(rows, start))
                report[archive.removesuffix(".jsonl")] = part
        finally:
            traci.close()
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v["comparison"] if isinstance(v, dict) else v for k, v in report.items()}, indent=1))


if __name__ == "__main__":
    main()
