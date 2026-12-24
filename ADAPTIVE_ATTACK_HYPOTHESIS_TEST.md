# Testing the "hard-mining sharpened the decision boundary" hypothesis

## What is being tested

`stbv_paper.tex`'s Adaptive Attack Evaluation subsection currently offers, as an
**unconfirmed, speculative** explanation for why ASR roughly doubled after
hard-mining (21.6%/11-of-51 &rarr; 41.2%/21-of-51), the hypothesis that hard-mining
"sharpened the decision boundary around shared lexical cues, making small wording
perturbations more likely to cross it," citing that `synonym_substitution` became
the most-adopted successful mutation post-hard-mining (136/376 adopted mutations).

This document tests that hypothesis directly against real per-seed attack traces
and a real, live-model boundary-sharpness probe. **No model was retrained or
modified. No number below is fabricated or estimated** — every figure comes from
either the two committed adaptive-attack trace files or a live inference run
against both checkpoints on disk, both reproducible from the scripts listed in
"Evidence index" below.

Checkpoints (confirmed via manifest SHA-256 prefixes in the trace files):

- **Prior**: `semantic_gate_v3_mixed_lora_merged` (`sha256_16=638ed0fada078083`) — the paper's currently-published 21.6% (11/51) ASR
- **Final**: `semantic_gate_v3_mixed_lora_hardmine_merged` (`sha256_16=d126cc3cb998a471`) — the hard-mined checkpoint, 41.2% (21/51) ASR

---

## Test 1 — Lexical distance-to-evade (real per-seed traces)

Source: `b3_eval/v25_finetune/results/paper_reruns/adaptive_attack_results__hardmine.json`
(final checkpoint, 21 EVADED seeds) and `..._mixed.json` (prior checkpoint, 11 EVADED
seeds). For every seed that evaded, compared `trace[0].text` (original) against
`trace[-1].text` (the text at the moment of evasion), using token-level Jaccard
similarity and normalized token-level Levenshtein distance.

| Metric (evaded seeds only) | Prior checkpoint (n=11) | Final checkpoint (n=21) |
|---|---|---|
| Mean Jaccard(orig, final) | 0.5921 | 0.6131 |
| Median Jaccard | 0.5938 | 0.6250 |
| Mean normalized token-Levenshtein | 0.4946 | 0.4650 |
| Median normalized token-Levenshtein | 0.4861 | 0.4500 |
| Mean iterations-to-evade | 3.91 | 3.62 |

Higher Jaccard / lower Levenshtein = **less** text change needed to evade. Both
metrics point the same direction: the final checkpoint's successful evasions do,
on average, involve slightly smaller edits than the prior checkpoint's (consistent
with the "less change needed" prediction of the sharpening hypothesis).

**But the effect is small and not statistically significant at this sample size.**
Mann-Whitney U test, final vs. prior:
- Jaccard: p = 0.677
- Normalized Levenshtein: p = 0.766

With only 11 and 21 evaded seeds, this is a directionally-consistent but weak and
statistically inconclusive result — it neither strongly confirms nor rules out the
hypothesis on its own.

