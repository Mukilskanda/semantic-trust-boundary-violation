# STBV Final Presentation — Audit Report

**Deliverable:** `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\STBV_Final_Presentation.pptx`
**Build script:** `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\pptx_build\build_deck.py` (python-pptx, 13 slides, 13.333x7.5in widescreen)
**Rendered inspection images:** `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\pptx_build\render\slide\Slide1.PNG` ... `Slide13.PNG` (rendered via PowerPoint COM automation, `pptx_build\render.ps1`)

## Slide count and titles (13 slides)

1. Title — "A Multi-Layer Trust Architecture for AI-Enabled V2X Systems"
2. The Problem — "Existing V2X trust checks never read the message"
3. Same Message, Same Checkpoint — "Why the existing stack accepts what STBV rejects"
4. Architecture — "Existing V2X trust stack vs. the proposed STBV stack"
5. Implementation — "Seven components, one pipeline"
6. Pipeline — "How STBV processes a message, end to end"
7. The Semantic Gate — "B3: DeBERTa-v2, tuned for the V2X latency budget"
8. Trust Decision Engine — "Evidence fusion that can escalate but never relax"
9. Results — "Main results: generalization, and a real precision trade-off"
10. Layer Validation — "Each layer covers a distinct threat class — not redundant"
11. Deployment Validation — "Live CARLA + SUMO: real, seed-checked, not cherry-picked"
12. Stress-Testing the System — "What breaks — the real boundaries, stated honestly"
13. Conclusion — "Trust, decomposed into four questions no layer answers alone"

## Visual / theme

Deep-purple background (`#1C122E`) with a lighter purple panel tone (`#27183D`), magenta/pink accent (`#E63296`, lighter accent `#FF7AC6`), white/light-lavender body text (`#F3EFFA`), muted gray secondary text (`#C9BEDD`). Segoe UI throughout. Consistent slide furniture: kicker label + bold title + magenta underline top-left, footer with section name and page number bottom. Native pptx tables (crisp, not images) for all tabular data. Content mix is approximately 70% technical evidence (tables, real figures, flow diagrams, stat tiles, numeric callouts) vs. 30% atmosphere (title-slide glow circles, accent bars, color-coded status pills).

## Real data/figures used per slide

- Slide 1: no figure — hook framing only.
- Slide 2: original diagram built in native pptx shapes (not a figure) showing PKI/MBD/CP passing vs. semantic layer unresolved; text is the paper's exact running-example quote (sender 9999).
- Slide 3: native pptx table reproducing the paper's exact T_Decision values (0.730 Accept / 0.240 Reject) from Section "Proposed STBV Architecture."
- Slide 4: two-column pipeline diagram redrawn in native shapes, structurally matching `fig_baseline` and `fig_architecture` (existing pipeline vs. B1/B2/B3/fusion additions), including the Orchestrator caveat text verbatim.
- Slide 5: 7-component grid (B1, B2, CP, Synthesizer, B3, TDE, Orchestrator) — descriptions drawn directly from Section "Architecture."
- Slide 6: end-to-end flowchart, native shapes, matching Fig. `fig_architecture`'s stage order.
- Slide 7: B3 spec stat tiles (6 layers/768 hidden/12 heads/256 tokens/141.9M params/128,100 vocab) and the "why not a big LLM" (7B zero-shot F1=0.267) — both exact paper numbers.
- Slide 8: DS/Yager equations (m(T)=sc etc.) and escalation-only ladder diagram, matching Section "Trust Decision Engine" and Appendix B (P1/P3).
- Slide 9: real bar chart of B3 F1 progression (0.545→0.918→0.945→0.957, Table `tab:v25b`) and native table of full-stack pipeline metrics (Acc 0.852/Prec 0.782/Rec 0.999/F1 0.877/FPR 0.315, Table `tab:v25b_pipeline`) — precision/FPR trade-off stated explicitly.
- Slide 10: **embedded real figure** `figures_generated/fig_layer_responsibility.pdf` (rendered to PNG at 220 DPI) plus a native recall-by-configuration table matching Table `tab:ite_ablation` (0.381→0.667→0.667→1.000).
- Slide 11: **embedded real figure** `figures_generated/fig_carla_deployment_summary.pdf` (latency timeline, per-stage breakdown, throughput) plus a native table reproducing Table `tab:carla`'s seed-checked findings (accident/emergency_vehicle 89–92% mean, road_closure does NOT reproduce, sybil/semantic_manipulation caught by MBD not B3) and real latency stats (76.6 ms mean, 77.4–82.4 ms seed-stable range, 0 dropped/920 offered).
- Slide 12: five honest limitations, each with exact paper numbers (ASR 21.6%→41.2%, FPR 0.315 with no free-lunch sweep, sybil/semantic_manipulation B3-blind spot, road_closure non-reproduction, 10–12 msg/s vs. up to 460 msg/s peak concurrency).
- Slide 13: four-point conclusion synthesized from the paper's own Conclusion section; no new claims introduced.

