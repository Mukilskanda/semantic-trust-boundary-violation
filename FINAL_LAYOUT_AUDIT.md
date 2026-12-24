# Final Layout Audit — stbv_paper.tex

## Page count
- **Before:** 9 pages (verified compile, 0 undefined refs, 0 LaTeX errors)
- **After:** 9 pages (verified compile, 0 undefined refs, 0 LaTeX errors, 0 duplicate labels)
- No page-count change. No compensating cuts were needed.

## Method
Two-pass `pdflatex` compile after every change; each page rendered to PNG at 100dpi (`pdftoppm`) and visually inspected as a skeptical reviewer would read it, in addition to `pdftotext -layout` for text-flow sanity checks. Reference/label integrity was checked programmatically (`\ref`/`\label` set difference) after each change, not just by grepping the compile log.

## Audit finding: the manuscript was already in strong shape
This is the product of many prior tuning passes in this session (thin `\textheight` margin, tuned float-spacing parameters, IEEE caption conventions already applied consistently). A full page-by-page visual read-through found:
- No orphaned section headings, no stranded captions, no separated table headings, no widow/orphan paragraph lines, no large blank float-placement gaps, anywhere in the 9 pages.
- The strategic figure order (architecture → trust-boundary mechanism → layer contribution → benchmark performance → error/attack-family analysis → deployment/CARLA → latency → interpretation) already matches the manuscript's actual argument order.
- Related-work table (Table I) already appears immediately after the "Research gap" paragraph that motivates it (top of the next page, standard IEEE `table*` top-float behavior).
- Architecture figure (Fig. 1) is already positioned at the first architectural explanation, before Results.
- Caption style is already standardized: bold lead clause stating the takeaway, followed by what's shown / dataset / config — conclusion-first, not mini-Results-sections.
- Figure/table sizing (single- vs double-column, font sizes, `\tabcolsep`, `\arraystretch`) was already tuned to the smallest readable size; no figure was enlarged or table font shrunk further, since none needed it and doing so would have wasted margin.

Given this, the work in this pass was a **targeted correctness/coherence fix pass**, not a wholesale reflow — consistent with the instruction to prefer the option that avoids page-count risk and not to disturb a layout that is already working.

## Changes made

### 1. Fixed table discussion-order/appearance-order mismatch (Section VI-B)
**Before:** In source order, the full-pipeline-ablation table (`tab:v25b_pipeline`) appeared *before* the checkpoint-progression table (`tab:v25b`) — but the prose discusses the checkpoint-progression table *first* ("Table~\ref{tab:v25b} shows direct-classifier F1 rising...") and the full-pipeline-ablation table *second* ("Full-pipeline ablation. Table~\ref{tab:v25b_pipeline} embeds..."). This produced **"Table IV" being referenced in prose before "Table III"** on the rendered page — the reader met the tables in the opposite order to how the text discusses them.

**Fix:** Swapped the source order of the two `table` environments so the checkpoint-progression table now compiles as Table III (matching its first mention in prose) and the full-pipeline-ablation table as Table IV (matching its second mention). No caption text, numbers, or table content changed — only physical/source position.

**Verification:** Recompiled; both auto-numbered captions now read Table III → Table IV in the same order the prose introduces them (confirmed via rendered page 5/6 PNGs). Page count unchanged (9 pages).

### 2. Fixed two figures with no prose introduction (violated "introduce before \ref" rule)
Programmatic label/ref-set comparison found two content figures whose `\label` was **never referenced anywhere in the prose** — meaning Fig. 4 and Fig. 5 appeared in the PDF with only a caption and no sentence pointing the reader to them, violating the required "introduce → show → interpret" rule and the explicit instruction that every figure must be introduced in prose before its reference first appears.

- **Fig. 4** (`fig_v25b_confusion_grid`, confusion matrix + decision-pie pair): added `(Fig.~\ref{fig_v25b_confusion_grid})` to the existing sentence about precision-dominated errors in Section VI-B ("Recall stays $\geq0.999$ throughout -- the cost is entirely precision, concentrated almost entirely in false positives rather than missed attacks (Fig. 4)."). This is exactly the sentence the figure illustrates, so no new claim was introduced — just a missing cross-reference.
- **Fig. 5** (`fig_carla_latency_simple`, CARLA + SUMO per-message latency traces): added `(per-message latency traces for both live surfaces in Fig.~\ref{fig_carla_latency_simple})` to the existing "Throughput/latency (final checkpoint)" sentence in Section VI-C, which already states the exact numbers the figure visualizes.

**Verification:** Recompiled; `\ref`/`\label` set-difference check confirms 0 broken references and both figures are now referenced in prose before the reader would encounter them on the page. Page count unchanged (9 pages).

