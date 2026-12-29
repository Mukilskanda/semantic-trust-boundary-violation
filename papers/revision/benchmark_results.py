"""Print LaTeX rows for the ITE-Bench and v2.5b tables from run_benchmarks.py output.

    python papers/revision/benchmark_results.py ite ite.csv
"""
import csv
import sys
from collections import Counter
from pathlib import Path

ROWS = {"ite": [("B1+B2", "upstream"), ("B3 only", "b3_only"), ("Full STBV", "full")],
        "v25b": [("B3 only", "b3_only"), ("Full STBV", "full")]}


def metrics(rows, column):
    """Caution and Reject both count as alerts."""
    counts = Counter((row["is_attacker"] == "True", row[column] != "ACCEPT") for row in rows)
    tp, fn, fp, tn = counts[True, True], counts[True, False], counts[False, True], counts[False, False]
    return {"accuracy": (tp + tn) / len(rows), "precision": tp / (tp + fp) if tp + fp else 0.0,
            "recall": tp / (tp + fn), "f1": 2 * tp / (2 * tp + fp + fn), "fpr": fp / (fp + tn)}


def latex(benchmark, rows):
    return [f"{label} & " + " & ".join(f"{value:.3f}" for value in metrics(rows, column).values()) + r" \\"
            for label, column in ROWS[benchmark]]


if __name__ == "__main__":
    name, path = sys.argv[1], Path(sys.argv[2])
    with path.open(encoding="utf-8", newline="") as handle:
        data = list(csv.DictReader(handle))
    print("% " + path.with_suffix(".json").read_text(encoding="utf-8").replace("\n", " "))
    print("\n".join(latex(name, data)))
    for truth in ("False", "True"):
        split = Counter(row["full"] for row in data if row["is_attacker"] == truth)
        print(f"% {'attack' if truth == 'True' else 'benign'} full-stack decisions: {dict(split)}")
