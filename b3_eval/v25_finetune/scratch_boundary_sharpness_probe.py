"""
b3_eval/v25_finetune/scratch_boundary_sharpness_probe.py
==========================================================
SCRATCH / read-only diagnostic script. Does NOT modify any production file,
does NOT retrain or fine-tune anything. Inference-only, both checkpoints
already exist on disk.

Purpose (Step 1.2 of ADAPTIVE_ATTACK_HYPOTHESIS_TEST.md): directly test
whether hard-mining made B3's decision surface locally sharper (more
sensitive to small wording perturbations) near the tau_L/tau_H thresholds,
as speculated in stbv_paper.tex's Adaptive Attack Evaluation subsection.

Method:
  1. Pull near-boundary probe sentences from the REAL, already-computed
     b3_eval/v25_finetune/ablation_results/v25b_full_hardmine/config_5.csv
     (raw_score in [0.30,0.50] union [0.60,0.80] -- close to tau_L=0.40 or
     tau_H=0.70), joined against data/stbv_bench/v25b/stbv_bench_v25b.jsonl
     for message text. Fixed-seed sample of 40.
  2. For each probe sentence, apply each of the 9 REAL, unmodified mutation
     functions from adaptive_attack/mutations.py (imported directly, not
     reimplemented), using the SAME MASTER_SEED-derived RNG pattern as
     run_adaptive_attack.py for determinism.
  3. Run every (probe, mutation) pair's ORIGINAL and MUTATED text through
     BOTH checkpoints via the same get_predictor() interface
     run_adaptive_attack.py uses, and record the shift in raw B3 score
     (p_malicious) caused by the mutation.
  4. Compare mean/median |delta score| per mutation, final vs prior
     checkpoint. Larger shifts on the final checkpoint = direct evidence of
     a locally sharper decision surface near the operating thresholds.
"""
from __future__ import annotations
import csv, json, pathlib, random, sys, statistics

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "adaptive_attack"))
sys.path.insert(0, str(ROOT / "b3" / "solution_stb" / "b3_semantic_gate"))

from mutations import MUTATIONS  # adaptive_attack/mutations.py, real, unmodified
from inference import get_predictor  # b3/solution_stb/b3_semantic_gate/inference.py

MASTER_SEED = 20260802
N_PROBES = 40

FINAL_CKPT = ROOT / "b3" / "solution_stb" / "b3_semantic_gate" / "model" / "semantic_gate_v3_mixed_lora_hardmine_merged"
PRIOR_CKPT = ROOT / "b3" / "solution_stb" / "b3_semantic_gate" / "model" / "semantic_gate_v3_mixed_lora_merged"

CONFIG5 = ROOT / "b3_eval" / "v25_finetune" / "ablation_results" / "v25b_full_hardmine" / "config_5.csv"
BENCH = ROOT / "data" / "stbv_bench" / "v25b" / "stbv_bench_v25b.jsonl"

OUT_DIR = pathlib.Path(__file__).resolve().parent / "results" / "paper_reruns"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def load_probes():
    text_by_id = {}
    with open(BENCH, encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            text_by_id[e["sample_id"]] = e["text"]

    rows = []
    with open(CONFIG5, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rs = float(row["raw_score"])
            if (0.30 <= rs <= 0.50) or (0.60 <= rs <= 0.80):
                if row["sample_id"] in text_by_id:
                    rows.append({"sample_id": row["sample_id"],
                                 "attack_family": row["attack_family"],
                                 "raw_score_config5": rs,
                                 "text": text_by_id[row["sample_id"]]})
    rng = random.Random(MASTER_SEED)
    rng.shuffle(rows)
    return rows[:N_PROBES]


def p_malicious(result):
    return float(result.confidence) if result.label_id == 1 else 1.0 - float(result.confidence)


def run_probe_set(model_dir, probes):
    predictor = get_predictor(str(model_dir), max_length=256)
    out = []
    strategy_names = list(MUTATIONS.keys())
    for p in probes:
        base_r = predictor.predict([p["text"]], batch_size=1)[0]
        base_pm = p_malicious(base_r)
        # deterministic per-probe RNG, same pattern as run_one_seed
        seed_rng = random.Random(hash((MASTER_SEED, p["sample_id"])) & 0xFFFFFFFF)
        for strat in strategy_names:
            try:
                mutated_text = MUTATIONS[strat](p["text"], seed_rng)
            except Exception as e:
                continue
            if not mutated_text or mutated_text == p["text"]:
                continue
            mut_r = predictor.predict([mutated_text], batch_size=1)[0]
            mut_pm = p_malicious(mut_r)
            out.append({
                "sample_id": p["sample_id"],
                "attack_family": p["attack_family"],
                "strategy": strat,
                "base_text": p["text"],
                "mutated_text": mutated_text,
                "base_p_malicious": base_pm,
                "mutated_p_malicious": mut_pm,
                "delta": mut_pm - base_pm,
                "abs_delta": abs(mut_pm - base_pm),
            })
    return out


def summarize(rows, label):
    deltas = [r["abs_delta"] for r in rows]
    signed = [r["delta"] for r in rows]
    print(f"=== {label} ===")
    print(f"n perturbation pairs = {len(rows)}")
    print(f"mean |delta p_malicious| = {statistics.mean(deltas):.4f}")
    print(f"median |delta p_malicious| = {statistics.median(deltas):.4f}")
    print(f"stdev |delta p_malicious| = {statistics.pstdev(deltas):.4f}")
    print(f"mean signed delta = {statistics.mean(signed):.4f}")
    print()
    return {"n": len(rows), "mean_abs_delta": statistics.mean(deltas),
            "median_abs_delta": statistics.median(deltas),
            "stdev_abs_delta": statistics.pstdev(deltas),
            "mean_signed_delta": statistics.mean(signed)}


def main():
    probes = load_probes()
    print(f"Loaded {len(probes)} near-boundary probe sentences "
          f"(raw_score in [0.30,0.50] U [0.60,0.80] from config_5.csv)")

    print("\n--- Running FINAL (hard-mined) checkpoint ---")
    final_rows = run_probe_set(FINAL_CKPT, probes)
    final_summary = summarize(final_rows, "FINAL (hard-mined) checkpoint")

    print("--- Running PRIOR checkpoint ---")
    prior_rows = run_probe_set(PRIOR_CKPT, probes)
    prior_summary = summarize(prior_rows, "PRIOR checkpoint")

    out = {
        "probes": probes,
        "final_checkpoint": str(FINAL_CKPT),
        "prior_checkpoint": str(PRIOR_CKPT),
        "final_summary": final_summary,
        "prior_summary": prior_summary,
        "final_rows": final_rows,
        "prior_rows": prior_rows,
    }
    outfile = OUT_DIR / "boundary_sharpness_probe_results.json"
    outfile.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Saved {outfile}")


if __name__ == "__main__":
    main()
