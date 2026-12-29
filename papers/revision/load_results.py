"""Verify measured replay percentiles and render the load comparison."""
import json
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "deployment_eval/results/carla_paired/1798482113312408000"


def load(filename):
    reports = json.loads((DATA / filename).read_text())
    for report in reports:
        times = report["arrival_to_decision_samples"]
        if len(times) != 400 or report["completed"] != 400:
            raise ValueError("Incomplete replay")
        if not np.allclose(np.percentile(times, [50, 95, 99]), report["arrival_to_decision_ms"]):
            raise ValueError("Inconsistent percentiles")
        if sum(t > 100 for t in times) != report["over_100ms"]:
            raise ValueError("Incorrect deadline count")
    return {r["offered_per_s"]: r for r in reports}


def main():
    serial, batched = load("load_replay.json"), load("load_replay_batched.json")
    if serial.keys() != batched.keys():
        raise ValueError("Different loads")
    table = [r"\begin{table}[!t]", r"\centering\scriptsize",
             r"\caption{CARLA replay. Throughput in messages/s and arrival-to-decision latency in ms.}",
             r"\label{tab:load}", r"\begin{tabular}{@{}rrrrrrr@{}}", r"\toprule",
             r" & \multicolumn{3}{c}{Serial} & \multicolumn{3}{c}{Batched} \\",
             r"Load & Rate & p95 & p99 & Rate & p95 & p99 \\", r"\midrule"]
    for rate in sorted(serial):
        row = [str(rate)]
        for report in (serial[rate], batched[rate]):
            row.append(f"{report['achieved_per_s']:.1f}")
            row.extend(f"{t:.0f}" for t in report["arrival_to_decision_ms"][1:])
        table.append(" & ".join(row) + r" \\")
    table.extend([r"\bottomrule", r"\end{tabular}", r"\end{table}"])
    (HERE / "load_results.tex").write_text("\n".join(table) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
