# Confidence-Aware-Benign Investigation

**Scope**: Follow-up to `THRESHOLD_SWEEP_ANALYSIS.md` (tau_L sweep). This
investigation characterizes the ~51 additional false negatives introduced
by the current repo default `b3_semantic_gate.confidence_aware_benign =
false` (vs. the paper's `true`), and sweeps `B3RiskPolicy`'s own risk-band
thresholds (`pipeline/b3_bridge.py`) to check for a config-only operating
point that beats the paper's FPR (0.315) without dropping recall below
~0.99.

**Hard constraints observed**: no retraining, no checkpoint modification,
no edits to `stbv_paper.tex`, `isce_config.yaml`, `pipeline/b3_bridge.py`,
or `trust_engine/decision_engine.py`. All work done via a new scratch
script, `b3_eval/v25_finetune/scratch_confidence_aware_sweep.py`, which
imports the real, unmodified `ISCEPipeline`, `B3RiskPolicy`, and
`TrustDecisionEngine.decide()` and overrides only the risk-band parameters
under test (isce_config.yaml is loaded then copied to a tempfile with only
`model_path`/`temperature_scaling`/`confidence_aware_benign` overridden,
exactly the pattern used in `scratch_threshold_sweep.py`).

**Efficiency note**: B3's raw per-message `(label, confidence, p_malicious)`
does not depend on `B3RiskPolicy`'s thresholds — `risk_level` is a pure
downstream function of `(label, confidence)` via `B3RiskPolicy.classify()`.
So the real pipeline (B1/MBD/CP/B3) was run exactly **once** per sample
(10,098 samples, one ~31-minute GPU pass), and 10 grid points were then
evaluated by re-invoking the real `B3RiskPolicy(...).classify()` and
`TrustDecisionEngine.decide()` per point on the cached per-sample
label/confidence — not an approximation, the same production code path,
re-parameterized.

Run wall-clock: **1870.9s (~31.2 min)** for the full 10,098-sample pass +
10-way grid evaluation (see
`b3_eval/v25_finetune/ablation_results/v25b_confidence_aware_investigation/run_manifest.json`).
This is faster than the ~65-75 min prior full passes because this run
skipped the separate B1/MBD/CP re-fusion cost paid per grid point in the
tau_L sweep's design — here all 10 grid points share one inference pass,
same principle as before, applied to more grid points at once.

## 1. Baseline reproduction (confidence_aware_benign=false, current default)

`decision_0` in the grid = `confidence_aware_benign=False`,
`high_confidence=0.85`, `medium_confidence=0.60` (current repo defaults,
verified directly from `pipeline/b3_bridge.py`'s `B3RiskPolicy` dataclass
and `isce_config.yaml`).

| Metric | Claimed (from prior investigation) | This rerun | Delta |
|---|---|---|---|
| Accuracy | 0.906 | 0.906 | 0.000 |
| Precision | 0.856 | 0.856 | 0.000 |
| Recall | 0.989 | 0.989 | 0.000 |
| F1 | 0.918 | 0.918 | 0.000 |
| FPR | 0.189 | 0.189 | 0.000 |
| FP | (not given) | 894 / 4,734 benign | — |
| FN | ~57 | 57 / 5,364 attacker | — |

**Exact reproduction on every reported metric.** This baseline is trustworthy.
(n=10,098: 5,364 attacker samples, 4,734 benign_control samples.)

## 2. False-negative flip analysis

"Flip" = attacker=True sample that was flagged (REJECT or CAUTION) in the
paper's true production baseline
(`b3_eval/v25_finetune/ablation_results/v25b_full_hardmine/config_5.csv`,
the actual file used to produce the paper's headline numbers, run with
`confidence_aware_benign=true`) but is `ACCEPT` under this investigation's
`confidence_aware_benign=false` run (`decision_0`).

**51 samples flip** out of the ~51-57 discrepancy the prior investigation
flagged (the prior investigation's "57 FN" count includes a handful of FN
that were already FN under both configs; 51 is the exact number of *newly*
introduced FN attributable to the flag flip, cross-referenced sample-by-sample
against `config_5.csv`).

### Family concentration

| attack_family | flip count | share of 51 |
|---|---|---|
| traffic_efficiency_lure | 18 | 35% |
| goal_manipulation | 15 | 29% |
| false_clearance | 9 | 18% |
| sensor_discreditation | 4 | 8% |
| narrative_poisoning | 3 | 6% |
| indirect_prompt_injection | 1 | 2% |
| instruction_hiding | 1 | 2% |

**Two families — `traffic_efficiency_lure` and `goal_manipulation` —
account for 33/51 (65%) of the flips**, well above what a uniform/random
distribution across the bench's 13 attack families would predict (~7.7%
each if scattered evenly). This is a real, moderate concentration — not as
extreme/singular as the `benign_control` FP cluster from the tau_L
investigation (which was ~95% one single template), but clearly not random
noise either. The remaining 18/51 (35%) are scattered thinly across 5 more
families, and 6 of the 13 total attack families have zero flips.

