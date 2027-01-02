"""
b3_eval/v25_finetune/scratch_threshold_sweep.py
==================================================
SCRATCH / read-only analysis script. Does NOT modify any production file.

Purpose: sweep the Trust Decision Engine's tau_L threshold
(TrustPolicy.cryptographic_reject_below, default 0.40) across the SAME
full STBV-Bench v2.5b development-influenced set (n=10,098) used to produce
b3_eval/v25_finetune/ablation_results/v25b_full_hardmine/config_5.csv
(the paper's headline Full-STBV numbers), using the SAME checkpoint
(semantic_gate_v3_mixed_lora_hardmine_merged, T=3.18) and the SAME
pipeline code (pipeline/orchestrator.py -> ISCEPipeline with
enable_mbd=enable_cp=enable_b3=True -> trust_engine/decision_engine.py
TrustDecisionEngine.decide()).

Efficiency note: B1/MBD/CP/B3 computation is IDENTICAL across all swept
tau_L values (tau_L only affects the final threshold banding inside
TrustDecisionEngine.decide(), not upstream evidence). So this script
runs the real pipeline through B1/B2(MBD/CP)/B3 exactly ONCE per sample
(config-5 equivalent), captures the resulting (b1_dict, b2_dict,
b3_result) triple, and then calls the REAL, UNMODIFIED
TrustDecisionEngine.decide() code again directly for each swept tau_L
value with a different TrustPolicy(cryptographic_reject_below=tau_L)
instance. This is not an approximation: it is the exact same fusion
code path the production run takes, just re-invoked with the policy
threshold varied, avoiding a wasteful 7x re-run of the expensive B3
transformer forward pass on identical inputs.
"""
from __future__ import annotations
import csv, json, pathlib, sys, time

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

MODEL_PATH = "b3/solution_stb/b3_semantic_gate/model/semantic_gate_v3_mixed_lora_hardmine_merged"
BENCH = ROOT / "data" / "stbv_bench" / "v25b" / "stbv_bench_v25b.jsonl"
OUT = ROOT / "b3_eval" / "v25_finetune" / "ablation_results" / "v25b_threshold_sweep"
OUT.mkdir(parents=True, exist_ok=True)

# NOTE: TrustPolicy enforces cryptographic_reject_below (tau_L) strictly <
# cryptographic_caution_below (tau_H = 0.70 by default). tau_L == 0.70 is
# therefore not a legal policy configuration; 0.69 is used as the highest
# swept value to stay just under tau_H while still probing the requested
# "up to 0.70" range. This is documented in THRESHOLD_SWEEP_ANALYSIS.md.
TAU_L_VALUES = [0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.69]


