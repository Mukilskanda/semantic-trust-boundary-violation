"""
deployment_eval/scratch_sumo_final_checkpoint.py
==================================================
SCRATCH / read-only rerun script. Does NOT modify any production file
(run_deployment_evaluation.py, isce_config.yaml, or the pipeline itself).

Purpose: rerun the EXACT same SUMO deployment-replay protocol as
run_deployment_evaluation.py (same SUMO 1.27.0 FCD trace at
deployment_eval/sumo_scenario/fcd_output.xml, same first-2000-message
budget, same window_size=5, same single persistent ISCEPipeline with
enable_mbd=enable_cp=enable_b3=True, same unmodified pipeline code),
but pointed at the CURRENT FINAL checkpoint
(semantic_gate_v3_mixed_lora_hardmine_merged, SHA-256
d126cc3cb998a4717fa833859c6affcd1320f4d60f38c3c98f9cf175720b3759,
verified against isce_config.yaml's documented hardmine-checkpoint hash)
instead of the PRIOR checkpoint
(semantic_gate_v3_mixed_lora_merged) that produced the published
81.2ms/98.9/126.6ms, 12.3msg/s, 235 Accept/1,765 Caution numbers in
deployment_eval/results/deployment_eval_results.json.

Only the b3_semantic_gate.model_path key is overridden (via a tempfile
copy of isce_config.yaml, loaded through pipeline.b3_bridge's
_DEFAULT_CONFIG_PATH module attribute -- same override mechanism used
by b3_eval/v25_finetune/scratch_threshold_sweep.py). All other config
keys (thresholds, confidence_aware_benign, temperature_scaling, etc.)
are left at whatever isce_config.yaml currently has, matching the task
instruction to override ONLY the checkpoint path.
"""
from __future__ import annotations
import json, pathlib, sys, time
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

HERE = pathlib.Path(__file__).resolve().parent
FCD_PATH = HERE / "sumo_scenario" / "fcd_output.xml"
MESSAGE_BUDGET = 2000
WINDOW_SIZE = 5

FINAL_MODEL_PATH = "b3/solution_stb/b3_semantic_gate/model/semantic_gate_v3_mixed_lora_hardmine_merged"
EXPECTED_SHA256 = "d126cc3cb998a4717fa833859c6affcd1320f4d60f38c3c98f9cf175720b3759"


def iter_fcd_events(path):
    for event, elem in ET.iterparse(str(path), events=("end",)):
        if elem.tag == "timestep":
            t = float(elem.get("time"))
            for v in elem.findall("vehicle"):
                yield (t, v.get("id"), float(v.get("x")), float(v.get("y")),
                       float(v.get("speed")), float(v.get("angle")))
            elem.clear()


def make_flat_message(t_sec, veh_id, x, y, speed_mps, angle_deg):
    return {
        "sender": int(veh_id) if veh_id.isdigit() else abs(hash(veh_id)) % 100000,
        "x": x, "y": y,
        "speed": speed_mps * 3.6,
        "heading": angle_deg % 360.0,
        "timestamp": t_sec * 1000.0,
        "source": "sumo_replay",
    }


