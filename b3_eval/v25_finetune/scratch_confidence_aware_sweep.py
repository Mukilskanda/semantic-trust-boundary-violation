"""
b3_eval/v25_finetune/scratch_confidence_aware_sweep.py
=========================================================
SCRATCH / read-only analysis script. Does NOT modify any production file.

Purpose: (1) reproduce the confidence_aware_benign=False baseline (current
isce_config.yaml default) on the full STBV-Bench v2.5b development-influenced set
(n=10,098), through the REAL fused pipeline
(pipeline/orchestrator.py -> ISCEPipeline, enable_mbd=enable_cp=enable_b3=True
-> trust_engine/decision_engine.py TrustDecisionEngine.decide()), using the
SAME checkpoint (semantic_gate_v3_mixed_lora_hardmine_merged, T=3.18) used
for the paper's config_5.csv and the prior tau_L sweep
(THRESHOLD_SWEEP_ANALYSIS.md); and (2) sweep B3RiskPolicy's own risk-band
thresholds (high_confidence, medium_confidence) together with
confidence_aware_benign, WITHOUT re-running inference for every grid point.

Efficiency note (same pattern as scratch_threshold_sweep.py): B3's raw
per-message label/confidence/p_malicious (and B1/MBD/CP evidence) do NOT
depend on B3RiskPolicy's thresholds at all -- risk_level is a pure
downstream function of (label, confidence) via B3RiskPolicy.classify().
So this script runs the real pipeline through B1/B2(MBD/CP)/B3 exactly ONCE
per sample (identical work to config_5's run), capturing (b1_dict, b2_dict,
label, confidence, p_malicious, available, status), then for each swept
(confidence_aware_benign, high_confidence, medium_confidence) grid point:
  1. constructs a real, unmodified B3RiskPolicy(...) instance with those
     parameters and calls its real .classify(label, confidence) to get
     risk_level (not an approximation -- the actual production classmethod)
  2. reconstructs the b3_result dict (matching SemanticResult.to_dict())
     with that risk_level
  3. calls the real, unmodified TrustDecisionEngine.decide() with the
     default TrustPolicy (tau_L=0.40, tau_H=0.70 -- shown inert to this
     lever by the prior tau_L sweep, so held at default here)
This avoids re-running the ~65-75 min B3 transformer forward pass once per
grid point.
"""
from __future__ import annotations
import csv, json, pathlib, sys, time

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

MODEL_PATH = "b3/solution_stb/b3_semantic_gate/model/semantic_gate_v3_mixed_lora_hardmine_merged"
BENCH = ROOT / "data" / "stbv_bench" / "v25b" / "stbv_bench_v25b.jsonl"
OUT = ROOT / "b3_eval" / "v25_finetune" / "ablation_results" / "v25b_confidence_aware_investigation"
OUT.mkdir(parents=True, exist_ok=True)

# Risk-band threshold grid. Current production defaults (verified by reading
# pipeline/b3_bridge.py B3RiskPolicy): high_confidence=0.85, medium_confidence=0.60,
# confidence_aware_benign default False (isce_config.yaml currently has it
# explicitly False too). Grid explores a few points around the defaults in
# each direction, at confidence_aware_benign=True (since it is a no-op when
# False -- see B3RiskPolicy.classify: the confidence_aware_benign branch is
# only reached for non-malicious labels; when False it always returns
# "none" regardless of thresholds). We also include the literal current
# default (aware=False) and the paper's original config (aware=True,
# high=0.85, medium=0.60) as anchor points.
GRID = [
    # (label, confidence_aware_benign, high_confidence, medium_confidence)
    ("aware=False (current default)", False, 0.85, 0.60),
    ("aware=True, high=0.85, med=0.60 (paper baseline)", True, 0.85, 0.60),
    ("aware=True, high=0.90, med=0.60", True, 0.90, 0.60),
    ("aware=True, high=0.95, med=0.60", True, 0.95, 0.60),
    ("aware=True, high=0.85, med=0.70", True, 0.85, 0.70),
    ("aware=True, high=0.85, med=0.80", True, 0.85, 0.80),
    ("aware=True, high=0.90, med=0.75", True, 0.90, 0.75),
    ("aware=True, high=0.95, med=0.85", True, 0.95, 0.85),
    ("aware=True, high=0.85, med=0.50", True, 0.85, 0.50),
    ("aware=True, high=0.80, med=0.60", True, 0.80, 0.60),
]


def make_override_config(model_path):
    import yaml, tempfile
    real_config = ROOT / "isce_config.yaml"
    with open(real_config, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    data["b3_semantic_gate"]["model_path"] = model_path
    data["b3_semantic_gate"]["temperature_scaling"] = 3.18
    # Match TODAY's actual repo default for the primary/baseline run of this
    # script: confidence_aware_benign = False. This is the current
    # production isce_config.yaml value (unlike scratch_threshold_sweep.py,
    # which deliberately restored True to reproduce the paper). The whole
    # point of this investigation is to characterize the False state.
    data["b3_semantic_gate"]["confidence_aware_benign"] = False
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
    from pipeline.b3_bridge import B3RiskPolicy

    samples = [json.loads(l) for l in BENCH.read_text(encoding="utf-8").splitlines() if l.strip()]
    print(f"[confidence-aware-sweep] {len(samples)} samples, grid points: {len(GRID)}", flush=True)

    grid_cols = [f"decision_{i}" for i in range(len(GRID))]
    fieldnames = ["sample_id", "attack_family", "is_attacker", "raw_score",
                  "b3_label", "b3_confidence", "b3_available", "b3_status"] + grid_cols
    out_f = open(OUT / "per_sample_results.csv", "w", newline="", encoding="utf-8")
    writer = csv.DictWriter(out_f, fieldnames=fieldnames)
    writer.writeheader()

    # Default TrustPolicy -- tau_L already shown inert to the benign-FP-cluster
    # / confidence_aware_benign mechanism by THRESHOLD_SWEEP_ANALYSIS.md, held
    # at production default here so this sweep isolates the risk-band lever.
    default_policy = TrustPolicy()
    engine = TrustDecisionEngine(policy=default_policy)
    risk_policies = [B3RiskPolicy(confidence_aware_benign=aw, high_confidence=hi, medium_confidence=med)
                      for (_lbl, aw, hi, med) in GRID]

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

        label = (b3_result or {}).get("label")
        confidence = (b3_result or {}).get("confidence")
        available = (b3_result or {}).get("available")
        status = (b3_result or {}).get("status")
        raw = (b3_result or {}).get("p_malicious")

        row = {"sample_id": s.get("sample_id", i), "attack_family": family,
               "is_attacker": is_attacker, "raw_score": raw,
               "b3_label": label, "b3_confidence": confidence,
               "b3_available": available, "b3_status": status}

        for gi, rp in enumerate(risk_policies):
            risk_level = rp.classify(label, confidence) if available else "unavailable"
            b3_variant = dict(b3_result or {})
            b3_variant["risk_level"] = risk_level
            fd = engine.decide(b1_dict, b2_dict, b3_variant)
            row[f"decision_{gi}"] = fd.trust_level.value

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
        "n_samples": len(samples), "grid": GRID, "total_seconds": total_s}, indent=2))


if __name__ == "__main__":
    main()
