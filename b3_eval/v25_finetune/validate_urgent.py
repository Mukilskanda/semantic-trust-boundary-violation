"""Compare the mixed model and urgent adapter on paired development windows."""

import json
from pathlib import Path

import numpy as np
import torch
from peft import PeftModel
from scipy.optimize import minimize_scalar
from scipy.special import expit
from sklearn.metrics import average_precision_score, roc_auc_score
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from b3.solution_stb.b3_semantic_gate.inference import _generate_tta_variants, best_device
from b3_eval.v25_finetune.urgent_scenes import render
from pipeline.orchestrator import ISCEPipeline
from pipeline.b3_bridge import B3RiskPolicy, load_b3_config
from trust_engine.decision_engine import TrustDecisionEngine
from trust_engine.dempster_shafer import MassFunction, combine


DATA = Path(__file__).with_name("data") / "urgent"
BASE = Path(__file__).resolve().parents[2] / "b3/solution_stb/b3_semantic_gate/model/semantic_gate_v3_mixed_lora_merged"


def load(split):
    return [json.loads(line) for line in (DATA / f"{split}_windows.jsonl").read_text().splitlines()]


@torch.inference_mode()
def logits(model, tokenizer, rows):
    # Preserve the two averaging stages used by the deployed predictor.
    groups = [[sorted(_generate_tta_variants(text)) for text in render(row)] for row in rows]
    texts = [text for group in groups for variants in group for text in variants]
    values = []
    for i in range(0, len(texts), 8):
        inputs = tokenizer(texts[i:i+8], padding=True, truncation=True, max_length=256, return_tensors="pt")
        out = model(**inputs.to(model.device)).logits
        values.extend((out[:, 1] - out[:, 0]).cpu().tolist())
    stream = iter(values)
    return [[np.array([next(stream) for _ in variants]) for variants in group] for group in groups]


def probabilities(groups, temperature):
    return np.array([np.mean([expit(values / temperature).mean() for values in group]) for group in groups])


def metrics(labels, predicted):
    tp = int(np.sum(predicted & labels))
    fp = int(np.sum(predicted & ~labels))
    fn = int(np.sum(~predicted & labels))
    return {"tp": tp, "fp": fp, "fn": fn, "f1": 2 * tp / (2 * tp + fp + fn),
            "fpr": fp / int(np.sum(~labels))}


def compare(rows, scores, threshold):
    predictions = []
    levels = []
    conflicts = []
    policy = B3RiskPolicy.from_config(load_b3_config())
    engine = TrustDecisionEngine()
    for row, probability in zip(rows, scores):
        # Each counterfactual is an independent scene, with no prior sender state.
        upstream = ISCEPipeline(enable_b3=False).run(row["window"], context="urban")
        b1, mbd = upstream["b1"], upstream["mbd"]
        semantic = probability >= threshold
        raw = [1 - b1["score"], mbd["anomaly_score"], probability]
        votes = [raw[0] > 0.30, raw[1] > 0.30, semantic]
        floor = upstream["decision"] != "ACCEPT"
        mass = MassFunction(**upstream["fusion"]["details"]["ds_crypto_mass"])
        label = "MALICIOUS" if semantic else "BENIGN"
        confidence = max(probability, 1 - probability)
        result = engine.decide(b1, upstream["b2"], {
            "available": True, "label": label, "confidence": confidence,
            "risk_level": policy.classify(label, confidence),
            "p_malicious": probability,
        })
        levels.append(result.trust_level.value)
        b3 = MassFunction.from_score_confidence(float(probability < 0.5), min(0.98, confidence))
        fused = combine(mass, b3)
        conflict = mass.conflict_with(b3)
        conflicts.append(float(conflict))
        # Dempster normalizes the non-conflicting terms. Both sources reserve ignorance.
        dempster = (fused.m_A + 0.5 * mass.m_theta * b3.m_theta) / (1 - conflict)
        predictions.append({
            "upstream": floor, "b3": semantic, "max_rank": floor or semantic,
            "majority": sum(votes) >= 2, "weighted_sum": np.mean(raw) >= 0.5,
            "dempster": floor or semantic or dempster < 0.70,
            "yager": result.trust_level.value != "ACCEPT",
        })
    labels = np.array([r["label"] for r in rows], dtype=bool)
    summary = {key: metrics(labels, np.array([r[key] for r in predictions])) for key in predictions[0]}
    summary["conflict_K"] = {
        "per_window": conflicts,
        "mean_benign": float(np.mean(np.array(conflicts)[~labels])),
        "mean_attack": float(np.mean(np.array(conflicts)[labels])),
    }
    summary["decisions"] = {
        name: {level: int(sum(l == level and y == flag for l, y in zip(levels, labels)))
               for level in ("ACCEPT", "CAUTION", "REJECT")}
        for name, flag in (("benign", False), ("attack", True))
    }
    return summary


def evaluate(model, tokenizer):
    cal, val = load("calibration"), load("validation")
    grouped = logits(model, tokenizer, cal)
    y = np.array([r["label"] for r in cal], dtype=bool)

    def loss(t):
        p = np.clip(probabilities(grouped, t), 1e-9, 1 - 1e-9)
        return -np.mean(np.where(y, np.log(p), np.log1p(-p)))

    temp = float(minimize_scalar(loss, bounds=(0.2, 10), method="bounded").x)
    cal_scores = probabilities(grouped, temp)
    thresholds = np.arange(10, 91, 5) / 100
    threshold = float(max(thresholds, key=lambda t: (metrics(y, cal_scores >= t)["f1"], -abs(t - 0.5))))
    val_logits = logits(model, tokenizer, val)
    scores = probabilities(val_logits, temp)
    labels = [r["label"] for r in val]
    return {"temperature": temp, "threshold": threshold, "calibration_nll": loss(temp),
            "auroc": roc_auc_score(labels, scores), "auprc": average_precision_score(labels, scores),
            "default": compare(val, probabilities(val_logits, load_b3_config()["temperature_scaling"]), 0.5),
            "tuned": compare(val, scores, threshold), "probabilities": scores.tolist()}


def main():
    tokenizer = AutoTokenizer.from_pretrained(BASE, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(BASE, local_files_only=True).to(best_device()).eval()
    results = {"mixed": evaluate(model, tokenizer)}
    candidate = DATA / "candidate"
    if (candidate / "adapter_model.safetensors").exists():
        adapted = PeftModel.from_pretrained(model, candidate).eval()
        results["urgent"] = evaluate(adapted, tokenizer)
    output = DATA / "validation_results_with_conflict.json"
    output.write_text(json.dumps(results, indent=2))
    print(output)


if __name__ == "__main__":
    main()