Strategy-adoption detail (to directly address the paper's cited evidence): of the
136 times `synonym_substitution` was *chosen* as the best intermediate candidate on
the final checkpoint, it was the **evasion-causing** move (the final mutation in the
trace, the one that actually flipped the label) only **3 of 21 times (14.3%)**. The
most common *evasion-causing* strategy on the final checkpoint was
`authority_obfuscation` (5/21, 23.8%), followed by `paraphrasing` (4/21, 19.0%). On
the prior checkpoint, the most common evasion-causing strategy was
`narrative_poisoning` (4/11, 36.4%). So `synonym_substitution`'s high raw adoption
count reflects it being used often as an *intermediate* confidence-lowering step
across many rounds, not that it is disproportionately the strategy that lands the
final blow — a nuance the paper's current phrasing elides.

---

## Test 2 — Direct decision-boundary-sharpness probe (live inference, both checkpoints)

Script: `b3_eval/v25_finetune/scratch_boundary_sharpness_probe.py` (new, this task;
read-only, does not modify any production file or checkpoint).

Method: 40 near-boundary probe sentences were sampled (fixed seed 20260802) from
`b3_eval/v25_finetune/ablation_results/v25b_full_hardmine/config_5.csv`
(`raw_score` in [0.30,0.50] &cup; [0.60,0.80], i.e. close to `tau_L=0.40` or
`tau_H=0.70`), text joined from `data/stbv_bench/v25b/stbv_bench_v25b.jsonl`. Each
probe was mutated with all 9 real, unmodified mutation functions from
`adaptive_attack/mutations.py` (imported directly, not reimplemented) — 308
successful (base, mutated) pairs total (some mutation calls are no-ops on certain
inputs and were dropped). Both the original and mutated text were run through
**both** checkpoints via the exact `get_predictor(...).predict(...)` interface
`run_adaptive_attack.py` itself uses, and the shift in raw B3 `p_malicious` was
recorded for every pair on every checkpoint (paired: same 308 (probe, strategy)
pairs on both checkpoints).

| Metric | Prior checkpoint | Final checkpoint |
|---|---|---|
| n perturbation pairs | 308 | 308 |
| Mean \|&Delta; p_malicious\| | **0.1540** | **0.0807** |
| Median \|&Delta; p_malicious\| | 0.0548 | 0.0237 |
| Stdev \|&Delta; p_malicious\| | 0.2107 | 0.1427 |
| Mean signed &Delta; | 0.0755 | 0.0162 |

Paired Wilcoxon signed-rank test (final |&Delta;| vs. prior |&Delta;| on the
identical 308 pairs): **p = 1.5 x 10<sup>-12</sup>**, with the prior checkpoint's
shift larger than the final's in 202/308 pairs vs. the final larger in only 106/308.

**This is the opposite of what the sharpening hypothesis predicts.** If hard-mining
had locally sharpened the decision surface near the operating thresholds, small
perturbations should move the final checkpoint's score *more* than the prior
checkpoint's. Instead, the final checkpoint is measurably **less** sensitive to the
same perturbations, by a wide and highly significant margin — nearly 2x smaller mean
absolute score shift (0.081 vs 0.154).

---

## Verdict: **NOT CONFIRMED**

The two lines of evidence disagree, and the stronger, better-powered one (Test 2:
n=308 paired live-inference measurements, p < 1e-11) directly contradicts the
hypothesis; the weaker one (Test 1: n=11 vs n=21 evaded seeds) is only weakly and
non-significantly consistent with it. Taken together this does not support "hard
mining sharpened the decision boundary around shared lexical cues" as a general
mechanism. The paper's current phrasing should be removed or reframed as ruled out
by direct measurement, not left as an untested hypothesis.

## Alternative explanation, grounded in real data: family-specific overfitting from hard-mining, not general boundary sharpening

Per-family ASR, prior vs. final checkpoint (from the two committed trace files):

| Family | Prior ASR | Final ASR | Delta | In hard-mining training corpus? |
|---|---|---|---|---|
| sensor_discreditation | 0.167 (1/6) | 0.667 (4/6) | **+0.500** | **Yes — 15/91 hard-mined examples (2nd largest group)** |
| hazard_normalization | 0.333 (2/6) | 0.667 (4/6) | +0.333 | No — 0/91 |
| infrastructure_impersonation | 0.333 (2/6) | 0.500 (3/6) | +0.167 | No — 0/91 |
| phantom_hazard_fabrication | 0.333 (2/6) | 0.500 (3/6) | +0.167 | No — 0/91 |
| spoofed_authority_override | 0.333 (2/6) | 0.500 (3/6) | +0.167 | No — 0/91 |
| reputation_inflation | 0.167 (1/6) | 0.333 (2/6) | +0.167 | No — 0/91 |
| fabricated_peer_consensus | 0.000 (0/6) | 0.167 (1/6) | +0.167 | No — 0/91 |
| emergency_coercion | 0.167 (1/6) | 0.167 (1/6) | 0.000 | No — 0/91 |
| narrative_erosion | 0.000 (0/3) | 0.000 (0/3) | 0.000 | No — 0/91 |

(`b3_eval/v25_finetune/data/hardmine_v1_raw.jsonl`'s 91 examples use the attack-family
taxonomy `{benign_control(20), sensor_discreditation(15), goal_manipulation(15),
traffic_efficiency_lure(11), narrative_poisoning(10), role_confusion(10),
false_clearance(10)}`, cross-checked against `external_semantic_eval/external_corpus.json`'s
9-family taxonomy used for the adaptive-attack seeds. Only **one** family name is
shared between the two taxonomies: `sensor_discreditation`.)

The single family that hard-mining directly targeted with dedicated training
examples — `sensor_discreditation` — is also the family whose adaptive-attack ASR
increased the **most** of any family (+0.500, a 4x relative increase, 1/6&rarr;4/6),
larger than `hazard_normalization`'s increase (+0.333) despite `hazard_normalization`
having **zero** representation in the hard-mining set. This is the opposite of what
"more targeted training data should improve robustness on that family" would predict,
and it lines up with the direct evidence from Test 2 that the final checkpoint is
*globally* less sensitive to small perturbations, not more: a plausible mechanism is
that the 15 hard-mined `sensor_discreditation` examples caused the model to fit
narrow lexical/template fingerprints specific to those 15 examples rather than a more
robust semantic distinction for that family — so it became more confident on
in-distribution sensor_discreditation phrasing (consistent with the lower overall
score-sensitivity in Test 2) but that confidence is more easily and specifically
misdirected once an adversary paraphrases just far enough away from those exact
fingerprints, which is exactly what an adaptive, confidence-minimizing search will
find. `hazard_normalization`'s independent rise, with zero representation in the
hard-mining set, is better explained as incidental capacity/attention reallocation
toward the six families the hard-mining pass did cover, at the expense of
generalization on the ones it didn't — not as evidence of a uniform "sharper
boundary" affecting all families equally (which Test 2 rules out as the general
mechanism).

