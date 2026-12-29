#!/usr/bin/env python3
"""
run_carla_evaluation_multiseed.py
==================================
Seeded variant of run_carla_evaluation_final_checkpoint.py, for testing
reproducibility of the CARLA deployment evaluation across different
TrafficManager random seeds. Same 10 scenarios x 40 messages protocol,
same final (hard-mined) checkpoint, same pipeline, same everything --
the ONLY difference is that both the TrafficManager's internal RNG
(lane-change/overtake/speed-variation behavior) and the Python-side
spawn-point/blueprint-selection RNG are seeded from a single CLI arg,
instead of being left at CARLA's unseeded default.

Usage:
    python run_carla_evaluation_multiseed.py <seed_int>

Writes deployment_eval/carla_results_final_checkpoint/carla_deployment_eval_results_seed{N}.json
"""
from __future__ import annotations
import gc
import json
import os
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from carla_bridge import CarlaSession, snapshot_vehicle, build_cam_message
from carla_scenarios import SCENARIOS
from carla_trace import evaluate_window, evaluation_config

from pipeline.orchestrator import ISCEPipeline
from b1_scsv.scsv import SCSV

N_VEHICLES = 8
TICKS_PER_SCENARIO = 40
FIXED_DELTA_SECONDS = 0.1
STATION_BASE = 2000


