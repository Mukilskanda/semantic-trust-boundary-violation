#!/usr/bin/env python3
"""
b3_eval/v25_finetune/rerun_adaptive_attack_hardmine.py
=========================================================
Reruns the SAME adaptive-attack protocol (adaptive_attack/run_adaptive_attack.py:
9 deterministic mutation strategies, seed selection from external-corpus items the
CURRENT checkpoint detects correctly, adopt lowest-confidence candidate each round,
stop on evasion or after 10 rounds) against the FINAL, hard-mined production
checkpoint (semantic_gate_v3_mixed_lora_hardmine_merged) -- the same checkpoint used
for every other headline result in the paper.

This follows the exact established pattern from rerun_adaptive_attack_mixed.py and
rerun_external_and_cp_mixed.py (monkeypatch checkpoint_status(), call the unmodified
module main(), copy outputs to checkpoint-specific filenames). No production script
is permanently modified. No checkpoint is retrained or altered.

Two sub-steps, because seed selection for the adaptive attack depends on which
external-corpus items the CURRENT checkpoint detects correctly (per
run_adaptive_attack.py's load_seeds(), which reads
external_semantic_eval/external_eval_results.json):

  1. Rerun external_semantic_eval/evaluate_external.py against the hardmine
     checkpoint -> external_eval_results__hardmine.json (this determines the
     seed pool, exactly as the "mixed" 51-seed rerun did for its own checkpoint).
  2. Temporarily point the real external_eval_results.json at the hardmine
     result (backed up first, restored after), then run
     adaptive_attack/run_adaptive_attack.py against the hardmine checkpoint.

Output: b3_eval/v25_finetune/results/paper_reruns/adaptive_attack_results__hardmine.json
        b3_eval/v25_finetune/results/paper_reruns/external_eval_results__hardmine.json
"""
from __future__ import annotations
import importlib, pathlib, shutil, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

HARDMINE_DIR = ROOT / "b3" / "solution_stb" / "b3_semantic_gate" / "model" / "semantic_gate_v3_mixed_lora_hardmine_merged"
OUT_DIR = pathlib.Path(__file__).resolve().parent / "results" / "paper_reruns"
OUT_DIR.mkdir(parents=True, exist_ok=True)

REAL_EXTERNAL_RESULTS = ROOT / "external_semantic_eval" / "external_eval_results.json"
BACKUP_EXTERNAL_RESULTS = OUT_DIR / "external_eval_results__mixed_BACKUP_before_hardmine.json"


def checkpoint_status_for(model_dir: pathlib.Path):
    import hashlib
    binp = model_dir / "pytorch_model.bin"
    safep = model_dir / "model.safetensors"
    present = safep if safep.exists() else binp
    if not present.exists():
        return {"ok": False, "reason": f"no weight file under {model_dir}"}, model_dir
    return {"ok": True, "size_bytes": present.stat().st_size,
            "sha256_16": __import__("hashlib").sha256(present.read_bytes()).hexdigest()[:16]}, model_dir


def run_external_eval():
    sys.path.insert(0, str(ROOT / "external_semantic_eval"))
    sys.path.insert(0, str(ROOT / "b3" / "solution_stb" / "b3_semantic_gate"))
    if "evaluate_external" in sys.modules:
        del sys.modules["evaluate_external"]
    mod = importlib.import_module("evaluate_external")
    mod.checkpoint_status = lambda: checkpoint_status_for(HARDMINE_DIR)
    print(f"\n[external_semantic_eval] checkpoint=hardmine model_dir={HARDMINE_DIR}")
    rc = mod.main()
    dst = OUT_DIR / "external_eval_results__hardmine.json"
    if REAL_EXTERNAL_RESULTS.exists():
        shutil.copy(REAL_EXTERNAL_RESULTS, dst)
        print(f"  -> {dst}")
    return rc


def run_adaptive_attack():
    sys.path.insert(0, str(ROOT / "adaptive_attack"))
    if "run_adaptive_attack" in sys.modules:
        del sys.modules["run_adaptive_attack"]
    mod = importlib.import_module("run_adaptive_attack")
    mod.checkpoint_status = lambda: checkpoint_status_for(HARDMINE_DIR)
    print(f"\n[adaptive_attack] checkpoint=hardmine model_dir={HARDMINE_DIR}")
    mod.main()
    src = ROOT / "adaptive_attack" / "results" / "adaptive_attack_results.json"
    dst = OUT_DIR / "adaptive_attack_results__hardmine.json"
    if src.exists():
        shutil.copy(src, dst)
        print(f"  -> {dst}")


def main():
    # Back up the current (mixed-checkpoint) external_eval_results.json so it can
    # be restored byte-for-byte after this run -- it is a committed artifact for
    # the paper's existing tab:external_eval and must not end up permanently
    # reflecting the hardmine checkpoint by accident.
    if REAL_EXTERNAL_RESULTS.exists() and not BACKUP_EXTERNAL_RESULTS.exists():
        shutil.copy(REAL_EXTERNAL_RESULTS, BACKUP_EXTERNAL_RESULTS)
        print(f"[backup] {REAL_EXTERNAL_RESULTS} -> {BACKUP_EXTERNAL_RESULTS}")

    try:
        run_external_eval()   # writes REAL_EXTERNAL_RESULTS in-place, hardmine detections
        run_adaptive_attack()  # load_seeds() reads REAL_EXTERNAL_RESULTS -> hardmine seed pool
    finally:
        if BACKUP_EXTERNAL_RESULTS.exists():
            shutil.copy(BACKUP_EXTERNAL_RESULTS, REAL_EXTERNAL_RESULTS)
            print(f"[restore] {BACKUP_EXTERNAL_RESULTS} -> {REAL_EXTERNAL_RESULTS} (mixed-checkpoint result preserved)")

    print("\nDone. Outputs in", OUT_DIR)


if __name__ == "__main__":
    main()
