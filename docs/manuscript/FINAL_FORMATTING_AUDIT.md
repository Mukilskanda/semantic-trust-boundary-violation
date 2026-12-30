# Final Formatting Audit

## Baseline verification (start of this pass)
- Compiled clean: 9 pages, 0 `! LaTeX Error`, 0 `Undefined` references/citations.
- 3 pre-existing overfull `\hbox` warnings: Table VII (Live CARLA, 85.5pt), Limitations paragraph (2.1pt), P1/P3 proof-sketch paragraph (4.9pt). The task brief's claim of "0 overfull boxes verified this session" did not match what a fresh `pdflatex` run showed at the start of this pass — noted here as a factual discrepancy, not silently corrected by assumption.

## Fixes applied this pass

1. **Table VII (Live CARLA) overfull box — 85.5pt → 0pt.**
   `\footnotesize` → `\scriptsize`, `\tabcolsep` tightened to 3pt, "Caution/Accept" column shortened to "Other" with an explanatory footnote, repeated "(MBD)" inline annotations replaced by a single footnoted `$^\ast$`. All numeric values unchanged.

2. **Figure caption style consistency.**
   4 of 6 figures used a bold takeaway lead-in; the CARLA/SUMO latency pair and the per-stage latency bar chart did not. Added matching bold lead-ins to both, restating (not adding) content already present later in the same caption. All figure captions now follow one convention; all table captions already followed a separate, internally consistent plain-title convention (verified, left as-is — mixing figure-style bold leads into table captions would be a bigger, unrequested layout change).

3. **Architecture figure (Fig. 1) vertical compaction.**
   `node distance` 7mm/5mm → 4.6mm/5mm, box `minimum height` 7.5mm → 6.2mm, two oversized inter-node gaps (11mm, 9mm) → (7mm, 6mm), arrowhead scaled down proportionally. No box text, label text, or structural connections changed. Purely a whitespace/geometry reduction as explicitly requested by Task 1.

## Checked, found consistent, no change needed
- Decimal precision: all six results tables (II–VII) use 3 decimal places for Acc./Prec./Rec./F1/FPR/AUC uniformly.
- Bold-row convention: every table bolds exactly its best/headline configuration row (Full STBV, Hard-mined checkpoint, B3 (direct)), consistently.
- Section/subsection lettering: Results subsections are labeled A/B/C matching the RQ1/RQ2/RQ3–4 structure stated in the Results intro paragraph; no duplicate titles or lettering found.
- Notation: $T_{Decision}$, $\tau_H/\tau_L$, $m(\cdot)$, rank() notation used consistently across Sections IV and Appendix B; no competing notation for the same quantity found.
- Capitalization: section headings, table captions, and the abstract's use of "Accept/Caution/Reject" as the fixed decision-label vocabulary are consistent throughout.

## Page-count impact of this pass
- Baseline: 9 pages (502,850 bytes PDF).
- After all edits: 9 pages (511,544 bytes PDF) — page count unchanged; byte-size delta is from the tightened Table VII columns and footnote text, not new content/pages.
- Verified via two full `pdflatex` compiles after each substantive edit (5 compile cycles total this pass), each checked for `Output written`, `! LaTeX Error`, `Undefined`, and `overfull`.

## Remaining, deliberately not touched
- Two sub-5pt overfull boxes in dense `\texttt{}`-heavy Discussion/Appendix prose (see FINAL_PRESENTATION_REVIEW.md, "Discovered-but-not-applied"). Invisible at print resolution; fixing would require rewording frozen scientific text, which is out of scope for a presentation-only pass.
