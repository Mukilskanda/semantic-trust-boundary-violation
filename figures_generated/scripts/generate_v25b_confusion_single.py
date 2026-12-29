"""
Decision counts of the full pipeline on STBV-Bench v2.5b, from papers/revision/run_benchmarks.py.
"""
import csv, pathlib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "figures_generated"
plt.rcParams.update({"font.size": 9, "figure.dpi": 150})

rows = list(csv.DictReader(open(ROOT / "papers/revision/results/v25b_hardmined.csv", encoding="utf-8")))
LEVELS = ["ACCEPT", "CAUTION", "REJECT"]
mat = np.array([[sum(r["is_attacker"] == truth and r["full"] == level for r in rows) for level in LEVELS]
                for truth in ("False", "True")])

fig, ax = plt.subplots(figsize=(3.6, 2.5))
ax.imshow(mat, cmap="Greys", vmin=0, aspect="auto")
for i in range(2):
    for j in range(3):
        ax.text(j, i, f"{mat[i, j]:,}", ha="center", va="center", fontsize=11,
                color="white" if mat[i, j] > mat.max() / 2 else "black")
ax.set_xticks(range(3)); ax.set_xticklabels([level.capitalize() for level in LEVELS])
ax.set_yticks([0, 1]); ax.set_yticklabels(["Benign", "Malicious"])
plt.tight_layout()
plt.savefig(OUT / "fig_v25b_confusion_single.pdf")
plt.close()
print(mat)