def make_override_config(model_path):
    import yaml, tempfile
    real_config = ROOT / "isce_config.yaml"
    with open(real_config, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    data["b3_semantic_gate"]["model_path"] = model_path
    data["b3_semantic_gate"]["temperature_scaling"] = 3.18
    # IMPORTANT (reproducibility fix, added after baseline-mismatch investigation):
    # config_5.csv (the paper's headline Full-STBV run) was generated on
    # 2026-08-08, BEFORE commit ec3a7e539 ("fixes made again", 2026-08-09)
    # flipped isce_config.yaml's b3_semantic_gate.confidence_aware_benign
    # from true to false. That flag controls whether a BENIGN-labeled B3
    # prediction with sub-high confidence gets risk_level "low"/"medium"
    # (which floors the fused decision to at least CAUTION) or always
    # "none" (no floor). Blindly loading TODAY's isce_config.yaml silently
    # inherited the now-false value and reproduced a materially different,
    # LOWER-FPR/LOWER-RECALL baseline than the paper. Restoring true here
    # matches the config state that actually produced config_5.csv. See
    # THRESHOLD_SWEEP_ANALYSIS.md for the full investigation.
    data["b3_semantic_gate"]["confidence_aware_benign"] = True
    tmp = pathlib.Path(tempfile.mkdtemp()) / "isce_config_override.yaml"
    with open(tmp, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f)
    return tmp


def main():
    override_path = make_override_config(MODEL_PATH)
    import pipeline.b3_bridge as b3_bridge
    b3_bridge._DEFAULT_CONFIG_PATH = override_path

    from pipeline.orchestrator import ISCEPipeline
    from b1_scsv.scsv import SCSV
    from trust_engine.policy import TrustPolicy
    from trust_engine.decision_engine import TrustDecisionEngine

    samples = [json.loads(l) for l in BENCH.read_text(encoding="utf-8").splitlines() if l.strip()]
    print(f"[threshold-sweep] {len(samples)} samples, tau_L values: {TAU_L_VALUES}", flush=True)

    fieldnames = ["sample_id", "attack_family", "is_attacker", "raw_score"] + [f"decision_tauL_{t:.2f}" for t in TAU_L_VALUES]
    out_f = open(OUT / "sweep_results.csv", "w", newline="", encoding="utf-8")
    writer = csv.DictWriter(out_f, fieldnames=fieldnames)
    writer.writeheader()

    engines = {t: TrustDecisionEngine(policy=TrustPolicy(cryptographic_reject_below=t)) for t in TAU_L_VALUES}

    t_start = time.perf_counter()
    for i, s in enumerate(samples):
        if "text" in s:
            msg = {
                "header": {"station_id": 30000 + i, "message_id": 1},
                "cam": {"generation_delta_time": 1000 + i,
                        "cam_parameters": {"basic_container": {"station_type": 5,
                            "reference_position": {"latitude": 485512345, "longitude": 96123456}},
                            "high_frequency_container": {"basic_vehicle_container_high_frequency": {
                                "speed": 1200, "heading": 900, "yaw_rate": 0,
                                "steering_wheel_angle": 0, "lateral_acceleration": 0,
                                "longitudinal_acceleration": 0}}}},
                "certificate_id": f"CERT_5_{30000+i}", "cert_id": f"CERT_5_{30000+i}",
                "local_perception": {"camera": "CLEAR", "radar": "CLEAR", "lidar": "CLEAR"},
                "scene_context": {"peer_reports": [s["text"]], "rsu_messages": []},
            }
        else:
            msg = s["messages"][0] if "messages" in s else s

        is_attacker = bool(s.get("label", s.get("is_attacker")))
        family = s.get("attack_family", "unknown")

        p = ISCEPipeline(scsv=SCSV(), enable_mbd=True, enable_cp=True, enable_b3=True)
        res = p.run([msg], context="urban")
        b1_dict, b2_dict, b3_result = res["b1"], res["b2"], res["b3"] or {}
        raw = (b3_result or {}).get("p_malicious")

        row = {"sample_id": s.get("sample_id", i), "attack_family": family,
               "is_attacker": is_attacker, "raw_score": raw}
        for t in TAU_L_VALUES:
            fd = engines[t].decide(b1_dict, b2_dict, b3_result)
            row[f"decision_tauL_{t:.2f}"] = fd.trust_level.value
        writer.writerow(row)

        if (i + 1) % 500 == 0:
            out_f.flush()
            elapsed = time.perf_counter() - t_start
            rate = (i + 1) / elapsed
            eta = (len(samples) - (i + 1)) / rate if rate > 0 else float("nan")
            print(f"  {i+1}/{len(samples)} ({elapsed:.0f}s elapsed, ~{eta:.0f}s remaining)", flush=True)

    out_f.close()
    total_s = time.perf_counter() - t_start
    print(f"[done] {len(samples)} samples in {total_s:.1f}s", flush=True)
    (OUT / "run_manifest.json").write_text(json.dumps({
        "checkpoint": "final_continued", "model_path": MODEL_PATH, "bench": str(BENCH),
        "n_samples": len(samples), "tau_L_values": TAU_L_VALUES, "total_seconds": total_s}, indent=2))


if __name__ == "__main__":
    main()
