"""Score a public prompt-injection guard on v2.5b, using the raw message text and its default threshold.

    python papers/revision/guard_baseline.py protectai/deberta-v3-base-prompt-injection-v2 \
        --revision 90c9989b1a342275dd0d1a95aad283c04e075671

The guard detects prompt injection, not false traffic claims, and was not trained on this task.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import confusion_matrix, roc_auc_score
from transformers import AutoModelForSequenceClassification, AutoTokenizer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from b3.solution_stb.b3_semantic_gate.inference import best_device


def guard_scores(name, revision, texts):
    """Injection probability of each text."""
    device = best_device()
    tokenizer = AutoTokenizer.from_pretrained(name, revision=revision)
    model = AutoModelForSequenceClassification.from_pretrained(name, revision=revision).to(device).eval()
    attack = next(i for i, label in model.config.id2label.items() if label.upper() == "INJECTION")
    order, scores = sorted(range(len(texts)), key=lambda i: len(texts[i])), np.zeros(len(texts))
    with torch.inference_mode():
        for start in range(0, len(order), 32):
            batch = order[start:start + 32]
            inputs = tokenizer([texts[i] for i in batch], padding=True, truncation=True,
                               max_length=512, return_tensors="pt").to(device)
            scores[batch] = model(**inputs).logits.softmax(-1)[:, int(attack)].float().cpu().numpy()
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("model", help="Hugging Face name or local folder")
    parser.add_argument("--revision")
    args = parser.parse_args()
    rows = [json.loads(line) for line in
            (ROOT / "data/stbv_bench/v25b/stbv_bench_v25b.jsonl").read_text(encoding="utf-8").splitlines()]
    scores = guard_scores(args.model, args.revision, [row["text"] for row in rows])
    truth = np.array([int(row["label"]) for row in rows])
    tn, fp, fn, tp = confusion_matrix(truth, scores >= 0.5).ravel().tolist()
    print(json.dumps({"model": args.model, "revision": args.revision, "device": str(best_device()), "n": len(rows),
                      "accuracy": (tp + tn) / len(rows), "precision": tp / (tp + fp) if tp + fp else 0.0,
                      "recall": tp / (tp + fn), "f1": 2 * tp / (2 * tp + fp + fn), "fpr": fp / (fp + tn),
                      "auc": roc_auc_score(truth, scores)}, indent=2))


if __name__ == "__main__":
    main()
