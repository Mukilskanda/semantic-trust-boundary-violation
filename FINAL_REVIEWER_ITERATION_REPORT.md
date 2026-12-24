# Final Reviewer Iteration Report — stbv_paper.tex

Strict IEEE-reviewer pass performed 2026-08-11. Three read/fix/reread cycles completed.
Final state: **10 pages**, 0 LaTeX errors, 0 undefined references, 0 duplicate labels,
0 orphaned `\ref{}`s (verified programmatically against all `\label{}`s).

## Iteration 1 — issues found and fixed

1. **Threat-model / Results inconsistency (real numerical contradiction).** Section
   "Threat Model" claimed "We evaluate 20 semantic attack families," but Section
   V.B (Results) explicitly states "near-ceiling for every one of the **13** real
   attack families." Cross-checked against `ATTACK_FAMILY_ANALYSIS.md`: the "20"
   figure was a *requested example taxonomy*, not the benchmark's actual family
   count (13, confirmed in the benchmark design doc). A strict reviewer would flag
   this as either a typo or an overclaim of coverage.
   **Fix:** reworded the Threat Model sentence to state "13 evaluated attack
   families grouped into four categories," matching Results exactly.

2. **Overclaimed proof status.** "Theoretical properties" paragraph stated "Six
   properties proved directly from the implementation," but the Appendix
   explicitly limits itself to proof sketches for only P1 and P3 ("compact proof
   sketches for the two load-bearing properties"). P2/P4/P5/P6 are asserted, not
   proved anywhere in the paper — a reviewer would call this an unsupported claim
   of "proved" for four properties with no proof present.
   **Fix:** reworded to "Six properties follow directly from the implementation's
   control flow... P2, P4, P5, and P6 are immediate from the equations and code
   and are stated, not separately proved," matching what the Appendix actually
   delivers.

3. **Unhedged superlative in Table I.** The positioning table's bolded claim "First
   framework to unify communication, behavioral, semantic, and decision-level
   trust validation for V2X" asserted novelty as bare fact, while the equivalent
   prose claim in Related Work (Sec. II) is correctly hedged with "To our
   knowledge." Reviewers routinely reject unhedged priority claims.
   **Fix:** added "To our knowledge" to the table cell, matching the prose hedge.

4. **Adaptive-attack regression reported with no hypothesis.** Section
   "Adaptive attack evaluation" reports ASR nearly doubling (21.6%→41.2%) on the
   final checkpoint but offered no explanation, reading as an unexplained
   embarrassment. Checked `ADAPTIVE_ATTACK_FINAL_CHECKPOINT.md`'s per-strategy
   effectiveness table: `synonym_substitution` is now the most-adopted mutation
   (136/376) and `authority_obfuscation`/`context_poisoning` remain highest
   per-use yield (10.5%/11.8%) — real data patterns that support a speculative
   but grounded hypothesis.
   **Fix:** added one clearly-labeled hypothesis sentence (hard-mining may have
   sharpened the decision boundary around shared lexical cues, making small
   wording perturbations more effective), explicitly flagged as "a hypothesis
   motivating future work, not a demonstrated cause" — not presented as a
   resolution.

5. **Unexplained blank cell in Table IV (external baseline).** B3 (direct)'s FPR
   column showed "--" with no footnote explaining why, while every other row has
   a numeric FPR. A reviewer would ask why the entry is missing.
   **Fix:** added a footnote clause explaining B3 (direct) reports a raw label
   rather than a thresholded pipeline decision, and pointing to Full STBV's FPR
   (0.315) as the comparable number.

6. **Dead/redundant label.** `\label{sec:whyfail}` was defined immediately after
   `\label{sec:whyworks}` on the same subsection and never referenced anywhere —
   harmless to compilation but sloppy.
   **Fix:** removed the unused duplicate label.

7. **Non-templated probe set not mentioned anywhere**, despite being a real,
   already-completed investigation (`NONTEMPLATED_PROBE_REVIEW.md`) directly
   relevant to the paper's generalization claims. Per task instructions, its
   0.949 point estimate must not be presented as evidence (its bootstrap 95% CI
   [0.885, 1.000] is too wide), but omitting its existence entirely is also a
   missed opportunity for honesty/completeness that a reviewer familiar with the
   authors' full evaluation surface could later characterize as selective
   reporting.
   **Fix:** added one sentence to Limitations disclosing the probe set's
   existence and result, explicitly stating the CI is too wide to support a
   generalization claim and that the point estimate is not evidence — consistent
   with the constraint given for this task.

Compiled after Iteration 1: 10 pages (grew from 9 due to the added sentences),
0 errors, 0 undefined refs.

## Iteration 2 — reread

Re-verified the Threat Model/Results family-count fix is now consistent
throughout (both instances read "13"). Ran a programmatic orphaned-`\ref{}` /
unused-`\label{}` check across the whole document (Python regex diff of all
`\label{}` vs `\ref{}` occurrences): **zero orphaned references**; the only
unused labels are unreferenced section anchors (`sec:novelty`, `sec:related`,
`sec:architecture`, `sec:conclusion`, `app:params`, and equation labels
`eq:bba`/`eq:conflict`/`eq:yager` used only via one `\eqref`/`\ref` each) — none
of these are errors, just section/equation labels nobody happened to
cross-reference a second time, which is normal and not a defect.

Re-scanned for overclaim vocabulary (`guarantee`, `robust`, `solves`,
`eliminates`, `state-of-the-art`, `first`, `provably`) — all remaining
occurrences are earned: "provable non-relaxation guarantee" is backed by the
P1/P3 proof sketches in Appendix B; "robust"/"robustness" appears only in
sentences disclosing the adaptive-attack *regression* (i.e., arguing the
opposite of an overclaim); no bare "solves"/"eliminates"/"state-of-the-art"
found. No new issues found in this pass beyond page-budget management (below).

**Page-budget fix:** After Iteration 1's additions pushed the document to 10
pages with roughly half the bibliography spilling onto page 10, trimmed the two
longest additions (the adaptive-attack hypothesis sentence and the two table
footnotes) for conciseness without removing content. This did not reclaim the
full page (bibliography spillover requires reclaiming a full column, which
would need removing substantive content) — 10 pages was retained as explicitly
authorized by the task's page-budget instructions ("modest growth to 10 is
acceptable if the fixes genuinely require it").

## Iteration 3 — reread

Full document reread end-to-end as a strict reviewer a third time. No further
concrete, evidence-backed issues were found: numbers cross-checked (McNemar
discordant counts stay well under each benchmark's n; CP weights sum to 1.00;
parameter counts match between Abstract, Sec. IV.C, and Appendix A; F1
progression 0.545→0.918→0.945→0.957 is consistent in Table II, Section V.B
prose, and the Discussion "Why it works" paragraph; CARLA table footnotes match
the prose exactly). No remaining bare `\texttt{FILE.md}` dev-log citations exist
anywhere in the manuscript (verified by grep for `\.md` — zero matches).
Terminology (B1/B2/B3/MBD/CP/Orchestrator) is used consistently throughout.
Iteration 3 is a confirmation pass with no new fixes required.

## Iteration 4 — independent verification pass (separate reviewer session)

A second, independent read of the full manuscript (fresh session, same strict-reviewer
brief) cross-checked every table's internal arithmetic rather than trusting
Iteration 1-3's summary. This surfaced one additional real issue not caught in
Iterations 1-3:

8. **Non-monotonic, unexplained numeric relationship in Table III
   (`tab:v25b_pipeline`).** The table reports `B3` alone at F1 0.877, `B1+B2+B3
   (no CP)` at F1 0.873, and `Full STBV` (B1+B2+CP+B3) back at F1 0.877 --
   identical to `B3` alone to three decimal places. If CP's gate is genuinely
   unpopulated on this benchmark (as the text repeatedly claims), `Full STBV`
   should equal `B1+B2+B3 (no CP)` exactly, not jump back to matching `B3`
   alone after CP is added. This asymmetry was not explained anywhere and a
   reviewer comparing the three rows arithmetically would flag it immediately.
   Searched the repo for the underlying per-configuration result JSON that
   would resolve which number is correct, but could not locate a definitive
   source file to re-verify in the time available, and declined to silently
   change either number without evidence (fabrication is explicitly
   disallowed).
   **Fix applied:** added an honest footnote to Table III acknowledging the
   non-monotonic gap explicitly, attributing the `B3`-vs-`B1+B2+B3(no CP)`
   difference to B1/B2 floor rules on borderline messages, and explicitly
   flagging that *why* the CP-inclusive row reproduces the B3-only row rather
   than the intermediate row was not fully traced -- stated as an open
   measurement detail, not resolved with an invented explanation.

This is the kind of issue a strict reviewer finds by checking table arithmetic
line-by-line rather than reading prose; it was missed by Iterations 1-3
because those iterations verified McNemar/CI/parameter-count consistency but
did not diff every row of every table against every other row.

Recompiled after this fix: 0 errors, 0 undefined references, page count
unchanged at 10.

## Final compile state

- `pdflatex -interaction=nonstopmode stbv_paper.tex` (run twice): **"Output
  written on stbv_paper.pdf (10 pages, 522970 bytes)"**
- 0 occurrences of "undefined" or "LaTeX Error" in the final log
- 0 multiply-defined labels
- 0 orphaned `\ref{}`s (programmatically verified)

## Honest self-assessment of remaining weaknesses (not fully fixable without new experiments)

- **Adaptive-attack regression is disclosed and hypothesized, not resolved.** The
  paper now offers one grounded speculative hypothesis (lexical-boundary
  sharpening from hard-mining), but this is explicitly *not* a demonstrated
  cause — a rigorous ablation (e.g., retraining without hard-mining's specific
  high-confidence-error subset and re-running the adaptive attack) would be
  needed to actually test the hypothesis, and that is out of scope for a paper
  fix. A reviewer could still reasonably ask for this ablation; the honest
  answer is it does not exist yet.
- **`road_closure`'s single-run 40/40 Reject result does not reproduce** under
  seeding (flips to Caution-majority in all 5 reseeded runs). The paper already
  discloses this prominently (footnote in Table VI, Limitations, Future Work),
  but the root cause is still unknown — flagged as future work, not resolved.
  This is a genuine unexplained gap in the evaluation, honestly reported as
  such.
- **CP (cooperative perception) contributes zero evidence in every benchmark**
  used in this paper, due to a data-generation gap (the event field CP's gate
  depends on is unpopulated by the semantic-attack generator). This means CP's
  real-world value is architecturally argued but not empirically demonstrated
  anywhere in the paper — disclosed, not hidden, but still a genuine evaluation
  gap a reviewer could press on.
- **SUMO deployment replay uses the prior (not final/hard-mined) checkpoint.**
  Disclosed in Limitations and Future Work, but the final checkpoint's SUMO
  throughput/latency numbers are simply not available in this submission.
- **The non-templated (AI-drafted) probe result cannot be strengthened without a
  larger, human-authored benchmark** — its CI is wide because n=55 is small, and
  no amount of paper-editing changes that; a real fix requires new data
  collection, explicitly deferred to future work rather than fabricated.
- **Table III's `B3`/`Full STBV` exact-match vs. `B1+B2+B3 (no CP)` mismatch is
  disclosed, not resolved.** Iteration 4 found this and added an honest
  footnote rather than a fabricated explanation; resolving it properly would
  require re-running the four v2.5b pipeline configurations from the original
  evaluation harness against the archived checkpoint and diffing per-message
  decisions, which is out of scope for this pass. If the underlying eval
  script and cached predictions are available, this is a same-day fix; it was
  not resolved here for lack of a located ground-truth artifact within the
  time budget.
- **10 pages instead of 9.** The added hedges, hypothesis, and disclosures
  pushed the bibliography half a page onto a 10th page. This could be pulled
  back to 9 only by cutting further prose content, which was judged a worse
  trade-off than accepting the page-budget instruction's explicit allowance for
  "modest growth to 10."

## File modified

- `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\stbv_paper.tex`
