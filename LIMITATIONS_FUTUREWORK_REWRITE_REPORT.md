# Limitations / Future Work Rewrite Report

## Scope
Only `\subsection{Limitations}` and `\subsection{Future Work}` (inside `\section{Discussion}`) were edited, in both `stbv_paper.tex` and `stbv_paper_anonymized.tex`. No other section (Abstract, Results, Conclusion, Algorithm, Proposition 1, adversary-model paragraph, citations, Appendix) was touched.

## Old structure (git HEAD baseline)
- A single `\textbf{Limitations.}` run-on paragraph covering: CARLA synthesizer defect / B3-invisible attacks / unseeded traffic manager; adaptive-attack checkpoint mismatch and a since-resolved audit note; CP zero-contribution; calibration temperature vs. F1 coupling.
- A single `\textbf{Safety.}` paragraph (kept — not part of this task; still present, unmodified).
- A single `\textbf{Future work.}` sentence listing six terse imperative items.
(Between HEAD and this session's start, an intermediate itemize-list form existed in the working tree per the task brief; the diff captured against HEAD spans both transitions since neither intermediate state was committed.)

## New structure
**Limitations** — six thematic `\textbf{}`-led paragraphs plus a closing balance paragraph:
1. Deployment variability and semantic coverage
2. Adaptive robustness (sequenced: regression observed → n=51 attribution did not survive n=80/81 re-evaluation → mechanism unresolved → floor policy provides no measured backstop)
3. Evaluation coverage (Collective Perception)
4. Calibration and decision quality
5. Non-templated generalization
6. Operating-point trade-off
7. Closing paragraph restating the paper's strengths and framing adaptive robustness as the one open problem, not a systemic failure.

**Future Work** — four thematic paragraphs:
1. Semantic coverage and robustness (ego-event natural-language rendering; B3-independent semantic re-check/backstop)
2. Deployment and architecture validation (road-closure reproducibility root cause; CP event-field population + event-rich evaluation)
3. Model and evaluation robustness (adaptive-attack mechanism localization as top priority; human-authored probe benchmark; lower-priority TF-IDF/LogReg rerun and naive-average/logistic-regression baseline)
4. Systems efficiency (batching B3's forward pass; throughput/scalability characterization)

Every Future Work item maps to a Limitations paragraph above (1↔1/6 partially, 2↔2, 2/3↔3, 4↔ SUMO throughput note in item 1's deployment section).

## Numerical detail moved out of Limitations (still present in Results/tables)
- Full CARLA per-scenario Reject counts and ranges (Table `tab:carla`, Section VI-C prose) — Limitations now summarizes the implication ("latency reproducibility supported more strongly than scenario-level determinism") instead of restating every range.
- Full adaptive-attack ASR figures (28.7% n=80, 24.7% n=81, the n=51 41.2%/21.6% figures, per-family deltas, Wilcoxon/Fisher statistics) — retained in full in Section VI-C (`sec:adaptive`) and Table `tab:fusion_asr`; Limitations narrates the sequence of findings without re-deriving every statistic.
- Full FPR/recall threshold-sweep detail — compressed to the single representative pair (recall 0.999, FPR 0.329), matching Table `tab:v25b_pipeline`'s FPR=0.329 (row `B1+B2+B3 (no CP)`) and the 0.999 recall reported throughout Section VI-B.
- Calibration ECE detail — compressed to the one F1 delta (0.860→0.817), which matches the number cited in Section VI-B (`sec:v25b`, F1 comparison of hard-mined vs. prior checkpoint pipeline result).

No number was deleted from the paper; all of the above remain in Results/Discussion body text or tables, unchanged.

## Confirmation: results unchanged
No table cell, figure, or Results-section sentence was edited by this pass. Grep cross-check (see below) found the target statistics still appear at their original values everywhere outside the two rewritten subsections.

## Term cross-check (post-compile grep against full stbv_paper.tex)
| Term | Occurrences | Consistency |
|---|---|---|
| "road closure" | 5 | Consistent: single-run 40/40 vs. 5-seed 0–2/40 flip described identically in Results (`sec:carla`, Table `tab:carla` footnote) and in the new Limitations/Future Work text. |
| "adaptive attack" | 3 | Consistent phrasing across Results and Limitations. |
| "21.6" / "41.2" | 1 each | Only in the Results `sec:adaptive` paragraph (n=51 finding); Limitations paraphrases without restating these numbers — no contradiction. |
| "77.4" / "82.4" | 0 | Not present anywhere in the current manuscript — stale terms from an earlier draft state; not applicable, no contradiction possible. |
| "76.6" | 3 | CARLA mean latency figure, untouched, unrelated to Limitations text. |
| "0.329" | 2 | Table `tab:v25b_pipeline` FPR value and the new Limitations operating-point sentence — match. |
| "0.999" | 8 | Recall value used consistently (Results tables + new Limitations sentence). |
| "CP" | 25 | CP framing in new Limitations text ("zero measured contribution... not architecturally superfluous... event field unpopulated") matches the Results-section CP discussion (Section IV-B / `sec:itebench` / `sec:v25b_pipeline` footnote) — no contradiction. |
| "AI-drafted probe" | 2 | New Limitations + new Future Work text only (term did not exist verbatim in Results, which instead calls it "the non-templated probe set ($n{=}55$)" in `sec:v25b`) — consistent framing, no contradiction. |
| "calibration" | 3 | Consistent — Limitations paragraph matches the F1 0.860→0.817 figure used in Section VI-B. |
| "B3 evasion" / "evaded" | multiple | Consistent with Table `tab:fusion_asr` and the Floor-policy-boundary paragraph in Results. |

**No contradictions found.**

## Compilation
- `pdflatex -interaction=nonstopmode stbv_paper.tex`, 3 passes.
- Zero `!` LaTeX errors.
- Zero "undefined" reference warnings.
- Zero "multiply defined" label warnings.
- One pre-existing, unrelated warning (`wasy` font shape at size 7) and one pre-existing `pdfTeX warning (dest): name{Hfootnote.2}` — both present independent of this edit and outside its scope.

## Page / word count
- Whole-document page count: HEAD-committed PDF = 12 pages; current working-tree PDF (includes unrelated uncommitted changes made before this task, e.g. author block, packages, appendix work by a concurrent pass) = 16 pages. This delta is **not** attributable to the Limitations/Future Work rewrite alone — the working tree already differed substantially from HEAD before this task began (title/author block, new LaTeX packages, other section edits). This rewrite's own contribution to page count is a fraction of one column given the section is ~2/3 of a two-column page.
- Limitations+Future Work text: old (HEAD baseline prose) ≈ 301 words; new (rewritten) ≈ 967 words. The new text is longer, as instructed — the brief explicitly deprioritized compactness in favor of clearly sequencing the adaptive-robustness narrative and giving each theme its own paragraph; no page-reduction hack (font/margin/spacing) was used to offset this.

## File parity
`stbv_paper.tex` lines 576–602 and `stbv_paper_anonymized.tex` lines 567–593 (Limitations through Future Work) are byte-identical (verified via `diff`).
