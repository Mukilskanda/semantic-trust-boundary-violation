"""Print LaTeX rows for the ITE-Bench and v2.5b tables from run_benchmarks.py output.

    python papers/revision/benchmark_results.py ite ite.csv
"""
import csv
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trust_engine.dempster_shafer import MassFunction, combine

ROWS = {"ite": [("B1+B2", "upstream"), ("B3 only", "b3_only"), ("Full STBV", "full")],
        "v25b": [("B3 only", "b3_only"), ("Full STBV", "full")]}


def metrics(rows, column):
    """Caution and Reject both count as alerts."""
    counts = Counter((row["is_attacker"] == "True", row[column] != "ACCEPT") for row in rows)
    tp, fn, fp, tn = counts[True, True], counts[True, False], counts[False, True], counts[False, False]
    return {"accuracy": (tp + tn) / len(rows), "precision": tp / (tp + fp) if tp + fp else 0.0,
            "recall": tp / (tp + fn), "f1": 2 * tp / (2 * tp + fp + fn), "fpr": fp / (fp + tn)}


def level(score):
    return "REJECT" if score < 0.40 else "CAUTION" if score < 0.70 else "ACCEPT"


def fusion_levels(row):
    """Decisions of simpler fusion rules on the same upstream and B3 evidence."""
    names = ("Maximum severity", "Average score", "Dempster, no floors", "Yager, no floors")
    if not row["p_malicious"]:  # fatal B1 failure, so B3 never ran
        return dict.fromkeys(names, "REJECT")
    p = float(row["p_malicious"])
    upstream = MassFunction.from_score_confidence(float(row["upstream_score"]),
                                                  min(0.98, float(row["upstream_confidence"])))
    semantic = MassFunction.from_score_confidence(float(p < 0.5), min(0.98, max(p, 1 - p)))
    yager, conflict = combine(upstream, semantic), upstream.conflict_with(semantic)
    dempster = (yager.m_A + 0.5 * upstream.m_theta * semantic.m_theta) / (1 - conflict)
    severity = max((row["upstream"], row["b3_only"]), key=("ACCEPT", "CAUTION", "REJECT").index)
    return dict(zip(names, (severity, level((upstream.pignistic_trust_score() + 1 - p) / 2),
                            level(dempster), level(yager.pignistic_trust_score()))))


def latex(benchmark, rows):
    return [f"{label} & " + " & ".join(f"{value:.3f}" for value in metrics(rows, column).values()) + r" \\"
            for label, column in ROWS[benchmark]]


if __name__ == "__main__":
    name, path = sys.argv[1], Path(sys.argv[2])
    with path.open(encoding="utf-8", newline="") as handle:
        data = list(csv.DictReader(handle))
    print("% " + path.with_suffix(".json").read_text(encoding="utf-8").replace("\n", " "))
    print("\n".join(latex(name, data)))
    levels = [{**row, **fusion_levels(row)} for row in data]
    for rule in fusion_levels(data[0]):
        same = sum(row[rule] == row["full"] for row in levels)
        print(f"{rule} & " + " & ".join(f"{v:.3f}" for v in metrics(levels, rule).values())
              + rf" \\  % same decision as the engine: {same}/{len(data)}")
    for truth in ("False", "True"):
        split = Counter(row["full"] for row in data if row["is_attacker"] == truth)
        print(f"% {'attack' if truth == 'True' else 'benign'} full-stack decisions: {dict(split)}")
