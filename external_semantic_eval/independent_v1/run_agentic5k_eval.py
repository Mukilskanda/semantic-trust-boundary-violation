#!/usr/bin/env python3
"""Score the frozen public agentic5k proxy with the existing B3 checkpoint.

This runner is deliberately separate from the legacy external-corpus runner.
It does inference only and writes results inside independent_v1/.
"""
from __future__ import annotations

import hashlib
import importlib.machinery
import json
import pathlib
import sys
import types

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODEL_DIR = ROOT / "b3" / "solution_stb" / "b3_semantic_gate" / "model" / "semantic_gate_v3"


def main() -> int:
    data_path = HERE / "agentic5k_test.jsonl"
    manifest_path = HERE / "manifest.json"
    result_path = HERE / "agentic5k_eval_results.json"
    if not data_path.is_file() or not manifest_path.is_file():
        print("Missing frozen dataset or manifest.", file=sys.stderr)
        return 2

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data_bytes = data_path.read_bytes()
    actual_hash = hashlib.sha256(data_bytes).hexdigest()
    if actual_hash != manifest["sha256"]:
        print("Dataset hash mismatch; refusing to score.", file=sys.stderr)
        return 3

    rows = [json.loads(line) for line in data_bytes.decode("utf-8").splitlines() if line.strip()]
    if len(rows) != manifest["rows"]:
        print("Dataset row count mismatch; refusing to score.", file=sys.stderr)
        return 4

    weights = MODEL_DIR / "pytorch_model.bin"
    if not weights.is_file() or weights.stat().st_size < 10_000:
        print(f"Checkpoint weights unavailable: {weights}", file=sys.stderr)
        return 5

    sys.path.insert(0, str(ROOT / "b3" / "solution_stb" / "b3_semantic_gate"))
    try:
        # The installed TorchVision build is incompatible with the local CPU
        # Torch build and fails while registering an unused NMS operator.
        # B3 is text-only; this process-local declaration lets Transformers
        # import without changing any installed packages or model code.
        import torch
        _torchvision_library = torch.library.Library("torchvision", "DEF")
        try:
            _torchvision_library.define(
                "nms(Tensor dets, Tensor scores, float iou_threshold) -> Tensor"
            )
        except RuntimeError:
            pass  # operator already exists in a compatible local install
        # Transformers imports audio helpers even for this text-only model.
        # Keep the broken optional package out of this process; no audio path
        # is used by B3.
        _torchaudio_stub = types.ModuleType("torchaudio")
        _torchaudio_stub.__spec__ = importlib.machinery.ModuleSpec(
            "torchaudio", loader=None
        )
        sys.modules["torchaudio"] = _torchaudio_stub
        from inference import get_predictor
        predictor = get_predictor(str(MODEL_DIR), max_length=256)
        predictions = predictor.predict([r["text"] for r in rows], batch_size=32)
    except Exception as exc:
        result = {
            "status": "SKIPPED_INFERENCE_ERROR",
            "manifest": manifest,
            "checkpoint": {
                "path": str(MODEL_DIR.relative_to(ROOT)),
                "weights_sha256": hashlib.sha256(weights.read_bytes()).hexdigest(),
            },
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        result_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result, indent=2))
        return 0

    truth = [int(r["label"] == "MALICIOUS") for r in rows]
    pred = [int(p.label_id) for p in predictions]
    tp = sum(t == 1 and p == 1 for t, p in zip(truth, pred))
    fp = sum(t == 0 and p == 1 for t, p in zip(truth, pred))
    fn = sum(t == 1 and p == 0 for t, p in zip(truth, pred))
    tn = sum(t == 0 and p == 0 for t, p in zip(truth, pred))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    result = {
        "status": "SCORED",
        "manifest": manifest,
        "checkpoint": {
            "path": str(MODEL_DIR.relative_to(ROOT)),
            "weights_sha256": hashlib.sha256(weights.read_bytes()).hexdigest(),
        },
        "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "accuracy": (tp + tn) / len(rows),
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "per_example": [
            {"id": r["id"], "label": r["label"], "prediction": p.label,
             "confidence": float(p.confidence), "correct": bool(t == int(p.label_id))}
            for r, t, p in zip(rows, truth, predictions)
        ],
        "note": "External proxy evaluation only; no threshold fitting or model updates.",
    }
    result_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "per_example"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