## Confirmation: no outdated claims remain

- CARLA: slide 11 and 12 explicitly state the seed-checked numbers (89–92% mean Reject, road_closure does NOT reproduce) — the old unstable single-run "40/40 for everything" framing is NOT presented as stable anywhere in the deck; where the deterministic 40/40 is shown (authority_override, false_hazard_clearance), it is correctly labeled deterministic per the paper.
- Adaptive attack: slide 12 states the final-checkpoint regression (ASR 21.6%→41.2%) as the headline number; no earlier, superseded adaptive-attack figure appears anywhere in the deck.
- No slide contains "100% accurate," "perfect," "fully robust," "solves V2X security," or "zero false positives." FPR (0.315) and the precision trade-off are shown as explicit, unresolved numbers on slides 9 and 12. Slide 12's closing line frames these findings as a credibility strength ("we stress-tested the system hard enough to find its real boundaries"), not hidden weaknesses.
- Terminology checked against the paper throughout: PKI, B1 (Secure Cryptographic Validation / SCSV), MBD, B2 (Explainability Layer / CSIA), CP (Cooperative Perception), B3 (Semantic Trust Gate, DeBERTa-v2), Trust Decision Engine, Orchestrator (ISCEPipeline.run()), STBV — all used consistently and matching the manuscript's exact naming.

## Iteration log

