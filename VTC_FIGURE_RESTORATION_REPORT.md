# VTC2027 Figure Restoration Report

Scope: `papers/stbv_paper_vtc2027.tex` only. This is a figure-restoration and layout pass — no results, claims, or numbers were touched.

## Original figure inventory (`papers/stbv_paper.tex`)

The original manuscript contains 6 `\begin{figure}` float environments, rendering 7 distinct image panels (2 are TikZ diagrams with no backing image file, 4 embed `figures_generated/*.pdf` images, one of which is itself a 3-panel combination and another a 2-panel combination):

| # | Label | Type | Panels | Purpose |
|---|---|---|---|---|
| 1 | `fig_architecture` | TikZ | 1 | Conventional V2X stack (PKI/MBD/CP) vs. STBV's additions (B1/B2/B3/fusion/decision) |
| 2 | `fig_layer_responsibility` | Image | 1 (2 sub-plots in source PDF) | ITE-Bench per-layer recall contribution + live-CARLA decision split |
| 3 | `fig_methodology_pipeline` | TikZ | 1 | Benchmark → training → eval-surfaces → results pipeline |
| 4 | `fig_attack_family_v25b` | Image | 1 | Per-category confidence-distribution boxplots, v2.5b |
| 5 | `fig_v25b_confusion_grid` | Image, 3-up | 3 (confusion matrix, decision pie, PR curve) | Core quantitative result: FN/FP breakdown, decision split, PR curve |
| 6 | `fig_carla_latency_simple` | Image, 2-up | 2 (per-message CARLA latency, per-stage latency comparison) | Where the 76.6 ms mean decision latency comes from |

## Restoration decision

**All 6 original figures (7 panels) are restored** — exceeds the 6-of-7 minimum and meets the 7/7 preference.

| Figure | Pre-restoration status | Action |
|---|---|---|
| `fig_architecture` | Present | Kept unchanged |
| `fig_methodology_pipeline` | Removed | Restored verbatim (TikZ), placed at the top of Section V (Methodology) |
| `fig_layer_responsibility` | Removed | Restored verbatim, placed in Section VI-A (Layer Validation / RQ1), immediately after the McNemar paragraph it visualizes |
| `fig_attack_family_v25b` | Removed | Restored verbatim, placed in Section VI-B (Semantic Validation / RQ2), at the sentence discussing Narrative Manipulation/Indirection difficulty |
| `fig_v25b_confusion_grid` | Removed | Restored verbatim as the original 3-panel `figure*`, placed in Section VI-B at the sentence stating FN/FP/AUC-PR |
| `fig_carla_latency_simple` (+ `fig_stage_latency_compare`) | Removed | Restored verbatim as the original 2-panel figure, placed in Section VI-C (Deployment) at the latency paragraph |

No figure was redrawn, resized beyond its original `\linewidth`/`\textwidth` fractions, or re-cropped. Captions are the original captions, trimmed only of cross-references to tables/sections that no longer exist in the compressed structure (e.g., a reference to a since-removed appendix table was replaced with the equivalent inline number).

## Combination decisions

No new combinations were created. The original document had already combined the confusion matrix + decision pie + PR curve into one `figure*`, and the two latency plots into one `figure`. Those combinations were preserved as-is rather than split apart or merged further, per the instruction to keep the "latest deliberately redesigned" grouping.

## Removed figures

None remain removed. 6/6 original figure environments (7/7 image panels) are present in the restored draft.

## Layout changes

Each figure was inserted at the first point in the compressed prose where its content is discussed, following the paper's existing narrative order (Architecture → Methodology → Layer Validation → Semantic Validation → Deployment). No figure was left more than one paragraph away from its discussion. Every restored figure has a unique label, a `Fig.~\ref{...}` citation in the body text, and sequential numbering (Fig. 1–6, matching the original's 6-figure structure).

Two pre-existing (non-figure-related) bugs in the compressed draft were fixed as part of this pass since they surfaced during compilation:
- `\label{sec:adaptive}` was missing from the adaptive-attack paragraph, leaving `Section~\ref{sec:adaptive}` undefined in the Threat Model. Fixed by attaching the label to the correct paragraph.
- An overfull-hbox in the Yager-combination `align` block (Eq. 2–3) was fixed by breaking the multi-term line the same way the original 12-page manuscript did.

## Page count

- Before restoration: 6 pages
- After restoration (all 6 figures / 7 panels reintegrated): **6 pages** (no growth)

This stays 1 page over VTC's free 5-page limit (1 paid overlength page, $100), same as before restoration, and is unchanged from — and well under — the 7-page hard maximum.

## Scientific integrity

Confirmed:
- No numerical value in any table, caption, or prose was changed.
- No plotted data was changed — every image file is the original `figures_generated/*.pdf`, referenced with an updated relative path (`../figures_generated/...`) only, following the earlier repository reorganization into `papers/`.
- No experimental result or claim was altered.
- Adaptive-attack robustness regression: still stated in Results VI-C and Discussion VII-A, unchanged.
- CARLA multi-seed variability (road closure non-reproduction, accident/emergency-vehicle Reject-majority): still stated in Table V and Section VI-C, unchanged.
- CP limitation (unpopulated event field, zero measured standalone contribution): still stated in Section IV, VI-A caption, and Limitations, unchanged.
- FPR trade-off (0.329 deployed FPR, no configuration-only fix): still stated in Limitations, unchanged.
- Limitations and Future Work sections: unchanged from the pre-restoration draft.

## Visual QA

The rendered PDF was compiled (`pdflatex`, two passes, zero errors, zero undefined references, zero overfull/underfull warnings beyond pre-existing minor line-fill warnings) and every one of its 6 pages was rasterized and visually inspected. Confirmed:
- All figures render at readable size with legible axis labels and legends.
- Captions are attached directly beneath their figures, no orphaning.
- No overlapping elements, no figures pushed into the references section, no awkward page breaks.
- The architecture diagram (Fig. 1) is unambiguous about existing-stack vs. proposed-addition shading.
- Multi-panel figures (Fig. 5, Fig. 6) keep each sub-panel legible at its assigned width.

## Final status

✓ 6 of 6 original figure environments restored (7 of 7 image panels)
✓ Figures readable at their placed sizes
✓ Strategically placed adjacent to first discussion
✓ Existing multi-panel combinations preserved, no new collages created
✓ No data, values, or claims altered
✓ Major results remain visually supported, not table/prose-only
✓ Architecture figure clearly distinguishes existing stack from STBV's additions
✓ 6 pages total, within the 7-page hard limit
✓ 0 LaTeX errors, 0 undefined references, 0 duplicate labels
