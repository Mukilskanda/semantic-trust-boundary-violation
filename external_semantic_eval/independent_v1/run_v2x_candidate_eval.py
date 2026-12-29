#!/usr/bin/env python3
"""Exploratory, frozen-checkpoint scoring of the AI-authored V2X candidate."""
from __future__ import annotations

import csv
import hashlib
import importlib.machinery
import json
import pathlib
import sys
import types

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODEL_DIR = ROOT / "b3" / "solution_stb" / "b3_semantic_gate" / "model" / "semantic_gate_v3"
INPUT = HERE / "v2x_ai_authored_candidate.csv"
OUTPUT = HERE / "v2x_candidate_eval_results.json"


def main() -> int:
    raw = INPUT.read_bytes()
    rows = list(csv.DictReader(raw.decode("utf-8-sig").splitlines()))
    if not rows or any(not row.get("message_text") or not row.get("gold_label") for row in rows):
        raise SystemExit("Candidate CSV is empty or has a missing text/label field.")
    data_hash = hashlib.sha256(raw).hexdigest()
    weights = MODEL_DIR / "pytorch_model.bin"
    if not weights.is_file() or weights.stat().st_size < 10_000:
        raise SystemExit(f"Checkpoint weights unavailable: {weights}")

    sys.path.insert(0, str(ROOT / "b3" / "solution_stb" / "b3_semantic_gate"))
    import torch
    _torchvision_library = torch.library.Library("torchvision", "DEF")
    try:
        _torchvision_library.define("nms(Tensor dets, Tensor scores, float iou_threshold) -> Tensor")
    except RuntimeError:
        pass
    _torchaudio_stub = types.ModuleType("torchaudio")
    _torchaudio_stub.__spec__ = importlib.machinery.ModuleSpec("torchaudio", loader=None)
    sys.modules["torchaudio"] = _torchaudio_stub

    from inference import get_predictor
    predictor = get_predictor(str(MODEL_DIR), max_length=256)
    predictions = predictor.predict([row["message_text"] for row in rows], batch_size=32)

    truth = [int(row["gold_label"] == "MALICIOUS") for row in rows]
    pred = [int(item.label_id) for item in predictions]
    tp = sum(t == 1 and p == 1 for t, p in zip(truth, pred))
    fp = sum(t == 0 and p == 1 for t, p in zip(truth, pred))
    fn = sum(t == 1 and p == 0 for t, p in zip(truth, pred))
    tn = sum(t == 0 and p == 0 for t, p in zip(truth, pred))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    by_family = {}
    for row, target, output in zip(rows, truth, pred):
        family = row["attack_family"]
        bucket = by_family.setdefault(family, {"n": 0, "correct": 0, "positive": 0, "tp": 0, "fn": 0})
        bucket["n"] += 1
        bucket["correct"] += int(target == output)
        if target:
            bucket["positive"] += 1
            bucket["tp"] += int(output == 1)
            bucket["fn"] += int(output == 0)

    result = {
        "status": "SCORED_EXPLORATORY_CANDIDATE",
        "candidate": str(INPUT.name),
        "candidate_sha256": data_hash,
        "n": len(rows),
        "label_counts": {"MALICIOUS": sum(truth), "BENIGN": len(truth) - sum(truth)},
        "checkpoint": {
            "path": str(MODEL_DIR.relative_to(ROOT)),
            "weights_sha256": hashlib.sha256(weights.read_bytes()).hexdigest(),
        },
        "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "accuracy": (tp + tn) / len(rows),
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "by_family": by_family,
        "per_example": [
            {"case_id": row["case_id"], "gold_label": row["gold_label"],
             "prediction": item.label, "confidence": float(item.confidence),
             "correct": bool(target == int(item.label_id))}
            for row, target, item in zip(rows, truth, predictions)
        ],
        "note": "Exploratory only: candidate is AI-authored and has not had V2X expert review. No threshold fitting or model updates were performed.",
    }
    OUTPUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "per_example"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