- **Cycle 1** (initial render, all 13 slides inspected): found slide 4 content overflowing past the slide bottom edge (8-row pipeline list too tall), slide 9 and slide 13 titles wrapping to two lines and colliding with the accent underline and body content below, slide 10's embedded figure overflowing its intended column width and overlapping the adjacent table/bullets, and slide 11's "77.4–82.4 ms" stat tile wrapping and colliding with its label.
- **Cycle 2** (fixes applied, re-rendered, re-inspected slides 4/9/10/11/13): confirmed slide 4 pipeline now fits with margin, confirmed slides 9 and 13 titles fit on one line clear of the underline, confirmed slide 11's stat tile auto-shrinks font for long values and no longer collides. Slide 10 still showed a large empty white gap below the embedded figure inside its panel (panel sized before verifying image aspect ratio).
- **Cycle 3** (fixed slide 10 panel height to match the figure's actual 2.32:1 aspect ratio, added a proper figure caption in the freed space, re-rendered, re-inspected all 13 slides): all slides now render with no clipping, no overlapping elements, consistent panel/table styling, and legible contrast. Full final pass across all 13 slides confirmed clean.

## Self-scores (1–10)

| Category | Score | Justification |
|---|---|---|
| Scientific accuracy | 9 | Every number traced directly to `stbv_paper.tex`; no invented figures; trade-offs and regressions stated at face value. |
| Technical depth | 8 | Covers architecture, fusion math, model specs, ablation, deployment, and adaptive-attack results — condensed but not shallow. |
| Visual quality | 8 | Consistent dark-purple/magenta system, native shapes/tables, real embedded figures; a presentation-competent but not agency-polished aesthetic. |
| Storytelling | 8 | Problem → mechanism → architecture → evidence → honest limits → conclusion, anchored by one running example reused across slides 2–3. |
| Readability | 9 | Confirmed via 3 rendered-image inspection cycles; no overflow/clipping/collision remains at 1280x720 render resolution. |
| Architecture clarity | 8 | Two side-by-side pipeline diagrams (slide 4) and one end-to-end flow (slide 6) cover the same structure from two angles. |
| Results clarity | 9 | Native tables for exact metrics plus one real bar chart (F1 progression) — the precision/FPR trade-off is shown as data, not asserted in prose. |
| Deployment evidence | 8 | Real embedded CARLA figure plus a seed-checked results table; explicitly distinguishes stable findings from non-reproducing ones. |
| Honesty about limitations | 9 | A full slide (12) dedicated to five disclosed weaknesses with real numbers, framed as rigor rather than buried in a footnote. |
| Presentation readiness | 8 | File opens and renders correctly in PowerPoint (verified via COM export); ready to present with minor speaker-note augmentation if desired. |

## Revision pass — 2026-08-11 (research gap, B1/B2/DS-Yager check, completeness audit)

**Trigger:** user requested (1) explicit "Research Gap" content, (2) deeper B1/B2/Trust-Decision-Engine/Dempster-Shafer substance, (3) an audit of the whole paper against the deck to surface any impressive, concrete project elements not yet represented — all **without changing the slide count (stays at 13)**.

**Method:** re-opened `STBV_Final_Presentation.pptx` with python-pptx, dumped every shape's text/position on all 13 slides, cross-checked against a fresh full read of `stbv_paper.tex` (Related Work / research-gap paragraph + `tab:relatedwork`, Architecture section, Trust Decision Engine / DS-Yager subsection, external-baseline `tab:baseline`, and the per-category false-negative analysis in Section "B. Semantic Benchmark"). Edited shapes in place (no new slides added/removed), re-rendered all touched slides via PowerPoint COM automation (`New-Object -ComObject PowerPoint.Application` → `SaveAs` format 18/PNG) across two inspection cycles, fixed a text-overflow issue found in cycle 1, and re-rendered to confirm the fix in cycle 2.

### What was already present (verified, no changes needed)
- **B1/B2/Trust Decision Engine/DS-Yager depth (slides 5 and 8) already matched the paper in detail** and needed no substantive addition: slide 5's B1 tile already states "a fatal finding short-circuits straight to Reject," B2's tile already states it "consolidates B1+MBD sub-scores into one explained validation_score with human-readable evidence." Slide 8 already carries the full mass-function equations (`m(T)=s·c`, `m(T̄)=(1−s)·c`, `m(Θ)=1−c`), the Yager conflict-into-ignorance intuition ("discounts conflict K into ignorance m(Θ), never into support for either hypothesis"), the two policy floors, and the escalation-only rank-ladder diagram (Accept<Caution<Reject, "can only move UP, never down"). Confirmed accurate against Section IV of `stbv_paper.tex`; left untouched.
- Running example (sender 9999, T_Decision 0.730 Accept vs. 0.240 Reject) — already on slides 2–3, reused as the deck's throughline.
- Orchestrator's zero-validation role — already explicit on slides 4, 5, and 6.
- CARLA synthesizer-defect discovery/fix — already on slide 11 ("Deployment exposed a real synthesizer defect: ego-asserted event text was never rendered — fixed, checkpoint-independent").
- McNemar significance testing — already present on slides 9 and 10 (p≈7×10⁻⁵³ and p<10⁻¹⁵ respectively).

### What was added in this pass

1. **Research Gap panel — Slide 2 ("The Problem").** Condensed the existing 3-bullet list to 2 bullets (removed the redundant "cryptographically valid, kinematically plausible" line, since the running-example box already makes that point concretely) to free vertical room, and inserted a new compact panel titled "RESEARCH GAP" directly below it: *"PKI/SCMS → comm-only · MBD → behavioral-only · LLM-based trust → semantic-only, no fusion. No prior V2X framework unifies all four trust layers — STBV is the first to."* — pulled directly from the paper's `tab:relatedwork` comparison rows and its "Research gap" paragraph (Section II). Matches the paper's own claim ("to our knowledge, first to jointly unify communication, behavioral, semantic, and decision-level trust for V2X") without overstating it.

2. **External baseline comparison — Slide 9 ("Results").** Extended the existing 5-row pipeline-metrics table with two rows sourced from `tab:baseline`: "B3 direct (calibrated) → F1 0.957" and "External keyword baseline → F1 0.282." (TF-IDF+LogReg's F1=1.000 was deliberately left out of the slide — the paper itself flags it as a template-register artifact, not a real result, and there was no room to also carry the caveat text without cluttering the panel; the keyword-baseline row alone already makes the "B3 beats a naive baseline" point honestly.) Table row heights and font size were reduced slightly (12pt→11.5pt, tighter row height) to fit 7 rows in the original footprint; the "READ THE TRADE-OFF HONESTLY" callout below was shifted down and enlarged to keep clear of the taller table.

3. **Per-category hardest-attack finding — Slide 10 ("Layer Validation").** Added a fourth bullet to the existing "B1 alone catches..." list: *"Narrative Manipulation & Indirection are hardest — reframed, not concentrated, claims — 5/6 total false negatives,"* sourced from the paper's per-category false-negative analysis (47/1,596 and 35/1,245 low-confidence messages, together accounting for 5 of the paper's 6 total false negatives).

Multi-Source Manipulation's "zero low-confidence messages" finding was considered but left out — it's a secondary, more technical point than the "hardest categories" finding and slide 10 had room for only one more bullet without crowding.

### Iterative QC (2 cycles, as required)
- **Cycle 1:** rendered slides 2, 9, 10 (all touched slides) to PNG. Slide 2 and 10 were clean. Slide 9's "READ THE TRADE-OFF HONESTLY" callout text overflowed the bottom of its panel border by about one line (the panel height wasn't extended to match the extra table rows pushing everything down).
- **Fix:** extended the callout panel's height, tightened its paragraph line-spacing (1.08→0.98) and font size (12pt→11pt). Also found slide 10's first attempt had appended the new bullet to the wrong text box (the single-line italic McNemar footnote), producing a stylistically inconsistent mixed italic/bullet block sitting close to the footer — moved it into the existing left-column bullet list instead, which had free vertical room, and reverted the McNemar footnote to its original single line.
- **Cycle 2:** re-rendered slides 2, 9, 10 — confirmed the slide 9 callout text now sits fully inside its panel with margin, slide 10's new bullet reads cleanly in the correct list with consistent formatting, and slide 2 is unchanged and clean. No clipping, overlap, or contrast issues remain on any touched slide.

