"""
Left: ITE-Bench recall by layer. Right: decisions on the recorded live CARLA windows, ten seeds.
Both come from papers/revision/run_benchmarks.py and carla_rescore.py, except the B1-only recall,
which is archived in ite_bench/results/ite_config_1.csv.
"""
import csv
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pubstyle as ps
import matplotlib.pyplot as plt
import numpy as np

ps.apply()
plt.rcParams["font.family"] = "DejaVu Sans"
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "figures_generated"

def read(path):
    return list(csv.DictReader(open(ROOT / path, encoding="utf-8")))


def recall_of(rows, column):
    attacks = [r for r in rows if r["is_attacker"] == "True"]
    return sum(r[column] != "ACCEPT" for r in attacks) / len(attacks)


stages = ["B1", "B1+B2", "Full\nSTBV"]
ite = read("papers/revision/results/ite_hardmined.csv")
recall = [recall_of(read("ite_bench/results/ite_config_1.csv"), "decision"),
          recall_of(ite, "upstream"), recall_of(ite, "full")]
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

carla = read("papers/revision/results/carla_hardmined.csv")
order = ["normal_driving", "road_closure", "accident", "emergency_vehicle", "authority_override",
         "false_hazard_clearance", "replay_attack", "sybil_attack", "goal_manipulation", "semantic_manipulation"]
scen_labels = [name.replace("_", " ") + (" (honest)" if i < 4 else "") for i, name in enumerate(order)]
# The replay scenario starts with honest messages, which are left out of its attack bar.
groups = [[r["before"] for r in carla if r["scenario"] == name and (r["ground_truth"] == "benign") == (i < 4)]
          for i, name in enumerate(order)]
scen_reject, scen_caution, scen_accept = ([100 * g.count(level) / len(g) for g in groups]
                                          for level in ("REJECT", "CAUTION", "ACCEPT"))

ypos = np.arange(len(scen_labels))
ax2.barh(ypos, scen_reject, color=ps.FAIL_C, height=0.62, label="Reject", edgecolor="0.2", linewidth=0.4)
ax2.barh(ypos, scen_caution, left=scen_reject, color=ps.CAUTION_ROLE_C, height=0.62, label="Caution", edgecolor="0.2", linewidth=0.4)
ax2.barh(ypos, scen_accept, left=[r + c for r, c in zip(scen_reject, scen_caution)],
         color=ps.SUCCESS_C, height=0.62, label="Accept", edgecolor="0.2", linewidth=0.4)
ax2.set_yticks(ypos); ax2.set_yticklabels(scen_labels, fontsize=6.6)
ax2.invert_yaxis()
ax2.set_xlim(0, 100)
ax2.set_xlabel("Share of windows (%), ten seeds", fontsize=7.6)
ax2.set_title("Recorded CARLA windows:\ndecision split per scenario", fontsize=8.6)
ax2.legend(loc="lower right", fontsize=6.3, framealpha=0.9)
for spine in ("top", "right"):
    ax2.spines[spine].set_visible(False)

fig.tight_layout()
fig.subplots_adjust(bottom=0.28, top=0.82)
ps.save(fig, OUT / "fig_layer_responsibility")
plt.close()
print("[defense_in_depth_staircase] rebuilt from Table II + Table V real values, no new metric")