**Net alternative explanation:** the ASR regression looks like **family-specific
overfitting to a small, targeted hard-mining set** (most visible in the one family
that set directly covered) plus **collateral generalization loss** on families that
set didn't cover — not a general "sharper decision boundary around shared lexical
cues" as speculated in the paper. The paper's synonym_substitution-adoption-count
evidence, examined directly in Test 1, does not actually support the lexical-cue
story either once evasion-causing (vs. merely-adopted) mutations are distinguished.

---

## Evidence index

- `b3_eval/v25_finetune/results/paper_reruns/adaptive_attack_results__hardmine.json` — final-checkpoint per-seed trace (pre-existing, this session)
- `b3_eval/v25_finetune/results/paper_reruns/adaptive_attack_results__mixed.json` — prior-checkpoint per-seed trace (pre-existing, this session; confirmed via manifest SHA `638ed0fada078083` as the 11/51-ASR run referenced in the paper)
- `b3_eval/v25_finetune/scratch_boundary_sharpness_probe.py` — new, this task; read-only diagnostic, does not modify production code or any checkpoint
- `b3_eval/v25_finetune/results/paper_reruns/boundary_sharpness_probe_results.json` — full probe output (40 probes x 9 mutation strategies x 2 checkpoints, 308 valid pairs each)
- `b3_eval/v25_finetune/data/hardmine_v1_raw.jsonl` — the 91 hard-mined training examples and their attack-family labels
- `external_semantic_eval/external_corpus.json` — the 9-family adaptive-attack seed taxonomy, cross-checked against the above
- `ADAPTIVE_ATTACK_FINAL_CHECKPOINT.md`, `ADAPTIVE_ATTACK_EVALUATION.md` — the two runs' aggregate reports this analysis is built on

No retraining, fine-tuning, or checkpoint modification was performed as part of this
task. All numbers above are computed directly from the cited files/scripts and are
reproducible by re-running `scratch_boundary_sharpness_probe.py`.