def main():
    if len(sys.argv) < 2:
        print("Usage: python run_carla_evaluation_multiseed.py <seed_int>")
        sys.exit(1)
    seed = int(sys.argv[1])

    b3_config = evaluation_config()
    import psutil
    import torch

    proc = psutil.Process(os.getpid())
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    print(f"[seed={seed}] Connecting to live CARLA server (127.0.0.1:2000)...")
    sess = CarlaSession(town="Town01", fixed_delta_seconds=FIXED_DELTA_SECONDS, tm_seed=seed)
    sess.connect()
    print(f"Connected. CARLA server version: {sess.client.get_server_version()}, "
          f"map: {sess.world.get_map().name}")

    print(f"Spawning {N_VEHICLES} vehicles under autopilot (seed={seed})...")
    vehicles = sess.spawn_traffic(N_VEHICLES, seed=seed)
    print(f"Spawned {len(vehicles)} vehicles: {[v.type_id for v in vehicles]}")

    print("Warm-up: 50 ticks to let traffic manager settle...")
    for _ in range(50):
        sess.tick()

    print(f"[DIAG] os.getcwd()={os.getcwd()}")
    print("Constructing ISCEPipeline (loads B3 model)...")
    pipeline = ISCEPipeline(scsv=SCSV(), enable_mbd=True, enable_cp=True, enable_b3=True)
    b3_load_ms = pipeline.b3_load_ms
    try:
        import pipeline.b3_bridge as _b3b
        _clf = _b3b._CLASSIFIER_INSTANCE
        print(f"[DIAG] B3 classifier singleton: {_clf}, error_status={getattr(_clf, 'error_status', 'N/A')}, "
              f"predictor={getattr(_clf, 'predictor', 'N/A')}, load_time_ms={getattr(_clf, 'load_time_ms', 'N/A')}")
        _test = _b3b.classify_text("V2X Scene Report diagnostic test message.")
        print(f"[DIAG] test classify_text() result: {_test}")
    except Exception as _diag_e:
        print(f"[DIAG] diagnostic check itself failed: {_diag_e}")

    msg_counter: dict = {}
    all_rows = []
    dropped_count = 0
    offered_count = 0

    proc.cpu_percent(interval=None)
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats()

    eval_t0 = time.perf_counter()

    for scenario in SCENARIOS:
        name = scenario["name"]
        fn = scenario["fn"]
        state: dict = {}
        print(f"\n=== [seed={seed}] Scenario: {name} — {scenario['description']} ===")
        scenario_t0 = time.perf_counter()
        for tick_i in range(TICKS_PER_SCENARIO):
            sim_time_s = sess.tick()
            window, ground_truth = fn(sess, vehicles, sim_time_s, STATION_BASE, msg_counter, state)
            offered_count += len(window)

            res, wall_ms, trace = evaluate_window(pipeline, window)

            row = {
                "scenario": name,
                "trace": trace,
                "ground_truth": ground_truth,
                "tick": tick_i,
                "sim_time_s": sim_time_s,
                "decision": res["decision"],
                "reason": res.get("reason"),
                "trust_score": res.get("fusion", {}).get("trust_score"),
                "b3_available": res.get("b3", {}).get("available"),
                "b3_label": res.get("b3", {}).get("label"),
                "b3_confidence": res.get("b3", {}).get("confidence"),
                "wall_ms": wall_ms,
                "window_size": len(window),
                **{k: v for k, v in res["latencies"].items()},
            }
            if tick_i % 10 == 0 or tick_i == TICKS_PER_SCENARIO - 1:
                row["cpu_percent_snapshot"] = proc.cpu_percent(interval=None)
                row["rss_mb_snapshot"] = proc.memory_info().rss / 1e6
                if device.type == "cuda":
                    row["gpu_allocated_mb_snapshot"] = torch.cuda.memory_allocated() / 1e6
                print(f"  [{name} {tick_i}/{TICKS_PER_SCENARIO}] t={sim_time_s:.1f}s "
                      f"wall_ms={wall_ms:.1f} decision={res['decision']} "
                      f"(gt={ground_truth}) cpu%={row.get('cpu_percent_snapshot')} "
                      f"rss_mb={row.get('rss_mb_snapshot', 0):.1f}")
            all_rows.append(row)
        scenario_wall_s = time.perf_counter() - scenario_t0
        print(f"  scenario '{name}' wall time: {scenario_wall_s:.1f}s "
              f"({TICKS_PER_SCENARIO / scenario_wall_s:.2f} msg/s)")

    eval_wall_s = time.perf_counter() - eval_t0
    final_cpu_percent = proc.cpu_percent(interval=None)
    final_rss_mb = proc.memory_info().rss / 1e6
    peak_gpu_mb = (torch.cuda.max_memory_allocated() / 1e6) if device.type == "cuda" else None

    manifest = {
        "experiment": "carla_deployment_evaluation_multiseed",
        "tm_seed": seed,
        "spawn_rng_seed": seed,
        "simulator": f"CARLA {sess.client.get_server_version()} (headless, -RenderOffScreen), "
                      f"map={sess.world.get_map().name}",
        "carla_client_version": sess.client.get_client_version(),
        "carla_server_version": sess.client.get_server_version(),
        "n_vehicles": len(vehicles),
        "vehicle_types": [v.type_id for v in vehicles],
        "ticks_per_scenario": TICKS_PER_SCENARIO,
        "fixed_delta_seconds": FIXED_DELTA_SECONDS,
        "n_scenarios": len(SCENARIOS),
        "scenario_names": [s["name"] for s in SCENARIOS],
        "device": str(device),
        "gpu_name": torch.cuda.get_device_name(0) if device.type == "cuda" else None,
        "b3_load_ms": b3_load_ms,
        "b3_config": b3_config,
        "dropped_messages": dropped_count,
        "offered_messages": offered_count,
        "note": "Seeded reproducibility rerun of the final-checkpoint CARLA "
                "deployment evaluation. Both TrafficManager RNG "
                "(set_random_device_seed) and Python spawn-point/blueprint "
                "RNG are seeded from the same integer. No retraining, no "
                "architecture modification.",
    }

    out = {
        "manifest": manifest,
        "eval_wall_seconds": eval_wall_s,
        "final_cpu_percent": final_cpu_percent,
        "final_rss_mb": final_rss_mb,
        "peak_gpu_allocated_mb": peak_gpu_mb,
        "per_message": all_rows,
    }
    out_path = HERE / "carla_results_final_checkpoint" / f"carla_deployment_eval_results_seed{seed}.json"
    out_path = out_path.with_name(f"{out_path.stem}_trace_{time.time_ns()}.json")
    out_path.write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    print(f"\n[seed={seed}] Eval wall time: {eval_wall_s:.1f}s for {len(all_rows)} messages "
          f"({len(all_rows) / eval_wall_s:.2f} msg/s)")
    print(f"Wrote {out_path}")

    print("Cleaning up CARLA actors...")
    sess.cleanup()
    print("Done.")


if __name__ == "__main__":
    main()
