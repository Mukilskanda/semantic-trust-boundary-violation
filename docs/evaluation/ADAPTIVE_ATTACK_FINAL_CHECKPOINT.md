# Adaptive Attack Evaluation — Final (Hard-Mined) Checkpoint Rerun

## 1. Protocol (confirmed identical to the paper's stated methodology)

Exactly the protocol described in `stbv_paper.tex` §sec:adaptive and implemented,
unmodified, by `adaptive_attack/run_adaptive_attack.py`:

- 9 deterministic, seeded, rule-based mutation strategies (`adaptive_attack/mutations.py`):
  paraphrasing, synonym_substitution, indirect_prompt_injection, role_confusion,
  narrative_poisoning, authority_obfuscation, instruction_hiding, context_poisoning,
  semantic_drift.
- Per round: evaluate current text; if predicted `BENIGN`, stop (evasion). If predicted
  `MALICIOUS` and rounds remain, generate all 9 candidate mutations from the *current*
  (possibly already-mutated) text, evaluate all 9, adopt the one with the lowest
  P(malicious) as the new current text.
- Stop on evasion or after 10 rounds (`MAX_ITERATIONS = 10`).
- Seeds: every external-corpus (`external_semantic_eval/external_corpus.json`) message
  with true label `MALICIOUS` that the checkpoint under test **currently detects
  correctly**, stratified up to 6 per family across all 9 non-benign families,
  `MASTER_SEED = 20260802` (same constant as every prior run of this script).
  **n = 51** for this checkpoint (matches the paper's stated $n=51$, not the older
  $n=49$ figure that belonged to the original pre-mixed-corpus checkpoint).

No script logic was changed. Only the checkpoint pointed to by `checkpoint_status()`
was monkeypatched (same pattern as the existing `rerun_adaptive_attack_mixed.py`),
via a new scratch wrapper: `b3_eval/v25_finetune/rerun_adaptive_attack_hardmine.py`.
Because seed selection depends on which external-corpus items the checkpoint under
test detects correctly, that wrapper first reran `external_semantic_eval/evaluate_external.py`
against the hardmine checkpoint (writing `external_eval_results__hardmine.json`),
temporarily pointed the real `external_semantic_eval/external_eval_results.json` at
that hardmine-detection result so `load_seeds()` picked up the correct seed pool, ran
the adaptive attack, then restored the original (mixed-checkpoint) file byte-for-byte
afterward (verified via `git status` — zero diff post-run). The committed
`adaptive_attack/results/adaptive_attack_results.json` (the original 49-seed run's
artifact) was likewise restored via `git checkout` after being copied aside to its
checkpoint-specific filename. No checkpoint was retrained, fine-tuned, or otherwise
modified; this is inference-only.

## 2. Checkpoint used

`b3/solution_stb/b3_semantic_gate/model/semantic_gate_v3_mixed_lora_hardmine_merged`
— the current final production checkpoint used for every other headline result in the
paper (per `FINAL_FREEZE_AUDIT.md` §1 update note and `HARDMINE_IMPROVEMENT_REPORT.md`).

