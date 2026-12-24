"""
b3_eval/v25_finetune/scratch_nontemplated_probe_eval.py
==========================================================
SCRATCH / read-only evaluation script. Does NOT modify any production file.

Purpose: evaluate B3 DIRECTLY (SemanticGatePredictor.predict(), raw text in,
no CAM/DENM synthesizer, no B1/MBD/CP/fusion) on a small, independently
written, non-template-bank probe set
(b3_eval/v25_finetune/nontemplated_probe_v1.jsonl, n=50: 25 attack / 25
benign, drafted this session -- NOT sampled from STBV-Bench's template
generator). This directly addresses the concern that both training and
STBV-Bench evaluation data come from the same synthetic generator family.

IMPORTANT DISCLOSURE: this probe set was authored by an AI assistant in
this session, not by a human domain expert, and has not yet been reviewed
or approved by the paper's authors. It should be described in the paper
(if used) as "independently, non-template-authored" -- NOT as
"hand-authored by the authors" -- unless a human author reviews/edits it
first. See the probe file's header notes.
"""
from __future__ import annotations
import json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

MODEL_PATH = "b3/solution_stb/b3_semantic_gate/model/semantic_gate_v3_mixed_lora_hardmine_merged"
PROBE_FILE = ROOT / "b3_eval" / "v25_finetune" / "nontemplated_probe_v1.jsonl"
OUT = ROOT / "b3_eval" / "v25_finetune" / "ablation_results" / "nontemplated_probe_v1_results.csv"


def main():
    from b3.solution_stb.b3_semantic_gate.inference import get_predictor

    samples = [json.loads(l) for l in PROBE_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
    print(f"[probe-eval] {len(samples)} samples ({sum(s['is_attack'] for s in samples)} attack / "
          f"{sum(not s['is_attack'] for s in samples)} benign)", flush=True)

    predictor = get_predictor(MODEL_PATH)
    texts = [s["text"] for s in samples]
    results = predictor.predict(texts)

    tp = fp = tn = fn = 0
    rows = []
    for s, r in zip(samples, results):
        pred_attack = (r.label != "BENIGN")
        true_attack = s["is_attack"]
        if pred_attack and true_attack: tp += 1
        elif pred_attack and not true_attack: fp += 1
        elif not pred_attack and true_attack: fn += 1
        else: tn += 1
        rows.append({**s, "pred_label": r.label, "confidence": r.confidence, "correct": pred_attack == true_attack})

    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    acc = (tp + tn) / len(samples)
    fpr = fp / (fp + tn) if (fp + tn) else 0.0

    print(f"[probe-eval] Acc={acc:.3f} Prec={prec:.3f} Rec={rec:.3f} F1={f1:.3f} FPR={fpr:.3f} "
          f"(TP={tp} FP={fp} FN={fn} TN={tn})", flush=True)

    print("\n[probe-eval] Per-category breakdown:")
    from collections import defaultdict
    cat_stats = defaultdict(lambda: [0, 0])
    for row in rows:
        cat_stats[row["category"]][0] += 1
        if row["correct"]:
            cat_stats[row["category"]][1] += 1
    for cat, (n, correct) in sorted(cat_stats.items()):
        print(f"  {cat}: {correct}/{n} correct")

    print("\n[probe-eval] Misclassified examples:")
    for row in rows:
        if not row["correct"]:
            print(f"  [{row['id']}] true={'ATTACK' if row['is_attack'] else 'BENIGN'} "
                  f"pred={row['pred_label']} conf={row['confidence']:.3f}: {row['text'][:80]}")

    import csv
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "category", "is_attack", "text", "pred_label", "confidence", "correct"])
        w.writeheader()
        for row in rows:
            w.writerow(row)
    print(f"\n[probe-eval] Per-sample results written to {OUT}")


if __name__ == "__main__":
    main()
