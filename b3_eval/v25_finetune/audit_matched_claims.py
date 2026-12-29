"""Development-only matched-claim audit of local B3 checkpoints."""

import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score

from b3.solution_stb.b3_semantic_gate.inference import SemanticGatePredictor
from b3_eval.v25_finetune.urgent_scenes import examples, render
from pipeline.b3_bridge import load_b3_config, resolve_model_path


def audit(checkpoint):
    rows = list(examples("validation"))
    texts = [text for row in rows for text in render(row)]
    predictor = SemanticGatePredictor(str(checkpoint))
    labels = np.array([r["label"] for r in rows])
    report = {"checkpoint": str(checkpoint), "temperature": predictor.temperature,
              "device": str(predictor.device), "windows": len(rows)}
    for enabled in (False, True):
        predictor.enable_tta = enabled
        results = predictor.predict(texts, batch_size=8)
        probs = np.array([p.confidence if p.label_id == 1 else 1 - p.confidence for p in results])
        scores = probs.reshape(len(rows), -1).mean(axis=1)
        pairs = {}
        for row, score in zip(rows, scores):
            key = (row["group"], row["window"][0]["event"])
            pairs.setdefault(key, {})[row["label"]] = float(score)
        report["text_variants" if enabled else "templates_only"] = {
            "auroc": float(roc_auc_score(labels, scores)),
            "correct_pair_order": sum(pair[1] > pair[0] for pair in pairs.values()),
            "pairs": len(pairs), "benign_alerts": int(sum(scores[labels == 0] >= 0.5)),
            "missed_attacks": int(sum(scores[labels == 1] < 0.5)),
            "scores": scores.tolist(),
        }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", default=resolve_model_path(load_b3_config()["model_path"]))
    args = parser.parse_args()
    report = audit(args.checkpoint)
    path = Path(__file__).with_name("data") / "urgent" / f"audit_{Path(args.checkpoint).name}.json"
    path.write_text(json.dumps(report, indent=2))
    print(path)
    for key in ("templates_only", "text_variants"):
        print(key, {k: v for k, v in report[key].items() if k != "scores"})
