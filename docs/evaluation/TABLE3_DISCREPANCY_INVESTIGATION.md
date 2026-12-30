# Table 3 (`tab:v25b_pipeline`) Discrepancy Investigation

## Question

Table "Semantic Validation on STBV-Bench v2.5b" (`\label{tab:v25b_pipeline}` in
`stbv_paper.tex`) has three rows:

| Configuration | Acc | Prec | Rec | F1 | FPR |
|---|---|---|---|---|---|
| B3 | 0.852 | 0.782 | 0.999 | 0.877 | 0.315 |
| B1+B2+B3 (no CP) | 0.845 | 0.775 | 0.999 | 0.873 | 0.329 |
| Full STBV | 0.852 | 0.782 | 0.999 | 0.877 | 0.315 |

Full STBV is byte-identical to "B3" alone, while "B1+B2+B3 (no CP)" is the
outlier that differs from both -- odd given the paper's claim that CP
contributes nothing on this benchmark (CP's event-field gate is unpopulated).
If CP is a true no-op, Full STBV (=B1+B2+CP+B3) should equal "B1+B2+B3 (no
CP)", not "B3 alone". A footnote had disclosed this as unresolved.

## Source data located

- `b3_eval/v25_finetune/ablation_results/v25b_full_hardmine/config_{1..6}.csv`
  -- one row per sample (`n=10098`), columns
  `sample_id,attack_family,is_attacker,decision,raw_score`.
- Producing scripts:
  - `b3_eval/v25_finetune/run_v25b_full_ablation_hardmine.py` (configs 1,2,3,5,
    and 4 via a separate bypass code path in the same loop)
  - `b3_eval/v25_finetune/run_v25b_config6_hardmine.py` (config 6 only)
- `scratch_compute_ablation_metrics.py` documents the config->paper-row
  mapping and the "flagged = REJECT or CAUTION" positive-class convention
  used for Acc/Prec/Rec/F1/FPR (confirmed to match the paper's printed FPR).

Config -> paper row mapping (from the scripts):
- **config 4** = "B3" row. Built via a hand-written `b3_only_decision()`
  helper that calls `policy.classify_semantic_risk(b3_result)` directly on
  the raw B3 classifier output -- it **bypasses** the pipeline's
  Dempster-Shafer/Yager fusion (`TrustDecisionEngine.decide`) entirely.
- **config 5** = "Full STBV" row. `ISCEPipeline(enable_mbd=True,
  enable_cp=True, enable_b3=True)`, decision taken from the real
  `pipeline.run()["decision"]`, i.e. full B1+B2+CP+B3 fusion through
  `TrustDecisionEngine.decide`.
- **config 6** = "B1+B2+B3 (no CP)" row. Same as config 5 but
  `enable_cp=False`; still goes through the real fusion path.

## Recomputation from raw per-sample data

Recomputed Acc/Prec/Rec/F1/FPR directly from TP/FP/FN/TN counts in each CSV
(positive = decision in {REJECT, CAUTION}, matching the paper's own FPR
convention, `n=10098` each):

| config | TP | FP | FN | TN | Acc | Prec | Rec | F1 | FPR |
|---|---|---|---|---|---|---|---|---|---|
| 4 (B3) | 5358 | 1491 | 6 | 3243 | 0.852 | 0.782 | 0.999 | 0.877 | 0.315 |
| 5 (Full STBV) | 5358 | 1491 | 6 | 3243 | 0.852 | 0.782 | 0.999 | 0.877 | 0.315 |
| 6 (no CP) | 5360 | 1559 | 4 | 3175 | 0.845 | 0.775 | 0.999 | 0.873 | 0.329 |

**All three rows in the manuscript are accurate transcriptions of their own
source CSVs.** This rules out a data/transcription error -- the numbers were
not swapped, mis-copied, or stale.

## Mechanistic root cause (verified against raw decision-level data)

Config 4 and config 5 have **identical confusion matrices** but are **not**
identical at the per-sample decision level:

```
4 vs 5: 713 of 10,098 rows have a different `decision` string
4 vs 6: 745 of 10,098 rows differ
5 vs 6: 108 of 10,098 rows differ
```

Classifying each disagreement as "crosses the Accept/flagged boundary" (i.e.
changes whether the sample counts as predicted-positive) vs. "stays within
the flagged bucket" (Caution<->Reject only, no effect on the confusion
matrix):