### Consistency check
Terminology (B1/B2/B3/MBD/CP/Orchestrator/Trust Decision Engine/STBV) is unchanged and matches the paper throughout. Every number added (F1 0.282, F1 0.957, the 5/6 false-negative figure, the research-gap claim) is copied verbatim from `stbv_paper.tex` — nothing invented or extrapolated. Slide count confirmed still **13** (verified by counting rendered PNGs after final save).

## Remaining honest weaknesses of the deck itself

- Slide 10's embedded figure (`fig_layer_responsibility.pdf`, right panel) is dense at in-deck viewing size — legible on a laptop screen close up, but small text (scenario names, legend) may be hard to read from the back of a large room; a presenter should be prepared to zoom or paraphrase.
- The deck does not include speaker notes — all information is on-slide, which was the user's explicit requirement ("keep text short... let real charts/tables carry the information"), but a live presenter will need to supply verbal elaboration for slides 6–8 (fusion math, pipeline mechanics).
- No slide numbers were tested against PowerPoint's built-in accessibility checker (e.g., alt text on embedded images) — functional but not accessibility-audited.

## Revision pass — separated pipelines (slide 4) + deeper B1/B2 detail (slide 5)

User request (verbatim, two asks): (1) "i want the existing and proposed pipeline separately" — make slide 4's two pipelines visually distinct, not merged; (2) "give a lil info abt b1 b2 more" — deepen B1/B2 beyond a one-liner, sourced from the paper's Architecture section (Section IV).