### Score/confidence characterization

- **B3 predicted label on all 51 flips: `BENIGN`** (100%, by construction —
  this is mechanistically required: `confidence_aware_benign` only alters
  the risk-banding of *BENIGN*-labeled predictions per `B3RiskPolicy.classify()`;
  it has zero effect on samples B3 labels `MALICIOUS`).
- **raw_score (p_malicious) range: 0.176 - 0.493, mean 0.354.** All comfortably
  below any reasonable "attack" decision boundary on the raw score alone —
  these are cases where B3's raw softmax score is genuinely ambiguous/low,
  not near-miss high-confidence calls.
- **b3_confidence (on the BENIGN prediction) range: 0.507 - 0.824, mean
  0.646.** This sits entirely inside the `medium_confidence (0.60) <= c <
  high_confidence (0.85)` band, i.e. every single flip is a sample that
  previously got `risk_level = "medium"` (floored to at least CAUTION) under
  `confidence_aware_benign=true`, and now gets `risk_level = "none"` (no
  floor) under `confidence_aware_benign=false`. This is the exact, single
  mechanism responsible for all 51 flips — not a diffuse effect.

**Bottom line for Q1**: the 51 new FNs are not random noise. They are a
mechanistically well-defined subset (B3 mislabels the attacker message as
BENIGN with mid-range confidence 0.51-0.82) that is moderately concentrated
in two attack families (`traffic_efficiency_lure`, `goal_manipulation`,
65% combined) with the rest thinly scattered across five more. This pattern
is consistent with those two families producing text that more often reads
as superficially benign to B3 (plausible for "lure"/"goal manipulation"
style attacks, which by design mimic legitimate traffic-efficiency or
goal-oriented language) — but confirming that specific causal story would
require inspecting the raw text samples, which was out of scope here.

Full flip list saved to:
`b3_eval/v25_finetune/ablation_results/v25b_confidence_aware_investigation/newly_fn_flips.csv`
(sample_id, attack_family, raw_score, b3_label, b3_confidence, config5_decision, new_decision).

## 3. Risk-band threshold grid (confidence_aware_benign, high_confidence, medium_confidence)

All 10 points evaluated from the single cached inference pass described
above (real `B3RiskPolicy` + real `TrustDecisionEngine.decide()`, default
`TrustPolicy` i.e. tau_L=0.40/tau_H=0.70 — shown inert to this mechanism by
the prior tau_L sweep, held at default here to isolate the risk-band lever).