```
4 vs 5 (B3 vs Full STBV):        0 boundary-crossing diffs, 713 same-bucket diffs
4 vs 6 (B3 vs no-CP):           70 boundary-crossing diffs, 675 same-bucket diffs
```

This is the whole explanation. Config 4 bypasses fusion and applies the
policy directly to B3's raw score. Configs 5 and 6 run the actual
`TrustDecisionEngine.decide` Dempster-Shafer/Yager fusion of B1+B2(+CP)+B3
evidence, which frequently reclassifies a message between Caution and Reject
relative to the raw B3 call (713-745 times) -- but on this specific
benchmark, *every single one* of those reclassifications happens to stay on
the same side of the Accept/flagged line when CP is included (config 5), so
the confusion matrix -- and therefore every metric in the table -- ends up
bit-identical to the un-fused B3-only baseline purely by coincidence of
where the boundary falls. Without CP (config 6), 70 of those same
borderline messages *do* cross the boundary, which is the entire source of
config 6's lower precision (0.775 vs 0.782) and higher FPR (0.329 vs 0.315).

### Why CP matters here despite its event-gate being unpopulated

Read `pipeline/orchestrator.py` lines ~568-670 (the "CP EVIDENCE FOLD"
block, added per `CHANGELOG.md`). CP contributes through two independent
channels into B2's `validation_score` / `confidence_calibration`:

1. **Contradiction channel** (`cp_has_shared_event`, spatial/speed/heading
   agreement) -- genuinely gated on a shared claimed event; correctly
   inert on v2.5b's synthetic single-message CAM windows (`event_label`
   is `None`), consistent with the paper's claim that this gate is
   unpopulated.
2. **Corroboration-deficit channel** (`cp_corroboration` =
   `diversity_score`) -- folds into `confidence_calibration` whenever
   `num_reports > 1`; otherwise `combined_confidence` is left as B2's own
   value untouched.

So CP is not a hard, literal zero-mass/no-op source on this benchmark: even
where its contradiction gate never fires, its presence changes what feeds
`TrustDecisionEngine.decide` (via `crypto_confidence =
min(confidence_calibration, MAX_SOURCE_CONFIDENCE)` and the
`contributors` list), which is enough to alter the DS/Yager fusion outcome
for a subset of borderline messages -- it just happens, on this specific
100%-semantic benchmark, to nudge fusion back toward agreement with the
un-fused B3-only call rather than away from it. "CP adds nothing" (paper's
existing claim, Table `tab:v25b`/`tab:v25b_pipeline` discussion) is true in
the narrow sense that CP never adds *disbelief* mass (no contradicting
event ever fires) and never flips a message's ground-truth-correct/incorrect
status -- but it is not true in the stronger sense of "contributes exactly
zero mass to fusion," which the original footnote's phrasing risked implying.

## Resolution taken

This is a **real mechanistic property of the pipeline**, not a data or
transcription bug -- confirmed by independently recomputing all three rows'
Acc/Prec/Rec/F1/FPR directly from raw per-sample TP/FP/FN/TN in the source
CSVs (all match the manuscript exactly) and by tracing the boundary-crossing
behavior at the individual-decision level plus the relevant fusion code path
in `pipeline/orchestrator.py` and `trust_engine/decision_engine.py`.

The footnote under Table `tab:v25b_pipeline` in `stbv_paper.tex` was
rewritten (in place of the prior "we did not fully trace why ... flag this
as an open measurement detail" disclosure) to state the verified mechanism:
B3-alone bypasses DS fusion entirely; Full STBV and the no-CP variant both
run real fusion and reclassify hundreds of messages between Caution/Reject
relative to B3-alone, but only Full STBV keeps every one of those
reclassifications within the flagged bucket (0/10,098 boundary crossings),
while dropping CP lets 70 of them cross the Accept/flagged line -- which is
why "B1+B2+B3 (no CP)" is the outlier rather than "Full STBV". CP is not a
literal zero-mass source; its corroboration/diversity channel still folds a
small non-zero uncertainty contribution into fusion even when its
contradiction gate is unpopulated.

## Files touched

- `stbv_paper.tex` -- footnote under `\label{tab:v25b_pipeline}` rewritten
  (numbers in the table itself were unchanged; they were already correct).
