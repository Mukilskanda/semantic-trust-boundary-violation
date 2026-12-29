"""Calibrate a candidate and compare paired B3 and end-to-end decisions."""

import argparse
import json
from collections import Counter

import numpy as np
import torch
from peft import PeftModel
from scipy.optimize import minimize_scalar
from scipy.special import expit
from sklearn.metrics import average_precision_score, roc_auc_score
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from b3.solution_stb.b3_semantic_gate.inference import _generate_tta_variants, best_device
from b3_eval.v25_finetune.train_roadside import DATA, cases
from pipeline.b3_bridge import B3RiskPolicy, load_b3_config, resolve_model_path
from pipeline.orchestrator import ISCEPipeline


def inputs(split):
    rows = []
    for target, args, label in cases(split):
        pipe = ISCEPipeline(enable_b3=False)
        result = pipe.run([target.copy()], **args)
        from cp.claim_check import roadside_context
        from pipeline.synthesizer import TemplateStyle, synthesize_message
        prefix = roadside_context(result["fusion"]["details"]["claim_check"][1], target["event"])
        texts = [synthesize_message([target], {}, template=style)["text"] for style in TemplateStyle]
        rows.append((label, texts, [prefix + "\n" + t for t in texts], result))
    return rows


@torch.inference_mode()
def logits(model, tokenizer, rows, index):
    groups = [[sorted(_generate_tta_variants(t)) for t in row[index]] for row in rows]
    flattened = [t for group in groups for variants in group for t in variants]
    unique = list(dict.fromkeys(flattened))
    values = {}
    for offset in range(0, len(unique), 16):
        batch = unique[offset:offset + 16]
        enc = tokenizer(batch, padding=True, truncation=True, max_length=256, return_tensors="pt")
        out = model(**enc.to(model.device)).logits
        values.update(zip(batch, (out[:, 1] - out[:, 0]).cpu().tolist()))
    return [[np.array([values[t] for t in variants]) for variants in group] for group in groups]


def scores(groups, temperature):
    return np.array([np.mean([expit(v / temperature).mean() for v in group]) for group in groups])


def decision(row, p):
    result = row[3]
    label = "MALICIOUS" if p >= 0.5 else "BENIGN"
    confidence = max(p, 1 - p)
    policy = B3RiskPolicy.from_config(load_b3_config())
    b3 = dict(available=True, label=label, confidence=confidence,
              p_malicious=float(p), risk_level=policy.classify(label, confidence))
    return ISCEPipeline(enable_b3=False).trust_engine.decide(
        result["b1"], result["b2"], b3, claim_check=result["fusion"]["details"]["claim_check"]
    ).trust_level.value


def evaluate(rows, probs):
    labels = np.array([r[0] for r in rows])
    decisions = [decision(r, p) for r, p in zip(rows, probs)]
    return dict(auroc=roc_auc_score(labels, probs), auprc=average_precision_score(labels, probs),
                benign_alerts=int(sum(probs[labels == 0] >= 0.5)),
                missed_attacks=int(sum(probs[labels == 1] < 0.5)),
                benign_decisions=dict(Counter(d for d, label in zip(decisions, labels) if not label)),
                attack_decisions=dict(Counter(d for d, label in zip(decisions, labels) if label)),
                decisions=decisions, scores=probs.tolist())


def main(name):
    config = load_b3_config()
    base = resolve_model_path(config["model_path"])
    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(base, local_files_only=True).to(best_device()).eval()
    cal, val = inputs("calibration"), inputs("validation")
    original = scores(logits(model, tokenizer, val, 1), config["temperature_scaling"])
    untrained = scores(logits(model, tokenizer, val, 2), config["temperature_scaling"])
    adapter = PeftModel.from_pretrained(model, DATA / name).eval()
    cal_logits = logits(adapter, tokenizer, cal, 2)
    labels = np.array([r[0] for r in cal])
    def loss(t):
        p = np.clip(scores(cal_logits, t), 1e-9, 1 - 1e-9)
        return -np.mean(np.where(labels, np.log(p), np.log1p(-p)))
    t = float(minimize_scalar(loss, bounds=(0.1, 20), method="bounded").x)
    fresh = scores(logits(adapter, tokenizer, val, 2), t)
    report = dict(temperature=t, calibration_nll=loss(t), unscaled_nll=loss(1),
                  original=evaluate(val, original), context_only=evaluate(val, untrained),
                  trained=evaluate(val, fresh))
    report["lost_b3_attacks"] = int(sum(r[0] and a >= 0.5 and b < 0.5 for r, a, b in zip(val, original, fresh)))
    report["lost_pipeline_attacks"] = sum(r[0] and a != "ACCEPT" and b == "ACCEPT"
                                           for r, a, b in zip(val, report["original"]["decisions"],
                                                              report["trained"]["decisions"]))
    (DATA / name / "validation.json").write_text(json.dumps(report, indent=2))
    for key, value in report.items():
        print(key, {k: v for k, v in value.items() if k not in ("scores", "decisions")}
              if isinstance(value, dict) else value)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    main(parser.parse_args().name)
