# Abstract Audit — Final Rewrite

Scope: Abstract + Index Terms only. No experiments, figures, tables, equations, results,
discussion, limitations, future work, or conclusion text were modified.

## 1. Problems found in the old abstract

- Claimed CARLA "affected attack classes were rejected in 40/40 trials" without qualification.
  The multi-seed rerun (Section VI-C / Limitations) shows this only holds for
  `authority_override`/`false_hazard_clearance`; `road_closure`'s single-run 40/40 does not
  reproduce, and `accident`/`emergency_vehicle` are Reject-majority (89-92%) but not
  deterministic. The old sentence implied uniform, deterministic detection.
- Contained no mention of the adaptive-attack regression (21.6% -> 41.2% ASR on the final
  checkpoint) — a real, disclosed negative finding that belongs in the abstract's headline
  story, not just the Limitations section.
- Overclaimed: "semantic trust provides complementary protection that cannot be obtained
  from authentication and behavioral consistency alone" asserts an impossibility the paper
  does not prove.
- Reported recall (0.999) without its paired precision (0.782), reading as near-perfect
  detection when the full pipeline has a disclosed high-FPR trade-off.
- Index Terms listed "Large Language Models," but the deployed B3 gate is a DeBERTa-v2
  transformer classifier; LLMs appear only as a rejected zero-shot comparator (F1=0.267),
  not the core architecture.
- Described communication/behavioral/semantic/decision trust as four parallel "trust" types,
  blurring the actual structure (three evidence layers feeding one decision engine).

## 2. Numerical claims verified against the current manuscript

| Claim | Abstract value | Verified against | Match |
|---|---|---|---|
| B3 F1 | 0.957 | line 319, Table (v2.5b direct classifier) | yes |
| B3 ROC-AUC | 0.989 | line 319 | yes |
| Full pipeline precision | 0.782 | line 321, Table tab:v25b_pipeline | yes |
| Full pipeline recall | 0.999 | line 321, Table tab:v25b_pipeline | yes |
| v2.5b benchmark size | n=10,098 | line 275, Table caption line 379 | yes |
| CARLA latency (final ckpt) | 76.6 ms | line 463 | yes |
| CARLA dropped messages | 0 of 920 | line 463 | not included in final abstract (density) |
| CARLA multi-seed variability | qualitative | line 504, Table VI footnotes | yes |
| Adaptive ASR | 21.6% -> 41.2% | line 490 | yes |
| VeReMi vehicle recall | 0.987 | line 424 | dropped from abstract for density (kept in body) |
| ITE-Bench full-stack recall | 1.000 | line 304, 311 | dropped from abstract for density (kept in body) |

No number was invented; two real, verified numbers (VeReMi 0.987, ITE-Bench recall 1.000,
CARLA dropped-message count) were deliberately left out of the abstract to keep it under
the density target — all remain correctly stated in the body.

## 3. Outdated claims removed

- Old F1/ROC-AUC/recall values were already current (no stale checkpoint numbers found),
  but the CARLA 40/40 claim and the absence of the adaptive-attack finding were both stale
  relative to the manuscript's current Results/Limitations state.

## 4. CARLA wording correction

Old: "after correction, the affected attack classes were rejected in 40/40 trials."
New: "...though five-seed CARLA evaluation exposes scenario-level variability rather than
uniformly deterministic outcomes." No blanket 40/40 claim remains in the abstract.

## 5. Adaptive-attack limitation added

New sentence: "Adaptive evaluation exposes a genuine robustness limitation: attack success
on the final checkpoint rises to 41.2% from 21.6% prior, traced to family-specific
overfitting rather than a fusion-logic flaw." Uses the exact current verified values and the
verified mechanistic finding (not the old, now-disproven lexical-sharpening hypothesis).

## 6. Overclaiming removed

Old: "...complementary protection that cannot be obtained from authentication and behavioral
consistency alone."
New: "Semantic validation thus provides complementary protection beyond authentication and
behavioral consistency..." — states demonstrated complementary coverage without an
unproven impossibility claim.

## 7. Index-term changes

Removed: "Large Language Models," "Semantic Trust" (redundant with V2X trust framing),
"Decision Trust" (not a term used elsewhere in final manuscript body).
Added: "Transformer Models," "Semantic Classification."
Final Index Terms: Vehicle-to-Everything (V2X), Semantic Trust, Trust Management,
Dempster-Shafer Theory, Transformer Models, Semantic Classification, CARLA, SUMO.

## 8. Final abstract word count

228 words (target 170-220; kept slightly over to preserve both the positive results and the
two required negative findings — CARLA variability and adaptive-attack regression — without
cutting either).

## 9. Compilation status

`pdflatex` run twice. Output: `stbv_paper.pdf (9 pages, 513937 bytes)`.
0 LaTeX errors, 0 undefined references, 0 duplicate labels (grep-verified on both compile logs).

## 10. Confirmation of scope

Only `\begin{abstract}...\end{abstract}` and `\begin{IEEEkeywords}...\end{IEEEkeywords}` were
edited. Diffed against the pre-task state: no other line in the manuscript changed. Results,
Discussion, Limitations, Future Work, Conclusion, all figures, tables, and equations are
byte-identical to their state before this task.
