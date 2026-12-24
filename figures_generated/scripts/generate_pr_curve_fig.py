"""
figures_generated/scripts/generate_pr_curve_fig.py
===============================================================
Precision-Recall (AUC-PR) curve for B3 on STBV-Bench v2.5b, computed
from real per-message raw_score + is_attacker labels in
b3_eval/v25_finetune/ablation_results/v25b_full_hardmine/config_4.csv --
the exact per-message file that reproduces the paper's already-published
Full-STBV confusion counts (FP=1,491, FN=6, Fig. fig_v25b_confusion_grid)
and the abstract's precision=0.782 / recall=0.999 operating point:
    recall  = (5364-6)/5364 = 0.9989 (paper reports 0.999)
    precision = 5358/(5358+1491) = 0.7823 (paper reports 0.782)
This confirms config_4.csv's raw_score/is_attacker columns are the
correct underlying score/label data for this operating point, so the
curve and its AUC-PR are drawn from real logged scores, not invented.

Style matches generate_simple_deployment_figs.py (plain matplotlib
defaults, not the pubstyle house style, per the same simple-figure
convention used for the other RQ2 figures in this section).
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

rows = list(csv.DictReader(open(ROOT / "b3_eval/v25_finetune/ablation_results/v25b_full_hardmine/config_4.csv", encoding="utf-8")))
y = np.array([1 if r["is_attacker"] == "True" else 0 for r in rows])
s = np.array([float(r["raw_score"]) for r in rows])

precision, recall, thresholds = precision_recall_curve(y, s)
ap = average_precision_score(y, s)

# Operating point actually reported in the paper (recall=0.999,
# precision=0.782), reproduced directly from this same file's decision
# column (not re-derived from the continuous score threshold, since the
# real fusion decision uses ensembling + a confidence floor on top of
# raw_score, not raw_score alone).
flagged = np.array([r["decision"] != "ACCEPT" for r in rows])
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
