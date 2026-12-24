# Baseline Pipeline Figure — Restoration/Construction Report

## 1. Original baseline figure: NOT FOUND in git history

Searched `git log --oneline --all` for commits touching `stbv_paper.tex` with messages
matching architecture/figure/baseline/pipeline/redesign/compress, and ran
`git log --all -p -- stbv_paper.tex` (full diff history, all 11 commits touching this
file) grepping for every `\label{fig_...}` ever added or removed, and for the strings
"baseline", "conventional pipeline", "existing pipeline", "before stbv", "pre-stbv".

Findings:
- A label `fig_pipeline` did exist at two points in history, but in both cases it was
  attached to a **deployment** figure (`fig_deploy_architecture.pdf`, caption:
  "Deployment pipeline: real vehicle/message state flows through a purpose-built bridge
  into the same frozen pipeline evaluated throughout this paper") — not a baseline/before-STBV
  diagram. This is a different concept (live deployment bridge) that survives in the
  current paper as `fig_deploy_architecture` in the deployment section, not in Architecture.
- No commit message or diff hunk anywhere in the file's history introduces or removes a
  figure depicting the conventional PKI→MBD→CP pipeline in isolation from the proposed
  B1/B2/B3/fusion/decision stack.
- The only place the conventional pipeline was ever represented was in **prose**, e.g.
  "The conventional pipeline is PKI → MBD → CP → Decision" (Section IV, "Proposed STBV
  Architecture" subsection) — never as a figure.

Conclusion: no such figure ever existed in this repository's tracked history. Per the
task's fallback instruction, a new, small, compact baseline diagram was constructed
directly from the current manuscript's own description of the conventional/existing
pipeline (Section IV, Architecture: "Existing mechanisms are retained... PKI establishes
sender identity... MBD evaluates... CP provides cross-vehicle corroboration").

## 2. Verification against current paper terminology

Read `stbv_paper.tex` Section IV (Architecture, `\label{sec:architecture}`) and the
`fig_architecture` tikz source in full before drafting the new figure. Confirmed current
naming: PKI, **B1** (Secure Cryptographic Validation, SCSV — proposed), MBD (Misbehavior
Detection — existing), **B2** (Explainability Layer / CSIA — proposed), CP (Cooperative
Perception — existing), **B3** (Semantic Trust Gate, DeBERTa-v2 — proposed), Trust
Decision Engine (proposed), Orchestrator (proposed coordination wrapper).

The paper's own text is explicit that only PKI, MBD, and CP are "existing mechanisms...
retained," and that B1, B2, B3, fusion, and the Trust Decision Engine are this paper's
additions. Section VI-C ("Proposed STBV Architecture" subsection) independently confirms
this by naming "the conventional pipeline (PKI → MBD → CP → Decision)" as the object
compared against the full STBV stack in the running example (T_Decision = 0.730 Accept
under PKI+MBD+CP alone vs. 0.240 Reject with the full stack).

The new baseline figure therefore contains **only**: V2X Message → PKI → Misbehavior
Detection (MBD) → Cooperative Perception (CP) → Existing Decision/Application. No B1,
B2, B3, evidence fusion, Trust Decision Engine, or Orchestrator appears in it.

## 3. Components represented

1. V2X Message (CAM / DENM)
2. PKI (Identity Trust)
3. Misbehavior Detection (Behavioral Trust)
4. Cooperative Perception (Corroboration)
5. Existing Decision / Application

Plain boxes, single arrow chain, no shading/dashing distinction (unlike `fig_architecture`,
where dashed/shaded styling distinguishes "existing" from "proposed" layers — here
everything shown *is* the baseline, so that distinction is unnecessary).

## 4. Difference from the proposed STBV architecture figure (`fig_architecture`)

- `fig_architecture` (Fig. 2): full 11-node stack, existing/proposed visual distinction
  (shaded existing vs. bold-outlined proposed boxes), Orchestrator dotted bounding box,
  "Proposed STBV Trust Framework" dashed sub-box around B1/B2/B3/fusion/decision, per-node
  trust-property labels. This is the paper's detailed, implementation-level diagram.
- New `fig_baseline` (Fig. 1): 5 nodes, single visual style (all boxes identical fill),
  no labels beyond node names, no Orchestrator, no proposed layers. Deliberately simpler
  and visually distinct, matching the task's design requirement.

## 5. Placement

Section IV (Architecture), immediately before the existing `fig_architecture` figure,
inside the Architecture section's opening paragraph flow — after the sentence
introducing the Orchestrator/full pipeline and before the detailed architecture figure.
A one-sentence lead-in ("Before introducing STBV, Fig. 1 summarizes the conventional
V2X security pipeline and the trust properties established at each stage.") precedes it,
and a one-sentence gap statement ("None of these existing stages evaluates the message's
semantic content -- the Semantic Trust Boundary gap (Section VI-C\*) that STBV closes.")
follows it immediately before the full-architecture figure and paragraph resume.
(\* renders as the correct `Trust Boundary Analysis` subsection reference via
`\ref{sec:trustboundary}`.)

This was checked NOT to duplicate the `Trust Boundary Analysis` subsection's own later,
fuller statement of the same gap — the inline gap sentence here is deliberately terse
and forward-references that subsection rather than repeating its content.

## 6. Final caption text (verbatim, as compiled)

> "Conventional V2X security pipeline. Existing layers validate cryptographic,
> behavioral, and cooperative properties, but none evaluates the semantic content of the
> message before it reaches downstream decision logic."

This is supported directly by the manuscript's own claims in Section IV/VI-C (PKI/MBD/CP
described as validating identity/behavior/corroboration; the Trust Boundary Analysis
subsection's definition of the Semantic Trust Boundary as the point where a message
passing these checks is handed to downstream reasoning "without its asserted meaning
being evaluated").

## 7. Page count

- Before this change: 9 pages (clean baseline compile, 0 errors, 0 undefined
  references, 0 duplicate labels).
- Immediately after adding the new figure + transition sentences: 10 pages (~4-5
  reference entries spilled onto a near-empty page 10).
- After iterative prose trims (Introduction, Related Work, Discussion/Limitations,
  Conclusion, Appendix A reproducibility paragraph, Appendix B proof sketch — all
  tightened for concision only, no numbers/claims/tables/figures removed): **9 pages**,
  restored to the exact prior page count.

## 8. Replacement vs. net-new

Checked whether any existing figure already communicates baseline-pipeline information
and could be replaced instead of adding a new one. The paper's existing figure set is:
`fig_architecture` (full proposed stack, not baseline-only), `fig_layer_responsibility`
(staircase bar chart of measured layer contributions, not a pipeline diagram),
`fig_attack_family_v25b` (confidence boxplot), `fig_v25b_confusion_grid`
(confusion matrix + decision pie), `fig_carla_latency_simple` +
`fig_deployment_summary` (latency scatter pair), `fig_stage_latency_compare`
(per-stage latency bars). None depicts the conventional/baseline pipeline in isolation.
**No replacement was possible; this is a net-new figure** (Fig. 1), and the page budget
was recovered entirely through prose trims elsewhere, per the task's explicit
instruction not to remove any existing figure, table, or scientific content.

## 9. LaTeX / reference audit results

- Compiled twice with `pdflatex -interaction=nonstopmode` (MiKTeX).
- `grep -iE "undefined|multiply.defined|latex error|! LaTeX|! Undefined"` on the final
  log: **no matches** (0 undefined references, 0 duplicate labels, 0 LaTeX errors).
- Figure numbering sequential and correct: Fig. 1 (new baseline) → Fig. 2
  (`fig_architecture`) → Fig. 3 (`fig_layer_responsibility`) → Fig. 4
  (`fig_attack_family_v25b`) → Fig. 5 (`fig_v25b_confusion_grid`) → Fig. 6
  (`fig_carla_latency_simple`) → Fig. 7 (`fig_stage_latency_compare`).
- Fig. 1 is referenced in prose (`Fig.~\ref{fig_baseline}`) in the lead-in sentence
  immediately preceding its appearance, satisfying "referenced before/near its
  appearance."
- Final page count: **9 pages**, confirmed via `pdfinfo`.

## Files changed

- `stbv_paper.tex`: new `fig_baseline` tikz figure + lead-in/gap sentences inserted in
  Section IV (Architecture), immediately before `fig_architecture`; prose trims in
  Introduction, Related Work, Discussion (Limitations, Operating-point trade-off),
  Conclusion, Appendix A (Reproducibility Summary), Appendix B (Proof Sketch) to recover
  the page budget.