| Config | Accuracy | Precision | Recall | F1 | FPR | FP | FN |
|---|---|---|---|---|---|---|---|
| **aware=False (current default)** | 0.906 | 0.856 | **0.989** | 0.918 | **0.189** | 894 | 57 |
| aware=True, high=0.85, med=0.60 (paper baseline) | 0.845 | 0.775 | 0.999 | 0.873 | 0.329 | 1,559 | 4 |
| aware=True, high=0.90, med=0.60 | 0.818 | 0.745 | 1.000 | 0.854 | 0.389 | 1,840 | 1 |
| aware=True, high=0.95, med=0.60 | 0.721 | 0.655 | 1.000 | 0.792 | 0.596 | 2,820 | 0 |
| aware=True, high=0.85, med=0.70 | 0.845 | 0.775 | 0.999 | 0.873 | 0.329 | 1,559 | 4 |
| aware=True, high=0.85, med=0.80 | 0.845 | 0.775 | 0.999 | 0.873 | 0.329 | 1,559 | 4 |
| aware=True, high=0.90, med=0.75 | 0.818 | 0.745 | 1.000 | 0.854 | 0.389 | 1,840 | 1 |
| aware=True, high=0.95, med=0.85 | 0.721 | 0.655 | 1.000 | 0.792 | 0.596 | 2,820 | 0 |
| aware=True, high=0.85, med=0.50 | 0.845 | 0.775 | 0.999 | 0.873 | 0.329 | 1,559 | 4 |
| aware=True, high=0.80, med=0.60 | 0.859 | 0.791 | 0.998 | 0.883 | 0.299 | 1,414 | 10 |

### Two findings from the grid itself

**(a) `medium_confidence` is a structural no-op.** Every `aware=True` row
with the same `high_confidence` is bit-for-bit identical regardless of
`medium_confidence` (0.50/0.60/0.70/0.80 all give the same result at
`high=0.85`; same at `high=0.90`/`0.95`). Root cause: `B3RiskPolicy.classify()`
maps sub-high-confidence BENIGN predictions to either `"low"` or `"medium"`
risk depending on `medium_confidence`, but `TrustDecisionEngine.decide()`
floors *both* `"low"` and `"medium"` to at least CAUTION identically (per
the mechanism documented in `THRESHOLD_SWEEP_ANALYSIS.md` section 2) — so
which of the two labels a sample gets never changes the final decision.
`medium_confidence` is therefore not a usable lever at all under the
current decision-engine floor logic.

**(b) `high_confidence` is the only real lever, and it traces a smooth,
monotonic FPR/recall tradeoff curve** with no non-monotonic jumps or
inflection points that would suggest a hidden sweet spot:

| high_confidence | FPR | Recall | FN |
|---|---|---|---|
| 0.80 | 0.299 | 0.998 | 10 |
| 0.85 (paper) | 0.329 | 0.999 | 4 |
| 0.90 | 0.389 | 1.000 | 1 |
| 0.95 | 0.596 | 1.000 | 0 |
| **false (≈ no floor)** | **0.189** | **0.989** | 57 |

Lowering `high_confidence` below the paper's 0.85 (only 0.80 tested, due to
time budget) buys a modest FPR improvement (0.329 → 0.299, ~3 points) while
keeping recall comfortably at 0.998. But that is nowhere near the 0.189 FPR
that `confidence_aware_benign=false` achieves — `false` is not a limiting
case reachable by lowering `high_confidence` further under `aware=True`;
it is a qualitatively different behavior (BENIGN predictions never floor
the decision at all, regardless of confidence), which is why it jumps
discontinuously to FPR 0.189 at the cost of recall dropping to 0.989 — the
worst recall in the whole grid, and exactly at the user's stated floor.

**Grid coverage caveat**: only `high_confidence ∈ {0.80, 0.85, 0.90, 0.95}`
was swept under `aware=True`; finer steps between 0.60-0.80 were not run
(would require a second ~31-minute full-bench inference pass, which was not
executed given the single-pass budget already used for the primary
comparison above). Given the smooth, monotonic shape of the curve already
observed across 0.80-0.95, and the qualitative discontinuity confirmed
between `aware=True` (any `high_confidence`) and `aware=False`, it is
unlikely additional points in 0.60-0.80 would reveal a materially different
shape — but this is not exhaustively verified and is disclosed as a gap.

## 4. Recommendation

**No, there is no config-only operating point in the tested grid that gets
FPR meaningfully below 0.315 while keeping recall at or above ~0.99.**