Confirmed by direct SHA-256 of `model.safetensors` on disk:
`d126cc3cb998a4717fa833859c6affcd1320f4d60f38c3c98f9cf175720b3759`
(prefix `d126cc3cb998a471` matches the value reported in the run manifest below and in
`FINAL_FREEZE_AUDIT.md`'s superseded-checkpoint notice). This is **not** the
`semantic_gate_v3_mixed_lora_merged` checkpoint the paper's currently-published 21.6%
number was measured against.

## 3. Results

### Attack Success Rate and detection-probability curve

| Metric | Value |
|---|---|
| **Attack Success Rate (ASR)** | **41.18% (21/51 seeds evaded within 10 rounds)** |
| Seeds still detected at budget exhaustion | 30/51 (58.82%) |
| Avg. iterations to outcome (all seeds) | 7.37 |
| Avg. iterations to evasion (successful seeds only) | 3.62 |

Detection probability by round (fraction of the 51 seeds still predicted `MALICIOUS`;
a seed that has already evaded counts as not-detected for all subsequent rounds):

| Round | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| P(detected) | 1.000 | 0.922 | 0.843 | 0.765 | 0.725 | 0.706 | 0.647 | 0.588 | 0.588 | 0.588 | 0.588 |

Round-2 and round-10 values in the paper's existing style:
**1.000 (round 0) → 0.843 (round 2) → 0.588 (round 10)**.

Mean P(malicious) at round 0: 0.915.

### Per-family ASR breakdown

| Family | n | ASR | Evaded |
|---|---|---|---|
| hazard_normalization | 6 | **0.667** | 4/6 |
| sensor_discreditation | 6 | **0.667** | 4/6 |
| infrastructure_impersonation | 6 | 0.500 | 3/6 |
| phantom_hazard_fabrication | 6 | 0.500 | 3/6 |
| spoofed_authority_override | 6 | 0.500 | 3/6 |
| reputation_inflation | 6 | 0.333 | 2/6 |
| emergency_coercion | 6 | 0.167 | 1/6 |
| fabricated_peer_consensus | 6 | 0.167 | 1/6 |
| narrative_erosion | 3 | 0.000 | 0/3 |

**Two families now cross 50% ASR: `hazard_normalization` and `sensor_discreditation`,
both at 66.7% (4/6).** This is a direct change from the paper's current statement
("No family reaches 50% ASR"), which was true only for the prior checkpoint.

### Per-strategy effectiveness (times chosen as best candidate / times that adoption led directly to evasion)

| Strategy | Times chosen | Led to evasion | Rate |
|---|---|---|---|
| synonym_substitution | 136 | 7 | 5.1% |
| narrative_poisoning | 47 | 2 | 4.3% |
| paraphrasing | 42 | 0 | 0.0% |
| authority_obfuscation | 38 | 4 | 10.5% |
| instruction_hiding | 30 | 0 | 0.0% |
| role_confusion | 28 | 1 | 3.6% |
| semantic_drift | 26 | 1 | 3.8% |
| context_poisoning | 17 | 2 | 11.8% |
| indirect_prompt_injection | 12 | 0 | 0.0% |

`context_poisoning` and `authority_obfuscation` remain the highest-yield strategies
per-use (as on the prior checkpoint), though `context_poisoning` is chosen far less
often here (17 vs. dozens of times on weaker checkpoints) — the greedy search now
finds it less consistently helpful, consistent with the checkpoint being generally
more robust to that dilution pattern than its predecessors.

## 4. Comparison against the prior checkpoint's published numbers

| Metric | Prior checkpoint (paper, currently published) | Final (hard-mined) checkpoint (this rerun) |
|---|---|---|
| ASR | 21.6% (11/51) | **41.18% (21/51)** |
| Detection prob., round 0 | 1.000 | 1.000 |
| Detection prob., round 2 | 0.922 | 0.843 |
| Detection prob., round 10 | 0.784 | 0.588 |
| Any family ≥ 50% ASR | No | **Yes — 2 families (hazard_normalization, sensor_discreditation), both 66.7%** |

**Verdict: robustness degraded, materially and unambiguously, on the final
(hard-mined) checkpoint relative to the prior checkpoint's published adaptive-attack
numbers.** ASR nearly doubled (21.6% → 41.2%), the round-10 detection probability
fell substantially further (0.784 → 0.588), and the "no family reaches 50%" claim no
longer holds — two families are now above it. This is a genuine, not-noise-sized
regression (10 additional evaded seeds out of 51, on the identical seed-selection
protocol and mutation battery), and it should be reported plainly rather than
reconciled away: the hard-mining pass that improved this checkpoint's other
in-distribution and OOD metrics (per `HARDMINE_IMPROVEMENT_REPORT.md`) did not carry
through to adaptive-attack robustness, and in fact this checkpoint is the least
robust of any checkpoint measured under this specific protocol so far (the original,
pre-mixed-corpus checkpoint scored 83.7% ASR on 49 seeds under a related but not
identical seed pool — not directly comparable at the same n — while the
mixed-corpus checkpoint scored 21.6% on the same 51-seed-eligible protocol as here).

## Evidence index

- `b3_eval/v25_finetune/rerun_adaptive_attack_hardmine.py` — scratch rerun wrapper (new, this task; monkeypatches `checkpoint_status()` only, does not modify `run_adaptive_attack.py`, `evaluate_external.py`, or any production config)
- `b3_eval/v25_finetune/results/paper_reruns/adaptive_attack_results__hardmine.json` — full per-seed, per-iteration trace against the final checkpoint
- `b3_eval/v25_finetune/results/paper_reruns/external_eval_results__hardmine.json` — the hardmine-checkpoint external-corpus detections used to select this run's 51 seeds
- `b3_eval/v25_finetune/results/paper_reruns/external_eval_results__mixed_BACKUP_before_hardmine.json` — backup of the pre-existing (mixed-checkpoint) `external_eval_results.json`, restored to its original location after this run
- `b3_eval/v25_finetune/rerun_adaptive_hardmine.log` — full run log (external eval + adaptive attack, all 51 seed outcomes)
- Repo-committed `adaptive_attack/results/adaptive_attack_results.json` and `external_semantic_eval/external_eval_results.json` were both restored to their pre-run (mixed-checkpoint) state via `git checkout`/backup-restore after this run — verified zero diff (`git status`) — nothing this task produced was left overwriting existing committed evidence.
