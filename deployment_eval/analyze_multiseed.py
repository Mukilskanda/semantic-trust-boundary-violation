import json, statistics, collections

SEEDS = [101, 202, 303, 404, 505]
BASE = "carla_results_final_checkpoint/carla_deployment_eval_results_seed{}.json"
ORIG_BASE = "carla_results_final_checkpoint/carla_deployment_eval_results_final_checkpoint.json"

def load(seed):
    with open(BASE.format(seed)) as f:
        return json.load(f)

all_data = {s: load(s) for s in SEEDS}
try:
    with open(ORIG_BASE) as f:
        orig = json.load(f)
except FileNotFoundError:
    orig = None

scenarios = None
print("=== Per-scenario R/C/A per seed ===")
table = collections.defaultdict(dict)
for s in SEEDS:
    rows = all_data[s]["per_message"]
    per_scen = collections.defaultdict(collections.Counter)
    for r in rows:
        per_scen[r["scenario"]][r["decision"]] += 1
    if scenarios is None:
        scenarios = list(per_scen.keys())
    for scen in scenarios:
        c = per_scen[scen]
        table[scen][s] = (c.get("ACCEPT",0), c.get("CAUTION",0), c.get("REJECT",0))

if orig is not None:
    rows = orig["per_message"]
    per_scen = collections.defaultdict(collections.Counter)
    for r in rows:
        per_scen[r["scenario"]][r["decision"]] += 1
    for scen in scenarios:
        c = per_scen[scen]
        table[scen]["orig(unseeded)"] = (c.get("ACCEPT",0), c.get("CAUTION",0), c.get("REJECT",0))

for scen in scenarios:
    print(f"\n{scen}:")
    for key, val in table[scen].items():
        print(f"  seed={key}: A={val[0]} C={val[1]} R={val[2]}")

print("\n=== Latency (wall_ms) per seed ===")
for s in SEEDS:
    rows = all_data[s]["per_message"]
    wall = sorted(r["wall_ms"] for r in rows)
    n = len(wall)
    mean = statistics.mean(wall)
    p50 = wall[int(n*0.50)]
    p95 = wall[int(n*0.95)-1]
    p99 = wall[int(n*0.99)-1]
    print(f"seed={s}: mean={mean:.2f}ms p50={p50:.2f}ms p95={p95:.2f}ms p99={p99:.2f}ms "
          f"min={wall[0]:.2f}ms max={wall[-1]:.2f}ms eval_wall_s={all_data[s]['eval_wall_seconds']:.1f}")

if orig is not None:
    wall = sorted(r["wall_ms"] for r in orig["per_message"])
    n = len(wall)
    mean = statistics.mean(wall)
    p95 = wall[int(n*0.95)-1]
    p99 = wall[int(n*0.99)-1]
    print(f"orig(unseeded): mean={mean:.2f}ms p95={p95:.2f}ms p99={p99:.2f}ms min={wall[0]:.2f}ms max={wall[-1]:.2f}ms")

print("\n=== TrafficManager seed verification (manifest) ===")
for s in SEEDS:
    m = all_data[s]["manifest"]
    print(f"seed={s}: tm_seed={m.get('tm_seed')} vehicle_types={m.get('vehicle_types')}")
