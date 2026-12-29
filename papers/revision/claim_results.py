"""Build the claim-check table from the saved validation and frozen test runs."""

import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "deployment_eval/results/claim_validation"


def rows(name):
    report = json.loads((DATA / f"roadside_{name}_summary.json").read_text())
    if report["cases"] != 450:
        raise ValueError("Expected 30 seeds per condition")
    attacks, honest = report["attacks"], report["honest"]
    total_attacks = sum(attacks["before"].values())
    total_honest = sum(honest["before"].values())
    return {
        "Contradictions on honest claims": report["honest_false_contradictions"],
        "Detected with eligible peers": report["eligible_attack_contradictions"],
        "Detected across all false claims": report["all_attack_contradictions"],
        "Unknown verdicts": [report["unknown"], report["cases"]],
        "Attacks accepted before floor": [attacks["before"].get("ACCEPT", 0), total_attacks],
        "Attacks accepted after floor": [attacks["after"].get("ACCEPT", 0), total_attacks],
        "Benign Caution after floor": [honest["after"].get("CAUTION", 0), total_honest],
        "Benign Reject after floor": [honest["after"].get("REJECT", 0), total_honest],
        "B3-benign attacks escalated": [report["b3_benign_attacks_escalated"]],
        "Checker p95/p99 (ms)": [f"{v:.3f}" for v in report["check_ms_p95_p99"]],
    }


def main():
    validation, test = rows("rows"), rows("test")
    table = [
        r"\begin{table}[!t]", r"\centering", r"\caption{SUMO road-status checks, 30 seeds per condition.}",
        r"\label{tab:claim_check}", r"\footnotesize", r"\begin{tabular}{@{}lrr@{}}",
        r"\toprule", r"Measure & Validation & Test \\", r"\midrule",
    ]
    for key in validation:
        values = ["/".join(map(str, group[key])) for group in (validation, test)]
        table.append(" & ".join([key, *values]) + r" \\")
    table.extend([r"\bottomrule", r"\end{tabular}", r"\end{table}"])
    (HERE / "claim_results.tex").write_text("\n".join(table) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
