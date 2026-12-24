"""
figures_generated/scripts/generate_pr_curve_fig_v2.py
===============================================================
Restyled copy of generate_pr_curve_fig.py: identical data, computation,
and curve -- only the visual style changes (unified pubstyle palette,
light gridlines, no top/right spines) to match the rest of the figure
set. Written to new file basenames (fig_pr_curve_v2.*) so the original
fig_pr_curve.* used by the current finalized paper is untouched.
"""
import csv, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pubstyle as ps
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import precision_recall_curve, average_precision_score

ps.apply()
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "figures_generated"

rows = list(csv.DictReader(open(ROOT / "b3_eval/v25_finetune/ablation_results/v25b_full_hardmine/config_4.csv", encoding="utf-8")))
y = np.array([1 if r["is_attacker"] == "True" else 0 for r in rows])
s = np.array([float(r["raw_score"]) for r in rows])

precision, recall, thresholds = precision_recall_curve(y, s)
ap = average_precision_score(y, s)

flagged = np.array([r["decision"] != "ACCEPT" for r in rows])
tp = int(((y == 1) & flagged).sum())
fp = int(((y == 0) & flagged).sum())
fn = int(((y == 1) & ~flagged).sum())
op_precision = tp / (tp + fp)
op_recall = tp / (tp + fn)

fig, ax = plt.subplots(figsize=(5.6, 3.8))
ax.plot(recall, precision, lw=2.0, color=ps.SEMANTIC_C, label=f"B3, STBV-Bench v2.5b (AUC-PR={ap:.3f})")
ax.scatter([op_recall], [op_precision], color=ps.FAIL_C, zorder=5, s=45,
           label=f"Deployed operating point\n(recall={op_recall:.3f}, precision={op_precision:.3f})")
ax.annotate(f"({op_recall:.3f}, {op_precision:.3f})", (op_recall, op_precision),
            textcoords="offset points", xytext=(-90, -18), fontsize=8, color=ps.FAIL_C)
ax.set_xlabel("Recall")
ax.set_ylabel("Precision")
ax.set_title("Precision-Recall curve, B3 semantic gate (v2.5b, $n{=}10{,}098$)")
ax.set_xlim(0.0, 1.02)
ax.set_ylim(0.0, 1.02)
ax.legend(loc="lower left")
fig.tight_layout()
ps.save(fig, OUT / "fig_pr_curve_v2")
plt.close(fig)

print(f"AUC-PR (average precision) = {ap:.4f}")
print(f"Operating point: recall={op_recall:.4f} precision={op_precision:.4f} (tp={tp} fp={fp} fn={fn})")
