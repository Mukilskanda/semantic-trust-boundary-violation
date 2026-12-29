"""
Precision-recall curve of B3 on STBV-Bench v2.5b, from papers/revision/run_benchmarks.py.
The marker is the full pipeline, counting Caution and Reject as alerts.
"""
import csv, pathlib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import precision_recall_curve, average_precision_score

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "figures_generated"
plt.rcParams.update({"figure.dpi": 150})

rows = list(csv.DictReader(open(ROOT / "papers/revision/results/v25b_hardmined.csv", encoding="utf-8")))
y = np.array([1 if r["is_attacker"] == "True" else 0 for r in rows])
s = np.array([float(r["p_malicious"]) for r in rows])

precision, recall, thresholds = precision_recall_curve(y, s)
ap = average_precision_score(y, s)

# Operating point from this same file's full-pipeline decision
# column (not re-derived from the continuous score threshold, since the
# real fusion decision uses ensembling + a confidence floor on top of
# raw_score, not raw_score alone).
flagged = np.array([r["full"] != "ACCEPT" for r in rows])
tp = int(((y == 1) & flagged).sum())
fp = int(((y == 0) & flagged).sum())
fn = int(((y == 1) & ~flagged).sum())
op_precision = tp / (tp + fp)
op_recall = tp / (tp + fn)

fig, ax = plt.subplots(figsize=(5.0, 3.8))
ax.plot(recall, precision, lw=1.4, color="tab:blue", label=f"B3, STBV-Bench v2.5b (AUC-PR={ap:.3f})")
ax.scatter([op_recall], [op_precision], color="tab:red", zorder=5,
           label=f"Deployed operating point\n(recall={op_recall:.3f}, precision={op_precision:.3f})")
ax.annotate(f"({op_recall:.3f}, {op_precision:.3f})", (op_recall, op_precision),
            textcoords="offset points", xytext=(-90, -18), fontsize=7.5, color="tab:red")
ax.set_xlabel("Recall")
ax.set_ylabel("Precision")
ax.set_title("Precision-Recall curve, B3 semantic gate (v2.5b, $n{=}10{,}098$)")
ax.set_xlim(0.0, 1.02)
ax.set_ylim(0.0, 1.02)
ax.legend(loc="lower left", fontsize=7.5)
fig.tight_layout()
fig.savefig(OUT / "fig_pr_curve.pdf", bbox_inches="tight")
fig.savefig(OUT / "fig_pr_curve.png", bbox_inches="tight", dpi=200)
plt.close(fig)

print(f"AUC-PR (average precision) = {ap:.4f}")
print(f"Operating point: recall={op_recall:.4f} precision={op_precision:.4f} (tp={tp} fp={fp} fn={fn})")
