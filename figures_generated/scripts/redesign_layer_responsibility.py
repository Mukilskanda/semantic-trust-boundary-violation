"""
Defense-in-Depth Staircase (replaces the checkmark/triangle/dash "Layer-wise
Threat Coverage Matrix" per LAYER_FIGURE_REDESIGN.md: a binary-symbol matrix
was judged to communicate almost no information, since every "checkmark"
cell looked identical regardless of the real magnitude behind it).

Every value plotted is copied directly from Table II (tab:ite_ablation,
ITE-Bench recall progression, n=9,900) and Table V (tab:carla, this
session's real, freshly-rerun final-checkpoint live-CARLA results) --
no new metric is computed here.
"""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pubstyle as ps
import matplotlib.pyplot as plt
import numpy as np

ps.apply()
plt.rcParams["font.family"] = "DejaVu Sans"
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "figures_generated"

# Real recall progression, ITE-Bench, Table II (tab:ite_ablation).
# CP (Cooperative Perception) is part of the architecture but is omitted from
# this benchmark progression: its event-field gate is unpopulated on
# ITE-Bench, so B1+B2+CP is numerically identical to B1+B2 here and adds no
# plottable point (see prose discussion in Section on Layer Validation).
stages = ["B1", "B1+B2", "Full\nSTBV"]
recall = [0.381, 0.667, 1.000]
gains = [recall[0]] + [recall[i] - recall[i-1] for i in range(1, len(recall))]
closes = ["closes\ncommunication", "closes\nbehavioral", "closes\nsemantic"]

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.8, 4.4), gridspec_kw={"width_ratios": [1.05, 1]})

x = np.arange(len(stages))
colors = [ps.ARCH_C, ps.ARCH_C, ps.SUCCESS_C]
bars = ax1.bar(x, recall, color=colors, width=0.55, edgecolor="0.2", linewidth=0.6)
ax1.plot(x, recall, "o-", color="0.2", lw=1.2, ms=4, zorder=5)
for i, (xi, r, g) in enumerate(zip(x, recall, gains)):
    ax1.text(xi, r + 0.035, f"{r:.3f}", ha="center", fontsize=9.5, fontweight="bold")
    if i > 0:
        sign = "+" if g >= 0.0005 else ""
        ax1.text(xi + 0.32, (recall[i-1] + r) / 2, f"{sign}{g:.3f}", ha="left", va="center", fontsize=7.5, color="0.3")
for i, (xi, c) in enumerate(zip(x, closes)):
    ax1.annotate(c, xy=(xi, 0), xytext=(xi, -0.30), ha="center", va="top", fontsize=7.3, color="0.3", annotation_clip=False)

ax1.set_xticks(x); ax1.set_xticklabels(stages, fontsize=9.5)
ax1.set_ylim(0, 1.12)
ax1.set_xlim(-0.6, len(stages) - 0.2)
ax1.set_ylabel("Overall recall, ITE-Bench ($n{=}9{,}900$)\n(communication+behavioral+semantic mix)", fontsize=8.8)
ax1.set_title("Defense-in-depth: each layer's real,\nmeasured contribution to overall recall", fontsize=9.5)
fig.subplots_adjust(bottom=0.28)
for spine in ("top", "right"):
    ax1.spines[spine].set_visible(False)

# Panel B: real mean Reject/Caution/Accept split per live-CARLA scenario,
# final checkpoint, averaged over 5 seeded traffic-manager reruns
# (CARLA_MULTISEED_EVALUATION.md Sec. 3 -- real per-seed R/C/A counts,
# out of 40 messages/scenario; mean taken here, not a new experiment).
# Deliberately uses the multi-seed means rather than the single unseeded
# run shown in Table VI, since several scenarios (road_closure,
# semantic_manipulation, goal_manipulation) do not reproduce as flat
# 40/0/0 under seeding -- this panel shows the real, seed-averaged spread.
scen_labels = ["authority_override", "false_hazard_clearance", "replay_attack", "sybil_attack",
               "emergency_vehicle", "accident", "normal_driving", "goal_manipulation",
               "semantic_manipulation*", "road_closure"]
scen_reject  = [40.0, 40.0, 39.0, 38.0, 36.6, 35.6, 7.6, 17.6, 14.4, 1.2]
scen_caution = [0.0, 0.0, 1.0, 2.0, 3.4, 4.4, 31.4, 22.4, 25.6, 38.8]
scen_accept  = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0]

ypos = np.arange(len(scen_labels))
ax2.barh(ypos, scen_reject, color=ps.FAIL_C, height=0.62, label="Reject", edgecolor="0.2", linewidth=0.4)
ax2.barh(ypos, scen_caution, left=scen_reject, color=ps.CAUTION_ROLE_C, height=0.62, label="Caution", edgecolor="0.2", linewidth=0.4)
ax2.barh(ypos, scen_accept, left=[r + c for r, c in zip(scen_reject, scen_caution)],
         color=ps.SUCCESS_C, height=0.62, label="Accept", edgecolor="0.2", linewidth=0.4)
ax2.set_yticks(ypos); ax2.set_yticklabels(scen_labels, fontsize=6.6)
ax2.invert_yaxis()
ax2.set_xlim(0, 40)
ax2.set_xlabel("Messages (of 40), mean across 5 seeds", fontsize=7.6)
ax2.set_title("Live CARLA, final checkpoint: mean decision\nsplit per scenario across 5 seeded reruns", fontsize=8.6)
ax2.legend(loc="lower right", fontsize=6.3, framealpha=0.9)
for spine in ("top", "right"):
    ax2.spines[spine].set_visible(False)

fig.tight_layout()
fig.subplots_adjust(bottom=0.28, top=0.82)
ps.save(fig, OUT / "fig_layer_responsibility")
plt.close()
print("[defense_in_depth_staircase] rebuilt from Table II + Table V real values, no new metric")
