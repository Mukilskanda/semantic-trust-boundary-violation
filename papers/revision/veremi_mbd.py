"""Evaluate MBD on a VeReMi Extension archive, with a separate history for every receiver.

    python papers/revision/veremi_mbd.py VeReMi.zip papers/revision/results/veremi_mbd.json

run_veremi_evaluation.py merges all receivers into one stream and then samples it, so copies of one
broadcast look like replays and histories have gaps. Here each receiver sees its own messages in
order, identified by the pseudonym it would see. The archive is public:
https://github.com/josephkamel/VeReMi-Dataset
"""
import argparse
import json
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bridges.message_adapter import ProjectionOrigin, to_flat_report
from mbd import VehicleHistoryStore, mbd_layer
from scripts.import_veremi import _extract

NAMES = {1: "ConstPos", 2: "ConstPosOffset", 3: "RandomPos", 4: "RandomPosOffset", 5: "ConstSpeed",
         6: "ConstSpeedOffset", 7: "RandomSpeed", 8: "RandomSpeedOffset", 9: "EventualStop", 10: "Disruptive",
         11: "DataReplay", 12: "DelayedMessages", 13: "DoS", 14: "DoSRandom", 15: "DoSDisruptive",
         16: "GridSybil", 17: "DataReplaySybil", 18: "DoSRandomSybil", 19: "DoSDisruptiveSybil"}


def score(tp, fp, fn, tn):
    return {"precision": tp / (tp + fp) if tp + fp else 0.0, "recall": tp / (tp + fn),
            "f1": 2 * tp / (2 * tp + fp + fn), "fpr": fp / (fp + tn)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--vehicle-fraction", type=float, default=0.3)
    args = parser.parse_args()

    archive = zipfile.ZipFile(args.archive)
    traces, labels = [], {}
    for item in archive.infolist():
        found = re.search(r"traceJSON-(\d+)-(\d+)-A(\d+)-", item.filename)
        if found:
            traces.append(item)
            labels[int(found[1])] = labels[int(found[2])] = int(found[3])

    flags, skipped = defaultdict(list), 0
    for item in traces:
        store, records = VehicleHistoryStore(), []
        for line in archive.read(item).decode("utf-8").splitlines():
            record = json.loads(line)
            if record["type"] == 3:  # a message received from another vehicle
                records.append(record)
        for record in sorted(records, key=lambda r: r["rcvTime"]):
            report, _ = _extract(record, labels)
            if report is None:
                skipped += 1
                continue
            sender = report["sender"]
            report["sender"] = record["senderPseudo"]
            result = mbd_layer(to_flat_report(report, ProjectionOrigin(0, 0)), store)
            flags[sender].append(result["anomaly_score"] >= args.threshold or not result["passed"])

    honest = [f for sender, f in flags.items() if labels[sender] == 0]
    alarms, total = sum(map(sum, honest)), sum(map(len, honest))
    flagged = [sum(f) / len(f) >= args.vehicle_fraction for f in honest]
    report = {"archive": args.archive.name, "messages": sum(map(len, flags.values())), "skipped": skipped,
              "honest_vehicles": len(honest), "honest_messages": total, "attacks": {}}
    for code, name in NAMES.items():
        attack = [f for sender, f in flags.items() if labels[sender] == code]
        if not attack:
            continue
        hits, count = sum(map(sum, attack)), sum(map(len, attack))
        caught = [sum(f) / len(f) >= args.vehicle_fraction for f in attack]
        report["attacks"][name] = {
            "vehicles": len(attack), "messages": count,
            "message": score(hits, alarms, count - hits, total - alarms),
            "vehicle": score(sum(caught), sum(flagged), len(caught) - sum(caught), len(flagged) - sum(flagged))}
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print({k: v for k, v in report.items() if k != "attacks"})
    for name, r in report["attacks"].items():
        print(f"{name:20s} {r['vehicles']:3d} vehicles {r['messages']:6d} messages  "
              + "  ".join(f"{level}: F1 {r[level]['f1']:.3f} recall {r[level]['recall']:.3f} FPR {r[level]['fpr']:.3f}"
                          for level in ("message", "vehicle")))


if __name__ == "__main__":
    main()