def make_override_config(model_path):
    import yaml, tempfile
    real_config = ROOT / "isce_config.yaml"
    with open(real_config, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    data["b3_semantic_gate"]["model_path"] = model_path
    tmp = pathlib.Path(tempfile.mkdtemp()) / "isce_config_override_sumo_final.yaml"
    with open(tmp, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f)
    return tmp


def verify_checkpoint_sha256(model_path):
    import hashlib
    resolved = ROOT / model_path / "model.safetensors"
    h = hashlib.sha256(resolved.read_bytes()).hexdigest()
    return h, resolved


def main():
    import psutil
    import torch

    sha, resolved_path = verify_checkpoint_sha256(FINAL_MODEL_PATH)
    print(f"Checkpoint file: {resolved_path}")
    print(f"Checkpoint SHA-256: {sha}")
    assert sha == EXPECTED_SHA256, (
        f"Checkpoint SHA mismatch! expected {EXPECTED_SHA256}, got {sha}"
    )
    print("Checkpoint SHA-256 matches expected final (hardmine) checkpoint.")

    override_path = make_override_config(FINAL_MODEL_PATH)
    print(f"Config override written to: {override_path}")
    import pipeline.b3_bridge as b3_bridge
    b3_bridge._DEFAULT_CONFIG_PATH = override_path

    from pipeline.orchestrator import ISCEPipeline
    from b1_scsv.scsv import SCSV

    proc = psutil.Process()
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    concurrency_by_timestep = {}
    for t, veh_id, *_ in iter_fcd_events(FCD_PATH):
        concurrency_by_timestep[t] = concurrency_by_timestep.get(t, 0) + 1
    max_concurrent = max(concurrency_by_timestep.values())
    mean_concurrent = sum(concurrency_by_timestep.values()) / len(concurrency_by_timestep)
    n_timesteps_total = len(concurrency_by_timestep)
    n_messages_total = sum(concurrency_by_timestep.values())

    print(f"Full trace: {n_timesteps_total} timesteps, {n_messages_total} messages, "
          f"max_concurrent={max_concurrent}, mean_concurrent={mean_concurrent:.1f}")
    print(f"Replaying first {MESSAGE_BUDGET} messages (chronological order) through the live pipeline...")

    pipeline = ISCEPipeline(scsv=SCSV(), enable_mbd=True, enable_cp=True, enable_b3=True)

    # Verify which checkpoint the pipeline actually loaded (not just trusting
    # the config flag was applied) -- inspect the live classifier instance.
    from pipeline.b3_bridge import _CLASSIFIER_INSTANCE
    loaded_model_path = getattr(_CLASSIFIER_INSTANCE, "model_path", None)
    print(f"Pipeline's live B3 classifier model_path: {loaded_model_path}")
    assert loaded_model_path == FINAL_MODEL_PATH, (
        f"Pipeline loaded a DIFFERENT checkpoint than requested! "
        f"expected {FINAL_MODEL_PATH}, got {loaded_model_path}"
    )
    assert _CLASSIFIER_INSTANCE.error_status is None, (
        f"B3 classifier failed to load: {_CLASSIFIER_INSTANCE.error_status}"
    )
    print("Confirmed: live pipeline B3 classifier is using the FINAL (hardmine) checkpoint.")

    window = []
    per_message = []
    proc.cpu_percent(interval=None)
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats()

    replay_t0 = time.perf_counter()
    for i, (t_sec, veh_id, x, y, speed_mps, angle_deg) in enumerate(iter_fcd_events(FCD_PATH)):
        if i >= MESSAGE_BUDGET:
            break
        msg = make_flat_message(t_sec, veh_id, x, y, speed_mps, angle_deg)
        window.append(msg)
        if len(window) > WINDOW_SIZE:
            window = window[-WINDOW_SIZE:]

        t0 = time.perf_counter()
        res = pipeline.run(list(window), context="urban")
        wall_ms = (time.perf_counter() - t0) * 1000.0

        row = {
            "i": i, "sim_time_s": t_sec, "vehicle_id": veh_id,
            "decision": res["decision"], "wall_ms": wall_ms,
            **{k: v for k, v in res["latencies"].items()},
        }
        if i % 200 == 0 or i == MESSAGE_BUDGET - 1:
            row["cpu_percent_snapshot"] = proc.cpu_percent(interval=None)
            row["rss_mb_snapshot"] = proc.memory_info().rss / 1e6
            if device.type == "cuda":
                row["gpu_allocated_mb_snapshot"] = torch.cuda.memory_allocated() / 1e6
            print(f"  [{i}/{MESSAGE_BUDGET}] t={t_sec:.1f}s wall_ms={wall_ms:.1f} "
                  f"decision={res['decision']} cpu%={row.get('cpu_percent_snapshot')} "
                  f"rss_mb={row.get('rss_mb_snapshot', 0):.1f}")
        per_message.append(row)

    replay_wall_s = time.perf_counter() - replay_t0
    final_cpu_percent = proc.cpu_percent(interval=None)
    final_rss_mb = proc.memory_info().rss / 1e6
    peak_gpu_mb = (torch.cuda.max_memory_allocated() / 1e6) if device.type == "cuda" else None

    out = {
        "manifest": {
            "experiment": "deployment_evaluation_final_checkpoint_rerun",
            "simulator": "SUMO 1.27.0 (headless), FCD replay",
            "checkpoint_model_path": FINAL_MODEL_PATH,
            "checkpoint_sha256": sha,
            "message_budget": MESSAGE_BUDGET,
            "window_size": WINDOW_SIZE,
            "full_trace_n_messages": n_messages_total,
            "full_trace_n_timesteps": n_timesteps_total,
            "full_trace_max_concurrent_vehicles": max_concurrent,
            "full_trace_mean_concurrent_vehicles": mean_concurrent,
            "device": str(device),
            "gpu_name": torch.cuda.get_device_name(0) if device.type == "cuda" else None,
            "note": "Rerun of run_deployment_evaluation.py's exact protocol, only "
                     "b3_semantic_gate.model_path overridden (scratch config copy, "
                     "production isce_config.yaml untouched) to point at the FINAL "
                     "(hardmine) checkpoint. No retraining, no architecture modification.",
        },
        "replay_wall_seconds": replay_wall_s,
        "final_cpu_percent": final_cpu_percent,
        "final_rss_mb": final_rss_mb,
        "peak_gpu_allocated_mb": peak_gpu_mb,
        "per_message": per_message,
    }
    out_dir = HERE / "results_final_checkpoint"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / "deployment_eval_results_final_checkpoint.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\nReplay wall time: {replay_wall_s:.1f}s for {len(per_message)} messages "
          f"({len(per_message)/replay_wall_s:.2f} msg/s)")
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
