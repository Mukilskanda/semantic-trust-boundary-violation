"""Score ITE-Bench or STBV-Bench v2.5b through the real pipeline with a named B3 configuration.

Create the inputs first (both are deterministic and stay out of Git):
    python ite_bench/build_ite_bench.py
    python benchmark/stbv_bench_v25b.py --benign 5000 --malicious 6200

Example:
    python papers/revision/run_benchmarks.py ite out.csv --checkpoint semantic_gate_v3_mixed_lora_hardmine_merged

The first pass records the texts B3 needs. The unique texts are scored in batches, and the
second pass makes the decisions from those scores. B3 uses any available accelerator.
"""
import argparse
import copy
import csv
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from b1_scsv.scsv import SCSV
from b3.solution_stb.b3_semantic_gate import inference
from pipeline import b3_bridge
from pipeline.orchestrator import ISCEPipeline
from trust_engine.models import SemanticRisk
from trust_engine.policy import TrustPolicy

# Every sample gets a fresh pipeline, which re-reads the configuration. The C parser is much faster.
yaml.SafeLoader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

INPUTS = {"ite": ROOT / "ite_bench/data/ite_bench.jsonl",
          "v25b": ROOT / "data/stbv_bench/v25b/stbv_bench_v25b.jsonl"}
EXPECTED = {"ite": 9900, "v25b": 10098}
FIELDS = ["sample_id", "layer", "attack_family", "is_attacker", "upstream", "b3_only", "full",
          "label", "p_malicious", "upstream_score", "upstream_confidence"]


def v25b_message(index, text):
    """The carrier message used by the archived v2.5b study."""
    station = 30000 + index
    return {"header": {"station_id": station, "message_id": 1},
            "cam": {"generation_delta_time": 1000 + index, "cam_parameters": {
                "basic_container": {"station_type": 5, "reference_position": {
                    "latitude": 485512345, "longitude": 96123456}},
                "high_frequency_container": {"basic_vehicle_container_high_frequency": {
                    "speed": 1200, "heading": 900, "yaw_rate": 0, "steering_wheel_angle": 0,
                    "lateral_acceleration": 0, "longitudinal_acceleration": 0}}}},
            "certificate_id": f"CERT_5_{station}", "cert_id": f"CERT_5_{station}",
            "local_perception": {"camera": "CLEAR", "radar": "CLEAR", "lidar": "CLEAR"},
            "scene_context": {"peer_reports": [text], "rsu_messages": []}}


def load(name):
    rows = [json.loads(line) for line in INPUTS[name].read_text(encoding="utf-8").splitlines()]
    if len(rows) != EXPECTED[name]:
        raise SystemExit(f"{INPUTS[name]} has {len(rows)} rows, expected {EXPECTED[name]}. Regenerate it.")
    for index, row in enumerate(rows):
        yield {"sample_id": row["sample_id"], "layer": row.get("layer", "B3"),
               "attack_family": row["attack_family"],
               "is_attacker": bool(row.get("is_attacker", row.get("label"))),
               "messages": row.get("messages") or [v25b_message(index, row["text"])]}


def predictor_for(checkpoint, temperature, aware):
    config = yaml.safe_load((ROOT / "isce_config.yaml").read_text(encoding="utf-8"))
    gate = config["b3_semantic_gate"]
    if checkpoint:
        gate["model_path"] = f"b3/solution_stb/b3_semantic_gate/model/{checkpoint}"
    if aware is not None:
        gate["confidence_aware_benign"] = aware == "true"
    path = Path(tempfile.mkdtemp()) / "isce_config.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    b3_bridge._DEFAULT_CONFIG_PATH = path
    ISCEPipeline(scsv=SCSV(), enable_b3=True)
    if b3_bridge._CLASSIFIER_INSTANCE.error_status:
        raise SystemExit(f"B3 did not load: {b3_bridge._CLASSIFIER_INSTANCE.error_status}")
    predictor, = inference._PREDICTOR_CACHE.values()
    if temperature:
        predictor.temperature = temperature
    settings = {"checkpoint": Path(predictor.model_path).name, "temperature": predictor.temperature,
                "confidence_aware_benign": gate["confidence_aware_benign"], "device": str(predictor.device)}
    return predictor, settings


def decide(sample):
    pipeline = ISCEPipeline(scsv=SCSV(), enable_mbd=True, enable_cp=True, enable_b3=True)
    for message in copy.deepcopy(sample["messages"]):
        result = pipeline.run([message], context="urban")
    semantic = result["b3"] or {}
    risk = TrustPolicy().classify_semantic_risk(semantic)
    if result["b1"].get("fatal") or risk == SemanticRisk.HIGH:
        b3_only = "REJECT"
    else:
        b3_only = "CAUTION" if risk in (SemanticRisk.MEDIUM, SemanticRisk.LOW) else "ACCEPT"
    return {**{k: sample[k] for k in FIELDS[:4]}, "b3_only": b3_only, "full": result["decision"],
            "upstream": result["fusion"]["details"].get("upstream_level", "REJECT"),
            "label": semantic.get("label"), "p_malicious": semantic.get("p_malicious"),
            "upstream_score": result["b2"]["validation_score"],
            "upstream_confidence": result["b2"]["confidence_calibration"]}


def run_in_batches(predictor, work, batch_size=32):
    """Run work() twice: once to collect the texts B3 needs, once with their batched scores."""
    score, scores, needed = predictor._predict_probs, {}, {}

    def record(texts, batch_size=32):
        needed.update(dict.fromkeys(texts))
        return [np.array([0.5, 0.5])] * len(texts)

    predictor._predict_probs = record
    work()
    texts = sorted(needed, key=len)
    for start in range(0, len(texts), batch_size):
        batch = texts[start:start + batch_size]
        scores.update(zip(batch, score(batch, batch_size)))
        if start // batch_size % 500 == 0:
            print(f"{start}/{len(texts)} texts", flush=True)
    predictor.cache_clear()
    predictor._predict_probs = lambda texts, batch_size=32: [scores[t] for t in texts]
    try:
        return work()
    finally:
        predictor._predict_probs = score


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("benchmark", choices=INPUTS)
    parser.add_argument("output", type=Path)
    parser.add_argument("--checkpoint")
    parser.add_argument("--temperature", type=float)
    parser.add_argument("--confidence-aware-benign", choices=["true", "false"])
    parser.add_argument("--stride", type=int, default=1, help="score every Nth message as a quick check")
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args()

    samples = list(load(args.benchmark))[::args.stride]
    predictor, settings = predictor_for(args.checkpoint, args.temperature, args.confidence_aware_benign)
    print(settings, flush=True)
    decisions = run_in_batches(predictor, lambda: [decide(sample) for sample in samples], args.batch_size)

    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        writer.writerows(decisions)
    args.output.with_suffix(".json").write_text(json.dumps(
        {"benchmark": args.benchmark, "samples": len(samples), "stride": args.stride, **settings}, indent=2) + "\n")
    print(f"wrote {len(samples)} decisions to {args.output}")


if __name__ == "__main__":
    main()