### 3. Removed a stray duplicate label (no visible effect, pure cleanup)
Fig. 5's float environment carried **two** `\label`s (`fig_carla_latency_simple` and `fig_sumo_stage`) pointing at the same figure — a leftover from an earlier edit. `fig_sumo_stage` was never referenced anywhere in the document (confirmed by ref/label diff), so it was dead weight, not a duplicate-definition error (LaTeX did not flag it, since the two label *strings* differ). Removed the unused second label for cleanliness; the figure's real, used label (`fig_carla_latency_simple`) is untouched.

## What was NOT changed
- No figures, tables, or appendix content added or removed.
- No experimental results, metrics, equations, dataset descriptions, or scientific claims altered. The only prose edits were the insertion of two short parenthetical figure cross-references into sentences whose content already matched the figure exactly (no new claims).
- No figure was resized (all were already at the smallest size that keeps labels/legends/annotations readable — verified visually at 100dpi render for every figure).
- No table font/column width was changed (already IEEE-appropriate; `\scriptsize` + `\tabcolsep=3pt` on Table VII was already the minimum needed for that 5-column wide table, not touched).
- No `\vspace`, manual page breaks, or other brittle positioning hacks were added or removed; only ordinary float reordering (`[t]` placement, unchanged) and prose text.

## Redundant-visual review
- **Fig. 2 panel B (per-category recall on v2.5b) vs. Fig. 3 (per-category confidence-distribution boxplots on v2.5b).** Both use STBV-Bench v2.5b attack categories as their x-axis, which could look redundant at a glance.
  - **Recommendation: KEEP both.** They are not communicating the same information: Fig. 2B is a "does each attack category get near-ceiling recall" summary bar chart (a coarse, near-constant metric, as the paper's own text acknowledges: "Recall alone does not explain which kinds of semantic attack remain hardest... mean confidence differs only modestly across categories"), while Fig. 3 is the fine-grained confidence-distribution view that the prose explicitly introduces *because* the recall/mean-confidence summary in Fig. 2B is insufficiently informative ("Fig. 3 instead plots each category's full real confidence distribution and asks how many individual messages are genuinely ambiguous, not merely how many are eventually missed"). The manuscript already frames the second figure as deliberately answering what the first cannot — this is a documented complementary pair, not accidental duplication.
- **Fig. 5 (CARLA+SUMO per-message latency traces) vs. Fig. 6 (SUMO-vs-CARLA per-stage latency bars).** Also share a topic (deployment latency) and adjacent placement.
  - **Recommendation: KEEP both.** Fig. 5 shows per-message latency *over time/index* on each surface independently (revealing scenario-group plateaus in CARLA and a stable band in SUMO); Fig. 6 decomposes latency *by pipeline stage* to show which stage dominates on each surface. These are different units of analysis (temporal trace vs. stage attribution) supporting different claims in the text (scenario-dependent plateaus vs. bridge-sync-vs-B3-inference bottleneck attribution) — no overlap in information content.
- No other figure/table pair was found to communicate near-identical information.

## Verification checklist
- [x] Compiles cleanly: `pdflatex` twice, 0 errors, "Output written on stbv_paper.pdf (9 pages, ...)" both before and after.
- [x] 0 undefined references (`grep -i "undefined" ` on final log: no matches).
- [x] 0 duplicate/multiply-defined labels (`grep -i "multiply defined"`: no matches; and every `\label` in the source is now unique with each figure/table having exactly one label).
- [x] 0 broken references: programmatic `\ref` vs. `\label` set-difference is empty.
- [x] All content figures and tables are referenced in prose (fixed 2 that were not — see Change #2).
- [x] No orphan captions, no missing floats, no stray blank regions — confirmed by rendering every one of the 9 pages to PNG and visually reviewing each.
- [x] No scientific/numeric changes: the only prose edits were two short parenthetical figure cross-references restating existing sentence content; the only structural edit was reordering two existing `table` float environments (identical table content/captions); one unused duplicate `\label` was removed.

## Final visual-quality assessment
The paper reads as one coherent story end-to-end: introduction states the gap → related work positions it (Table I right after the gap paragraph) → threat model scopes it → architecture explains the mechanism (Fig. 1) and its motivation (Fig. 2) → methodology sets up the evaluation → Results proceeds RQ-by-RQ with each table/figure immediately following its setup paragraph and immediately preceding its interpretation (ITE-Bench: text→Table II→finding→RQ1 answer; v2.5b: text→Table III→Table IV→text→Fig. 3→Fig. 4→Table V→takeaway; deployment: text→Table VI→text→Table VII→text→Fig. 5→Fig. 6→RQ4 answer) → Discussion synthesizes limitations and trade-offs → Conclusion closes the loop → appendices supply reproducibility detail without cluttering the main argument. Page 6 (checkpoint tables + confidence boxplot + confusion/pie pair + baseline table) is float-dense by necessity — it is the paper's most data-heavy subsection (RQ2) — but the fixed appearance-order now matches the reading order column-by-column, and thinning it further would require cutting scientific content or spreading it across a 10th page, both disallowed. No brittle spacing hacks were introduced or needed.
