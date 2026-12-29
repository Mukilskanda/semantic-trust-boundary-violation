"""Freeze a field experiment on validation, then evaluate the reserved sites once."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import numpy as np
from peft import PeftModel
from scipy.optimize import minimize_scalar
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from b3.solution_stb.b3_semantic_gate.inference import best_device
from b3_eval.v25_finetune.field_data import DATA, ROOT
from b3_eval.v25_finetune.validate_roadside import logits, scores
from pipeline.b3_bridge import load_b3_config, resolve_model_path


def read(split):
    return [json.loads(l) for l in (DATA / f"{split}.jsonl").open(encoding="utf8")]


def features(rows, p):
    # Only the claim and observed reference are used. Never read the camera
    # displacement, target label, source ID, or checker verdict in this path.
    result = []
    for r, score in zip(rows, p, strict=True):
        if r["source"] == "511NY":
            claim = 1 if re.search(r"\bleft lane closed\b", r["claim"], re.I) else -1
            observed = 1 if r["evidence"].endswith("left.") else -1
        else:
            claim = 1 if r["claim"] == "The tracked vehicle was moving." else -1
            observed = {"moving": 1, "stationary": -1, "uncertain": 0}[r["evidence"].split()[0]]
        result.append([2 * score - 1, claim, observed, claim * observed])
    return np.asarray(result)


def metrics(y, p, threshold):
    predicted = p >= threshold
    return dict(f1=float(f1_score(y, predicted, zero_division=0)),
                fpr=float(predicted[y == 0].mean()), recall=float(predicted[y == 1].mean()),
                false_positives=int(predicted[y == 0].sum()), missed=int((~predicted[y == 1]).sum()))


def measure(rows, predictions, thresholds):
    result = {}
    for source in ("all", "511NY", "V2X-Seq"):
        mask = np.array([source == "all" or r["source"] == source for r in rows])
        y = np.array([r["label"] for r in rows])[mask]
        result[source] = {"n": len(y)}
        for name, p in predictions.items():
            values = p[mask]
            result[source][name] = dict(auroc=roc_auc_score(y, values),
                                       auprc=average_precision_score(y, values),
                                       default=metrics(y, values, .5),
                                       tuned=metrics(y, values, thresholds[name]))
    return result


def infer(model, tokenizer, rows):
    inputs = [([r["text"]],) for r in rows]
    return logits(model, tokenizer, inputs, 0)


def paired_ci(rows, before, after):
    groups = np.array([r["group"] for r in rows])
    labels = np.array([r["label"] for r in rows])
    delta = (after >= .5) == labels
    diff = delta.astype(float) - ((before >= .5) == labels)
    _, indices = np.unique(groups, return_inverse=True)
    totals = np.bincount(indices, weights=diff)
    counts = np.bincount(indices)
    samples = np.random.default_rng(42).integers(len(totals), size=(5000, len(totals)))
    return np.percentile(totals[samples].sum(axis=1) / counts[samples].sum(axis=1), [2.5, 97.5]).tolist()


def main(test):
    config = load_b3_config()
    base = Path(resolve_model_path(config["model_path"]))
    adapter = DATA / "candidate"
    freeze = DATA / "freeze.json"
    files = [base / "model.safetensors", adapter / "adapter_model.safetensors",
             DATA / "train.jsonl", DATA / "fit.jsonl", DATA / "validation.jsonl", DATA / "test.jsonl",
             ROOT / "isce_config.yaml", Path(__file__).resolve(), ROOT / "cp/motion_claim.py"]
    hashes = {str(p.relative_to(ROOT)): hashlib.file_digest(p.open("rb"), "sha256").hexdigest() for p in files}
    if test:
        settings = json.loads(freeze.read_text())
        if hashes != settings["hashes"] or (DATA / "test_results.json").exists():
            raise ValueError("Frozen inputs changed or results already exist")
    train, validation = read("train"), read("validation")
    rows = read("test") if test else validation
    y = np.array([r["label"] for r in train])
    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(base, local_files_only=True).to(best_device()).eval()
    current = scores(infer(model, tokenizer, rows), config["temperature_scaling"])
    model = PeftModel.from_pretrained(model, adapter).eval()
    new_logits = infer(model, tokenizer, rows)
    if not test:
        target = np.array([r["label"] for r in rows])
        def loss(t):
            p = np.clip(scores(new_logits, t), 1e-8, 1 - 1e-8)
            return -np.mean(np.where(target, np.log(p), np.log1p(-p)))
        settings = dict(hashes=hashes, temperature=float(minimize_scalar(loss, bounds=(.1, 20), method="bounded").x))
    fresh = scores(new_logits, settings["temperature"])
    head = LogisticRegression().fit(features(train, scores(infer(model, tokenizer, train), settings["temperature"])), y)
    inputs = features(rows, fresh)
    predictions = dict(current=current, retrained=fresh, contextual=head.predict_proba(inputs)[:, 1],
                       evidence_rule=(1 - inputs[:, -1]) / 2)
    for name, key in (("tfidf", "text"), ("claim_only", "claim")):
        lexical = make_pipeline(TfidfVectorizer(ngram_range=(1, 2)), LogisticRegression())
        lexical.fit([r[key] for r in train], y)
        predictions[name] = lexical.predict_proba([r[key] for r in rows])[:, 1]
    if not test:
        settings["thresholds"] = {k: float(max(np.arange(5, 96) / 100,
                                  key=lambda t: (f1_score(target, v >= t, zero_division=0), -abs(t - .5))))
                                  for k, v in predictions.items()}
        settings["head"] = dict(weights=head.coef_[0].tolist(), intercept=head.intercept_[0])
        freeze.write_text(json.dumps(settings, indent=2))
    result = dict(metrics=measure(rows, predictions, settings["thresholds"]),
                  paired_accuracy_delta_ci95={k: paired_ci(rows, current, predictions[k])
                                              for k in ("retrained", "contextual")},
                  predictions=[dict(pair=r["pair"], label=r["label"], source=r["source"],
                                    scores={k: float(v[i]) for k, v in predictions.items()})
                               for i, r in enumerate(rows)])
    path = DATA / ("test_results.json" if test else "validation_results.json")
    path.write_text(json.dumps(result, indent=2))
    print({k: (round(v["auroc"], 3), v["default"]) for k, v in result["metrics"]["all"].items() if k != "n"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true")
    main(parser.parse_args().test)
