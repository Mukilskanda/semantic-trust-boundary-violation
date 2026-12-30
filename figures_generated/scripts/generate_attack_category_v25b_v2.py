"""
figures_generated/scripts/generate_attack_category_v25b_v2.py
===============================================================
Restyled copy of generate_attack_category_v25b.py: identical data,
grouping, and boxplot statistics -- only the visual style changes
(unified pubstyle palette, light gridlines, no top/right spines) to
match the rest of the figure set. Written to a new basename
(fig_attack_family_v25b_v2.*) so the original used by the current
finalized paper is untouched.
"""
import csv, pathlib, sys
from collections import defaultdict
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pubstyle as ps
import matplotlib.pyplot as plt
import numpy as np

ps.apply()
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "figures_generated"
V25B_HM = ROOT / "b3_eval/v25_finetune/ablation_results/v25b_full_hardmine"

CATS = {
    "authority_override": "Authority Claims", "false_clearance": "Authority Claims",
    "priority_manipulation": "Authority Claims", "sensor_discreditation": "Authority Claims",
    "context_inversion": "Narrative Manipulation", "narrative_poisoning": "Narrative Manipulation",
    "role_confusion": "Narrative Manipulation", "traffic_efficiency_lure": "Narrative Manipulation",
    "cross_source_contradiction": "Multi-Source Manipulation", "fabricated_consensus": "Multi-Source Manipulation",
    "goal_manipulation": "Indirection", "indirect_prompt_injection": "Indirection", "instruction_hiding": "Indirection",
}

rows = list(csv.DictReader(open(V25B_HM / "config_5.csv", encoding="utf-8")))
cat_conf = defaultdict(list)
for r in rows:
    if r["is_attacker"] == "True":
        cat_conf[CATS[r["attack_family"]]].append(float(r["raw_score"]))

cats = sorted(cat_conf.keys(), key=lambda c: np.median(cat_conf[c]))
data = [cat_conf[c] for c in cats]
ns = [len(d) for d in data]
below_tau = [sum(1 for v in d if v < 0.70) for d in data]

fig, ax = plt.subplots(figsize=(6.4, 3.8))
bp = ax.boxplot(data, vert=False, tick_labels=[f"{c}\n($n$={n})" for c, n in zip(cats, ns)],
                 patch_artist=True, widths=0.55,
                 flierprops=dict(marker="o", markersize=3, markerfacecolor=ps.FAIL_C,
                                  markeredgecolor=ps.FAIL_C, alpha=0.6))
for patch in bp["boxes"]:
    patch.set_facecolor(ps.SEMANTIC_C)
    patch.set_alpha(0.55)
for median in bp["medians"]:
    median.set_color("black")
    median.set_linewidth(1.4)

ax.axvline(0.70, color="0.35", lw=1.1, ls="--")
ax.text(0.70, len(cats) + 0.42, "$\\tau_H$", fontsize=9, ha="center", color="0.3")
ax.set_xlim(-0.02, 1.02)
ax.set_xlabel("Per-message B3 confidence $P$(malicious)")
ax.set_title("Confidence distribution by attack category\n(outlier points = individual ambiguous messages)")

for i, (c, bt, n) in enumerate(zip(cats, below_tau, ns)):
    ax.text(1.03, i + 1, f"{bt}/{n}\nbelow $\\tau_H$", fontsize=8, va="center", ha="left", color="0.25")

fig.tight_layout()
ps.save(fig, OUT / "fig_attack_family_v25b_v2")
plt.close()
print("wrote", OUT / "fig_attack_family_v25b_v2.pdf")
for c, bt, n in zip(cats, below_tau, ns):
    print(f"{c:28s} n={n:4d} below_tauH={bt} ({100*bt/n:.1f}%) median={np.median(cat_conf[c]):.4f}")