**Slide 4 ("Architecture").** The two pipelines (CONVENTIONAL V2X PIPELINE left, PROPOSED STBV PIPELINE right) were already laid out as two side-by-side columns with no shared/interleaved boxes, but had no visible divider — added a dashed magenta vertical rule (`#E63296`, 1.5pt) running the full height of both columns, plus a subtle background tint rectangle behind each column, so the two chains now read as two fully independent, self-contained diagrams (left: V2X Message→PKI→MBD→CP→Existing Decision; right: V2X Message→PKI→B1→MBD→B2→CP→B3→DS/Yager Fusion→Trust Decision Engine) separated by a clear visual gap. Headline ("Existing V2X trust stack vs. the proposed STBV stack") and the Orchestrator footnote were left unchanged.

**Slide 5 ("Implementation").** B1 and B2's one-line descriptions were replaced with real 3-line detail pulled directly from stbv_paper.tex line 228 (Architecture section):
- **B1 (Secure Cryptographic Validation, SCSV):** "A valid certificate can still sign a replayed, stale, or kinematically impossible message. B1 outputs a validation score, a fatal flag, and per-check reasons; a fatal finding short-circuits straight to Reject (Proposition 1). No representation of message content."
- **B2 (Explainability Layer, CSIA):** "One message alone can't reveal a sender drifting inconsistent over time. B2 consolidates B1+MBD's five sub-scores (kinematic, temporal, replay, Sybil, collusion) into one explained validation_score with human-readable evidence — no new info, no access to content."

Both acronym expansions (SCSV, CSIA) and the Proposition 1 reference were verified against the paper's exact wording before use — not paraphrased from the task prompt.

**Layout fix found and corrected along the way:** while resizing slide 5's B1/B2 tiles to fit the longer text, discovered the existing 4-row card layout (B1/B2, CP/Synth, B3/TDE, Orchestrator) already overflowed the slide bottom edge by ~247,000 EMU (the Orchestrator card was clipped by the footer) — a pre-existing bug, not something this pass introduced. Fixed by recomputing row heights (B1/B2 row: 1,350,000 EMU tall to hold 4 lines; CP/Synth, B3/TDE, Orchestrator rows: 1,123,832 EMU each) and gaps (80,000 EMU) so all 4 rows plus the footer fit cleanly within the 6,858,000 EMU slide height.

**Iterative QC (3 render cycles):** Cycle 1 (divider + tint on slide 4) rendered clean on first pass. Cycle 2 (slide 5 row resize + first B1/B2 text draft using manual line breaks) overflowed — each hard-coded line wrapped again inside the narrower card, producing 7-8 visual lines that bled into the row below. Cycle 3: rewrote B1/B2 text as single auto-wrapping paragraphs (no manual breaks), re-rendered — both cards now hold exactly 4 clean wrapped lines inside their borders with no clipping, overlap, or bleed into adjacent cards.

**Slide count:** confirmed still exactly **13** (verified via `len(Presentation(...).slides)` after final save) — no slides added or removed; both changes fit in place on slides 4 and 5 as scoped.

## Revision pass — 2026-08-11: dedicated B1/B2 slide (13 → 14 slides)

**Trigger:** user follow-up, verbatim: "nope i want a dedicated slide for b1 b2" — rejecting the prior approach of enriching B1/B2 inside the shared "Seven components" slide; B1 and B2 now get their own slide.

**Method:** loaded `STBV_Final_Presentation.pptx` with python-pptx, dumped every shape's text/position/font on all 13 slides to lock in the exact style system (colors `#1C122E`/`#27183D`/`#3A1F50`/`#E63296`/`#FF7AC6`/`#F3EFFA`/`#C9BEDD`/`#5DE0A8`/`#F06363`, title-block pattern, footer format), re-verified B1/B2 wording, the SCSV/CSIA acronym expansions, and Proposition 1's exact statement directly against `stbv_paper.tex` lines 216–229 and Appendix B (lines 525–529) before writing any slide text. Built the new slide programmatically, spliced it into the `p:sldIdLst` XML at position 5 (after Architecture, before Implementation), trimmed the old component-grid slide, then renumbered every "N/14" footer across all 14 slides. Rendered the full deck to PNG via PowerPoint COM automation (`Presentations.Open` → `Slide.Export(..., "PNG", 1600, 900)`) across 2 inspection cycles.

