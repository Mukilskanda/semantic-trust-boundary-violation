# VTC2027-Spring Final Submission Audit — `stbv_paper_vtc2027.tex`

## 1. Final Verdict

**SUBMISSION READY AFTER MINOR FIXES.**

One item cannot be resolved by editing and requires your decision: the author email addresses are placeholders (see §28). Everything else that could be objectively verified and mechanically corrected has been fixed.

## 2. Baseline vs. Final

| | Baseline (start of this audit) | Final |
|---|---|---|
| Pages | 6 | 6 |
| Figures | 6 | 6 (unchanged) |
| Tables | 5 | 5 (unchanged) |
| Sections | 8 (`\section`) | 8 |
| References | 20 defined, 20 cited, 0 orphaned | 20/20 |
| Compilation | 0 errors | 0 errors |
| Undefined refs | 0 | 0 |
| Duplicate labels | 0 | 0 |
| `??` in rendered PDF | 0 | 0 |
| Overfull hboxes | 0 | 0 |
| Underfull hboxes (cosmetic) | 18 | 18 (unchanged, no visual impact — verified by page-by-page render) |

No page-count regression occurred from the fixes made in this pass.

## 3. Compilation Status

Two-pass `pdflatex`, zero errors, zero undefined references, zero duplicate labels, zero `??` placeholders in the rendered text. Verified by extracting text from the compiled PDF and rendering every page to PNG for visual inspection (all 6 pages inspected directly, not inferred from log output).

## 4. Reference Status

20 `\bibitem` entries, 20 unique `\cite` keys used in the body — perfect 1:1 correspondence, no uncited references, no missing ones. Citation formatting is consistent (author, title, venue, year) throughout. I did not fabricate or complete any bibliographic field; all entries were already fully specified.

## 5. Scientific Consistency (Phase 2)

The paper's narrative arc is intact end-to-end: motivating example → STBV definition → threat model → layered architecture → formal fusion guarantee → four RQs each answered against a specific benchmark → Discussion that ties the RQs back into one defense-in-depth claim → Limitations that do not contradict any earlier claim → Conclusion that introduces no new results. I did not find a place where a reviewer could reasonably ask "why does this experiment prove your claim?" without the text already anticipating it (e.g., RQ1's claim of independent layer contribution is immediately backed by McNemar tests with zero reversals, not just the point estimates in Table II).

## 6. Numerical Consistency (Phase 7)

Cross-checked every headline number in the abstract against Results:

| Claim | Abstract | Results | Match |
|---|---|---|---|
| STBV-Bench v2.5b F1 | 0.957 | Table III, hard-mined direct | ✓ |
| ROC-AUC | 0.989 | Table III | ✓ |
| Fused recall / precision | 0.999 / 0.782 | Table III "Full STBV (fused, final)" row, Fig. 5 | ✓ |
| CARLA mean latency | 76.6 ms | §VI-C prose, Fig. 6 | ✓ |

**Important finding on the adaptive-attack numbers (Phase 11 as specified in your instructions):** your audit brief assumes the "final checkpoint" ASR is 41.2% (up from 21.6%). I checked this against the manuscript and the tracked 12-page source (`papers/stbv_paper.tex`). **41.2%/21.6% are not current results** — they are an earlier $n{=}51$ stratified-subsample finding that the paper itself explicitly reports as **not reproducing** at full pool ($n{=}80/81$): "Neither replicates at full pool... the original family-level attribution was an $n{=}51$ artifact." The verified, current numbers are **28.7% (hard-mined) vs. 24.7% (prior)**, Fisher's exact $p=0.60$ — not statistically distinguishable. The VTC draft correctly reports only the verified 28.7%/24.7% figures and does not mention the superseded 41.2%/21.6% finding at all. This is scientifically correct as written; I flag it only because your brief's premise (41.2%/21.6% as "the final checkpoint") does not match the source data, and I did not want to silently import a stale number to match that premise.

No other stale or mismatched numbers were found.

## 7. Architecture Audit (Phase 4)

Fig. 1 clearly separates existing V2X stack (light-shaded: PKI, MBD, CP, Adapters/Logging/APIs/Dashboard) from STBV's additions (darker, dashed-boundary: B1, B2, B3, DS/Yager fusion, Trust Decision Engine), with the Orchestrator's dotted boundary spanning both. Terminology is consistent between the figure, body text, captions, and tables (B1/B2/B3/MBD/CP/PKI used identically everywhere). No component appears in one place and silently disappears elsewhere.

