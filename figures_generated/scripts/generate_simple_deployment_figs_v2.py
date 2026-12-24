"""
figures_generated/scripts/generate_simple_deployment_figs_v2.py
===============================================================
Restyled copy of generate_simple_deployment_figs.py: identical data,
computation, and values (same real per-message logs) -- only the
visual style changes (unified pubstyle palette, light gridlines, no
top/right spines, colorblind-safe Accept/Caution/Reject colors) to
match the rest of the figure set. Written to new basenames (*_v2) so
the originals used by the current finalized paper are untouched.
"""
import csv, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pubstyle as ps
import matplotlib.pyplot as plt
import numpy as np

ps.apply()
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "figures_generated"

# ---------------------------------------------------------------- Fig 1
d = json.load(open(ROOT / "deployment_eval/carla_results_final_checkpoint/carla_deployment_eval_results_final_checkpoint.json", encoding="utf-8"))
pm = d["per_message"]
lat = np.array([m["total_ms"] for m in pm])

fig, ax = plt.subplots(figsize=(5.0, 3.6))
ax.plot(np.arange(len(lat)), lat, lw=1.1, color=ps.ARCH_C)
ax.axhline(100, color=ps.FAIL_C, ls="--", lw=1.3, label="100ms ETSI CAM budget")
ax.set_title("Per-message latency, live CARLA (n=400)")
ax.set_xlabel("Message index (10 live scenarios x 40)")
ax.set_ylabel("End-to-end latency (ms)")
ax.legend(loc="upper right")
fig.tight_layout()
ps.save(fig, OUT / "fig_carla_latency_simple_v2")
plt.close(fig)

# ---------------------------------------------------------------- Fig 2
sumo_stages = ["PKI", "B1", "MBD", "B2", "CP", "Synth", "B3", "Fusion"]
sumo_vals = [0.0014, 0.2231, 0.2024, 0.059, 0.0338, 0.3435, 80.1995, 0.089]  # tab:complexity, real, published
carla_stage_keys = ["pki_ms", "b1_ms", "mbd_ms", "b2_ms", "cp_ms", "synthesizer_ms", "bridge_ms", "fusion_ms"]
carla_labels = ["PKI", "B1", "MBD", "B2", "CP", "Synth", "Bridge", "Fusion"]
carla_vals = [float(np.mean([m[k] for m in pm])) for k in carla_stage_keys]

x = np.arange(len(sumo_stages))
w = 0.35
fig, ax = plt.subplots(figsize=(5.4, 3.8))
ax.bar(x - w/2, sumo_vals, width=w, label="SUMO replay", color=ps.ARCH_C)
ax.bar(x + w/2, carla_vals, width=w, label="Live CARLA", color=ps.FAIL_C)
ax.set_yscale("log")
ax.set_xticks(x)
ax.set_xticklabels(["PKI", "B1", "MBD", "B2", "CP", "Synth", "B3 /\nBridge$^*$", "Fusion"])
ax.set_ylabel("Mean latency (ms, log scale)")
ax.set_title("Per-stage latency: replay vs. live CARLA")
ax.legend()
fig.text(0.5, -0.02, "*SUMO's 7th stage is B3 (forward pass dominates); CARLA's is Bridge (CARLA world-tick sync, not B3) -- different bottlenecks, disclosed in text.",
          ha="center", fontsize=6.5, wrap=True)
fig.tight_layout()
ps.save(fig, OUT / "fig_stage_latency_compare_v2")
plt.close(fig)

# ---------------------------------------------------------------- Fig 3
rows = list(csv.DictReader(open(ROOT / "b3_eval/v25_finetune/ablation_results/v25b_full_hardmine/config_5.csv", encoding="utf-8")))
n = len(rows)
counts = {"Accept": 0, "Caution": 0, "Reject": 0}
for r in rows:
    counts[r["decision"].capitalize()] += 1

fig, ax = plt.subplots(figsize=(2.6, 2.6))
labels = list(counts.keys())
sizes = list(counts.values())
colors = [ps.ACCEPT_C, ps.CAUTION_C, ps.REJECT_C]

# Largest-remainder rounding so displayed percentages sum to exactly 100
raw_pct = [s / n * 100 for s in sizes]
floors = [int(p) for p in raw_pct]
remainder = 100 - sum(floors)
order = sorted(range(len(sizes)), key=lambda i: (raw_pct[i] - floors[i]), reverse=True)
final_pct = floors[:]
for i in order[:remainder]:
    final_pct[i] += 1
pct_iter = iter(final_pct)

def _autopct(_):
    return f"{next(pct_iter)}%"

ax.pie(sizes, labels=labels, autopct=_autopct, colors=colors, startangle=90,
       textprops={"fontsize": 9})
ax.set_title(f"Decision Distribution\n(n={n:,})", fontsize=10)
fig.tight_layout()
ps.save(fig, OUT / "fig_v25b_decision_pie_v2")
plt.close(fig)

print("Fig1 CARLA latency: mean=%.1f max=%.1f" % (lat.mean(), lat.max()))
print("Fig2 stage compare: SUMO", dict(zip(sumo_stages, sumo_vals)))
print("     CARLA", dict(zip(carla_labels, carla_vals)))
print("Fig3 decision dist:", counts, "of", n)
