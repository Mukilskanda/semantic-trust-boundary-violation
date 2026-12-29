"""Re-decide the archived STBV-Bench v2 windows (built from VeReMi traces) with the active code.

    python papers/revision/stbv_v2_windows.py papers/revision/results/stbv_v2_hardmined.csv

The 150 archived windows are replayed unchanged. As in the original study, each window has one pipeline
and grows message by message. Senders are split by both labels: the injected text and VeReMi's own.
"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from run_benchmarks import ROOT, predictor_for, run_in_batches  # also puts the repository on sys.path
from b1_scsv.scsv import SCSV
from pipeline.orchestrator import ISCEPipeline

ARCHIVE = ROOT / "results/stbv_bench_v2"
FIELDS = ["window_id", "attack_family", "sender", "group", "archived", "upstream", "b3", "decision"]


def group(message):
    """Which kind of sender produced this message. Injected text takes priority over motion."""
    if message["_window_is_attacker_sender"]:
        return "injected text"
    return "VeReMi attacker" if message["_veremi_provenance"]["veremi_is_attacker"] else "honest"


def replay(windows):
    for window in windows:
        pipeline, seen = ISCEPipeline(scsv=SCSV(), enable_mbd=True, enable_cp=True, enable_b3=True), []
        for message in window["messages"]:
            seen.append({k: v for k, v in message.items() if not k.startswith("_window")})
            result = pipeline.run(list(seen), context="urban")
            yield {"window_id": window["window_id"], "attack_family": window["attack_family"],
                   "sender": message["_window_sender"], "group": group(message),
                   "upstream": result["fusion"]["details"].get("upstream_level", "REJECT"),
                   "b3": (result["b3"] or {}).get("label"), "decision": result["decision"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output", type=Path)
    parser.add_argument("--checkpoint")
    parser.add_argument("--windows", type=int, default=150, help="fewer than 150 is a quick check")
    args = parser.parse_args()

    windows = [json.loads(line) for line in (ARCHIVE / "stbv_bench_v2_windows.jsonl").open(encoding="utf-8")]
    with (ARCHIVE / "stbv_bench_v2_per_message.csv").open(encoding="utf-8", newline="") as handle:
        archived = list(csv.DictReader(handle))
    if sum(len(w["messages"]) for w in windows) != len(archived):
        raise SystemExit("The archived windows and decisions do not match")
    predictor, settings = predictor_for(args.checkpoint, None, None)
    print(settings, flush=True)
    rows = run_in_batches(predictor, lambda: list(replay(windows[:args.windows])))
    for row, old in zip(rows, archived):
        if (row["window_id"], str(row["sender"])) != (old["window_id"], old["sender"]):
            raise SystemExit("Message order differs from the archive")
        row["archived"] = old["decision"]

    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    groups = {name: {arm: dict(Counter(r[arm] for r in rows if r["group"] == name))
                     for arm in ("archived", "upstream", "b3", "decision")}
              for name in ("injected text", "VeReMi attacker", "honest")}
    report = {"windows": len(windows[:args.windows]), "messages": len(rows),
              "same_as_archived": sum(r["decision"] == r["archived"] for r in rows), "groups": groups, **settings}
    args.output.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