**One naming gap found:** the acronym **CSIA** (B2's parenthetical name, "Explainability Layer (CSIA)") is never expanded into full words anywhere in the paper — not in this draft, and not in the original 12-page source either. Unlike "B1 (SCV)," where SCV plausibly maps onto B1's stated name "Secure Cryptographic Validation," CSIA's four letters do not obviously map onto "Explainability Layer." **I did not invent an expansion** (that would be fabrication) — flagging this for you to supply the correct expansion if CSIA has one, or to confirm it's an internal codename that's fine to leave as-is.

## 8. Benchmark Audit (Phase 8)

ITE-Bench ($n{\approx}9{,}900$), STBV-Bench v2.5b ($n{=}10{,}098$), VeReMi (real, external), CARLA (live, 400 messages / 5-seed reruns), SUMO (36,256-message trace, first 2,000 replayed), and the non-templated probe ($n{=}55$) are each named, sized, and never conflated. Table IV is explicitly labeled "vehicle-level mean" (not mixed with message-level numbers). Table III separates "Checkpoint Progression (Direct Classifier)" from "Full-Pipeline Result (Final Checkpoint)" in its own caption, preventing the direct-classifier F1 (0.957) from being confused with the fused-pipeline F1 (0.877) — both appear together but are never merged into one number. No contamination or cross-benchmark mixing found.

## 9. CARLA Audit (Phase 10)

Table V and the surrounding prose report only the **5-seed mean**, explicitly labeled as such in the table title. The Limitations section explicitly states "road closure's single-run result did not reproduce under seeding" — the paper does **not** present the stale 40/40 single-run road-closure result as a stable finding anywhere in this draft. Accident/emergency-vehicle Reject-majority is reported at its correct 89–92% range (not overstated as 100%). The synthesizer defect (ego event field never rendered) and its fix are both described, with the fix stated as checkpoint-independent. This matches the requirement precisely.

## 10. Adaptive Attack Audit (Phase 11)

No instance of "robust against adaptive attacks," "resistant to adaptive attacks," or similar overclaim was found. Every mention of adaptive-attack results is hedged: "RQ4: yes, with disclosed limits," "Adaptive robustness is the paper's most significant open limitation," "the mechanism remains unresolved." The Conclusion explicitly states the adaptive-attack gap is "disclosed, not hidden." Consistent across Results, Discussion, Limitations, Future Work, and Conclusion. See §6 above for the numerical-value flag (28.7%/24.7% are correct; 41.2%/21.6% would be wrong to insert).

## 11. CP Audit (Phase 9)

Checked every CP mention (Architecture, Results/Fig. 3 caption, Limitations, Future Work). The paper consistently uses the correct framing: CP's contradiction gate requires an `event` label the benchmarks don't populate, so it shows "zero measured contribution... not evidence of architectural redundancy" (verbatim from Limitations). Nowhere does the text say or imply "CP does not work." Future Work lists "populating CP's event field" as a next step, consistent with treating CP as architecturally relevant but unvalidated here, not broken.

## 12. FPR / Operating-Point Audit (Phase 12)

Limitations states plainly: sweeping the confidence floor over 0.80–0.90 finds no configuration-only fix, the deployed FPR (0.329) is real, and treating Caution as advisory is "an assumption made but not evaluated here." This is neither hidden nor overemphasized — it appears once, clearly, in the Limitations section, with the underlying numbers (recall 0.999, FPR 0.329) also stated in Results/Fig. 5.

## 13. Generalization / Non-Templated Probe Audit (Phase 13)

Both occurrences of the $n{=}55$ probe (Results external-baseline paragraph, and Limitations) correctly hedge it as small and AI-drafted, and explicitly state it "cannot support a general claim" / "is too small to substitute for a larger benchmark." No overclaim found.

## 14. Limitations / Future Work Audit (Phase 16)

Both sections are single dense paragraphs (not a checklist, not an experiment log) and cover exactly the required set: adaptive robustness, CP coverage, calibration/decision coupling, non-templated generalization, operating-point trade-off, and CARLA deployment variability. Future Work is prioritized (one clear top priority — the adaptive-attack regression's mechanism — followed by four lower-priority items in one sentence), not a giant list. Consistent with Results.

## 15. Overclaiming Audit (Phase 17)

Searched for: robust*, secure*, real-time, deployment-ready, comprehensive, generali[sz]e*, prevent*, guarantee*, solve*, resilient*, reliab*. Every hit is either (a) a formally proven claim tied to Proposition 1, (b) a narrowly-scoped, evidence-backed claim (e.g., "generalizes to real, non-semantic kinematic attacks" — backed by the VeReMi table immediately above it), (c) an honest admission of a limitation ("robustness gap," "robustness stays open"), or (d) text inside a cited paper's title (not our claim). No softening needed.

## 16. Figure/Table Audit (Phases 5–6)

All 6 figures and 5 tables were visually inspected in the rendered PDF (all 6 pages rendered to PNG and read). All are legible at their placed size, correctly captioned, correctly labeled, and placed immediately adjacent to their first discussion. Two tables and one figure caption were found with **zero textual `\ref{}` citation** despite being discussed in adjacent prose — this violates the "every figure/table must be referenced" requirement and has been **fixed**:
- Table II (`tab:ite_ablation`) — added `(Table~\ref{tab:ite_ablation})` to the ablation-recall sentence.
- Table III (`tab:v25b`) — added `(...; Table~\ref{tab:v25b})` to the checkpoint-progression sentence.
- Table V (`tab:carla`) — added `(40/40, Table~\ref{tab:carla})` to the CARLA-results sentence.

All other tables/figures already had at least one explicit reference. No figure was resized, redrawn, or had its data altered in this pass — this audit made zero changes to figures.

## 17. Formatting Audit (Phase 24)

Page-by-page visual inspection found: no orphaned headings, no stranded captions, no clipped labels, no overlapping elements, no figures pushed into the reference list, no inconsistent figure sizing. The reference list fits entirely on page 6 with no spillover. No formatting hacks (margin/font/spacing manipulation) were used to control page count — the only page-count lever used throughout this paper's development has been prose density and figure/table sizing within their original aspect ratios.

## 18. VTC Compliance Audit (Phase 1)

- Template: `IEEEtran`, `conference` class — correct for VTC.
- Two-column format — correct.
- Font: default IEEEtran 10pt body — compliant (verified no font-size package overrides below 10pt).
- Page limit: 6 pages, within VTC2027-Spring's 5-page-free / 7-page-hard-maximum policy (1 paid overlength page). This was independently verified against the official VTC2027-Spring call for papers in an earlier session (5-page base, up to 2 additional paid pages, $100/page, 7-page hard cap) — no change to that finding.
- No anonymization required (VTC is not double-blind for regular papers to my knowledge — if your submission portal requests anonymized authorship, that is a separate, not-yet-applied step; flagging as a manual check for you since I cannot confirm the portal's current requirement).
- No appendix present (correctly dropped during the original compression pass; not reintroduced).
- Supplementary material: none referenced, none required by the current draft.

## 19. Reviewer Simulation (Phase 30)

### Summary
The paper identifies a real, underserved gap in V2X trust research — no existing layer evaluates message *content* — and proposes a layered architecture (B1/B2/B3 + Dempster-Shafer/Yager fusion) with a formally proven non-relaxation guarantee. It is evaluated across a held-out semantic benchmark, a layer-ablation study, real VeReMi kinematic attacks, and two live deployment surfaces (CARLA, SUMO), and honestly reports a real adaptive-attack robustness regression rather than hiding it.

### Strengths
1. Formal non-relaxation guarantee (Proposition 1) backed by six derived properties (P1–P6), not just an empirical claim.
2. Multi-surface validation — held-out benchmark, real external kinematic-attack data (VeReMi), and two live simulators — rather than a single offline benchmark.
3. Defense-in-depth is quantitatively demonstrated via McNemar tests with zero reversals, not just point-estimate comparison.
4. Genuinely disclosed negative findings: adaptive-attack regression, CARLA scenario non-reproducibility (road closure), CP's unvalidated status, calibration/F1 tension.
5. The running example (a prompt-injection CAM message) is concrete and makes the abstract threat class immediately legible to a reviewer.

### Weaknesses
1. Both primary benchmarks (STBV-Bench v2.5b, ITE-Bench) are self-authored; external validation is limited to VeReMi (kinematic-only, doesn't touch the semantic claim) and a 55-sample AI-drafted probe.
2. The deployed operating point has a 32.9% FPR — nearly one in three benign messages flagged Caution/Reject — with no configuration-only fix found.
3. The adaptive-attack robustness regression on the strongest (hard-mined) checkpoint is real and its mechanism is unresolved.
4. CP, one of the architecture's four named evidence sources, has zero validated standalone contribution in this paper.
5. Artifacts (benchmarks, checkpoints, pipeline) are not yet public, limiting independent reproducibility at review time.

### Major concerns
- A reviewer may question whether F1=0.957 on a self-authored, template-disjoint (but still template-based) benchmark is sufficient evidence of semantic generalization, given the $n=55$ non-templated probe is explicitly underpowered.
- The escalation-only floor provides no independent protection once B3 is evaded (fusion ASR = B3-only ASR exactly under best-case upstream evidence) — a reviewer could argue this undercuts the "defense-in-depth" framing for the specific case of a semantically-adaptive attacker.

### Minor concerns
- CSIA (B2's acronym) is never expanded (see §7).
- Author emails appear to be placeholders (see §28).

### Scores
- Novelty: 7/10
- Technical quality: 8/10
- Experimental quality: 7/10
- Writing: 8/10
- Reproducibility: 5/10 (artifacts not yet released; architecture and math are fully specified)
- VTC topical fit: 9/10
- Overall quality: 7/10

**Strongest reason to accept:** the formal non-relaxation guarantee combined with real multi-surface deployment validation (not just an offline benchmark) is a level of rigor uncommon in V2X trust papers at this venue.

**Strongest reason to reject:** the core semantic-detection claim rests almost entirely on self-authored benchmarks, and the one benchmark surface (VeReMi) that is independently verifiable doesn't touch the semantic layer at all — external validation of the actual novel contribution is thin.

## 20. MUST-FIX Items (resolved in this pass)
- [x] Table II, III, V missing textual references — fixed.
- [x] "for the first time" positioning claim softened to "to our knowledge... is the first" — minor precision fix.

## 21. Remaining Manual Items (cannot be resolved by editing)
1. **Author emails** (`srn@stu.pes.edu`, identical across all three authors) are placeholders. I have not invented real addresses — you must supply institutional emails before submission.
2. **CSIA acronym** is never expanded anywhere in the source material (including the original 12-page paper). Confirm whether it has a real expansion to add, or confirm it's an internal codename intentionally left bare.
3. **Anonymization requirement**: I could not confirm from the material available to me whether VTC2027-Spring's submission portal requires blind review formatting. Confirm this against the actual submission system before upload.
4. **Artifact release statement** ("not yet public... release intended upon publication, subject to institutional approval") is a reasonable hedge, not a fabricated promise — left unchanged per your instructions, but worth a final gut-check that this still reflects your actual plan.

## 22. Final Submission Checklist

- [x] Correct VTC template (IEEEtran, conference class, two-column)
- [x] ≤ 7 pages (6 pages)
- [x] ≥ 6 useful figures retained (6/6 original figures present)
- [x] Tables readable
- [x] Figures readable
- [x] All figures referenced
- [x] All tables referenced (fixed 3 in this pass)
- [x] No duplicate labels
- [x] No undefined references
- [x] No compilation errors
- [x] No stale numerical results (verified adaptive-attack numbers are the current, correct ones)
- [x] No benchmark mixing
- [x] CARLA reproducibility accurately reported
- [x] Adaptive regression accurately reported
- [x] CP limitation accurately reported
- [x] FPR limitation accurately reported
- [x] Non-templated limitation accurately reported
- [x] Limitations present
- [x] Future Work present
- [x] No appendix (intentionally dropped)
- [x] No internal .md/file references in manuscript
- [x] No TODO/FIXME/debugging text
- [ ] No fabricated author information — **placeholder emails still present, flagged, not fabricated**
- [x] No fabricated artifact commitments
- [x] Abstract consistent with Results
- [x] Conclusion consistent with Results
- [x] References checked (20/20 cited and defined)
- [x] Final PDF visually inspected page-by-page (all 6 pages)