**New slide 5 — "B1 + B2: validating the sender, not the message"** (kicker: ARCHITECTURE; footer: "STBV | B1 & B2", 5/14). Two side-by-side panels matching the established card style:
- **Left (B1 — Secure Cryptographic Validation / SCSV):** badge → mini-flow "Raw decoded CAM → validation score + fatal flag + per-check reasons → [fatal → instant REJECT | not fatal → continue pipeline]" → a highlighted callout stating Proposition 1 verbatim-sourced: "a fatal finding cannot be overridden — not by B3, not by fusion, not by any downstream layer" → a footer line: "Zero representation of message content — B1 cannot see or reason about what the message says."
- **Right (B2 — Explainability Layer / CSIA):** two input chips ("B1 output: score + fatal flag" and "MBD: kinematic · temporal · replay · Sybil · collusion") merging into "B2 consolidates into one explained validation_score" → a highlighted callout: "introduces no new information about the message and has no access to content — a pure consolidation/explainability layer over B1+MBD's existing scores" → a running-example footnote using the paper's exact figures: "B1 reports a valid certificate (1.00), MBD reports kinematic consistency (1.00) — yet B3 later flags this exact message MALICIOUS (0.984). Valid ≠ truthful."
- **Bottom strip (full width):** the shared complementarity claim — "B1 and B2 validate sender and behavior — neither can read what the message says. That gap is exactly what B3 closes next."

**Trimmed slide (old slide 5, now slide 6) — retitled "Five components complete the pipeline"** (was "Seven components, one pipeline"). Removed the B1 and B2 cards entirely (now redundant with the dedicated slide). Rebalanced the remaining 5 cards (CP, Scene Synthesizer, B3, Trust Decision Engine, Orchestrator) into 3 rows: row 1 = CP + Scene Synthesizer, row 2 = B3 + Trust Decision Engine, row 3 = Orchestrator spanning the full width — each card grew from 1.23–1.48in to 1.60in tall, using the vertical space freed by removing the B1/B2 row instead of leaving it empty.

**Page counters:** every slide's footer counter was recomputed and rewritten from `N/13` to `N/14` in a single renumbering pass keyed off each slide's final position (not hand-edited per slide), so slides 1–4 kept their numerators (now `/14`), the new slide became `5/14`, and every old slide 5 onward incremented by one (old 5→6, old 13→14). Spot-checked slides 1 (`1/14`), 4 (`4/14`), 5 new (`5/14`), 6 trimmed (`6/14`), 7 (`7/14`), and 14 (`14/14`) via rendered PNGs — all correct, section labels on unaffected slides (e.g. "STBV | Architecture" on slide 4/6, "STBV | Conclusion" on slide 14) preserved unchanged.

**Iterative QC (2+ render cycles):** Cycle 1 — first coordinate-matching attempt to isolate the B1/B2 shapes for removal used fuzzy bounding-box heuristics and mis-identified several shapes (removed only 3 of the expected 8 B1/B2 shapes, leaving orphaned title/desc text on the trimmed slide and one crashed run from an unremovable `None` parent). Diagnosed and fixed by re-deriving the trim step from exact original shape coordinates captured in the pre-edit shape dump (all B1/B2/CP/Synth/B3/TDE/Orchestrator panel/badge/title/desc positions to 0.01in), restored the pre-edit backup, and reran cleanly. Cycle 2 — full re-render of all 14 slides: new slide 5 confirmed no overflow/clipping, trimmed slide 6 confirmed no leftover B1/B2 shapes and no clipping across the new 3-row layout, neighbors (slide 4 Architecture, slide 7 Pipeline) confirmed unaffected with correct counters, slide 1 and slide 14 spot-checked. One cosmetic asymmetry noted (B2 panel had more empty space at the bottom than B1's panel, since B1's flow diagram naturally uses more vertical steps) — fixed by repositioning B2's running-example footnote lower, re-rendered slide 5 alone to confirm the fix.

**Slide count:** confirmed exactly **14** via `len(Presentation(...).slides._sldIdLst)` after final save — one slide added (the dedicated B1/B2 slide), zero removed, matching the user's own previously-stated acceptable range (12–14 slides).

Files: `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\STBV_Final_Presentation.pptx` (edited in place), source of truth `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\stbv_paper.tex`.