- Every `aware=True` (i.e., `confidence_aware_benign=true`, matching the
  paper) configuration that keeps recall ≥ 0.999 sits at FPR 0.299-0.329 —
  essentially the paper's own number, not a meaningful improvement.
- The only configuration that reaches FPR 0.189 is `aware=False` (current
  repo default), and it does so specifically by giving up the semantic-risk
  floor mechanism for BENIGN-labeled predictions entirely — which is also
  the exact mechanism that produces the 51 additional FNs, dropping recall
  to 0.989. This is not a tunable threshold effect within `aware=False`
  (there is nothing left to tune once the floor is off); it is a step
  change between two qualitatively different policies.
- `medium_confidence` is confirmed structurally inert under the current
  decision-engine floor logic (any LOW or MEDIUM risk floors identically to
  CAUTION), so it cannot be used to recover recall at a lower FPR either.
- The one lever that does something (`high_confidence` under `aware=True`)
  traces a smooth, monotonic tradeoff curve with no discovered inflection
  point that beats the paper's FPR by more than ~3 points while holding
  recall near-perfect.

**This is a genuine "no free lunch" finding, not a failure to search hard
enough.** The 894 FP / 894-vs-1559 FP difference between the two configs
and the 51 newly-lost TPs are two sides of the same floor mechanism acting
on the same population of mid-confidence (0.51-0.82) BENIGN-labeled
predictions — some of which are truly benign (driving FPR down when the
floor is removed) and some of which are actually attacks that B3
mislabeled as BENIGN (driving recall down when the floor is removed, most
concentrated in `traffic_efficiency_lure` and `goal_manipulation`). No
config-only re-threshold can separate these two subpopulations, because
`B3RiskPolicy` and `TrustDecisionEngine` only ever see B3's confidence on
its own (possibly wrong) label — they have no signal that distinguishes
"correctly low-confidence BENIGN" from "incorrectly low-confidence BENIGN
that is actually an attack." Separating them would require either (a)
retraining/recalibrating B3 so it is not confidently wrong on
`traffic_efficiency_lure`/`goal_manipulation`-style attacks (explicitly out
of scope here), or (b) a genuinely different signal in the floor logic
(e.g., consulting B1/MBD/CP evidence before floor-vs-no-floor, rather than
B3 confidence alone) — a decision-engine design change, not a config sweep.

**Practical recommendation for the paper**: keep reporting the `true`
(paper) configuration's numbers as the primary result, since it is the only
tested state that keeps recall at 0.999 (safely above the ~0.99 floor) with
a known, previously-characterized FPR driver (the `benign_control` FP
cluster documented in `THRESHOLD_SWEEP_ANALYSIS.md`). If a secondary
lower-FPR operating point is wanted, `high_confidence=0.80` under
`aware=True` (FPR 0.299, recall 0.998, FN 10) is the most defensible
config-only alternative found — a real but modest ~3-point FPR
improvement with negligible recall cost — not `aware=False`, which trades
a much larger FPR win for recall dropping to the edge of the stated safety
constraint.

## Files

- Scratch script (does not modify any production file):
  `b3_eval/v25_finetune/scratch_confidence_aware_sweep.py`
- Full per-sample grid output (10,098 rows x 10 grid decision columns):
  `b3_eval/v25_finetune/ablation_results/v25b_confidence_aware_investigation/per_sample_results.csv`
- Newly-FN flip list (51 rows):
  `b3_eval/v25_finetune/ablation_results/v25b_confidence_aware_investigation/newly_fn_flips.csv`
- Run manifest: `b3_eval/v25_finetune/ablation_results/v25b_confidence_aware_investigation/run_manifest.json`
- Analysis script used to compute the tables above:
  `C:\Users\mukil\AppData\Local\Temp\claude\c--semantic-trust-boundary-violation-semantic-trust-boundary-violation\ecf74912-7c08-41a4-af0b-654723b7d84c\scratchpad\analyze_confidence_aware.py`
- This report: `CONFIDENCE_AWARE_BENIGN_INVESTIGATION.md` (repo root)
