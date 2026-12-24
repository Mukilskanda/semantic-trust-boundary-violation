# Introduction Refinement Report

Scope: Introduction section only (`\section{Introduction}`, the four paragraphs preceding
`\section{Related Work}`). No other section, figure, table, equation, citation, or
experimental number was modified.

## 1. What was changed

- Paragraph 1: "None evaluates whether..." -> "These mechanisms do not directly evaluate
  whether..."
- Paragraph 2: reworded the STBV definition from "a message that satisfies conventional
  communication, behavioral, and corroboration checks while crossing into AI reasoning..."
  to "a message that passes the trust checks available to upstream V2X layers but carries
  semantically inconsistent or manipulative content into downstream AI reasoning."
- Paragraph 3: made the Trust Decision Engine's conservative-fusion property explicit as a
  deliberate safety property ("a deliberate safety property of the fusion policy, not an
  incidental one"), and compressed the evaluation-scope sentence.
- Contribution (ii): reframed so the composition/fusion-under-policy is the stated
  contribution, not Dempster-Shafer/Yager theory itself.
- Contribution (iv): replaced "where live deployment exposes a synthesizer defect that is
  subsequently identified and corrected" with "...exposing deployment-level variability
  across seeded reruns and a substantial remaining robustness gap under adaptive semantic
  manipulation."

## 2. Why each change was necessary

- The old "None evaluates" claim was an unqualified universal claim the related-work review
  does not establish; "these mechanisms do not directly evaluate" states the actual,
  defensible gap (PKI/MBD/CP by construction don't check content semantics) without claiming
  no semantic V2X work exists anywhere.
- The old STBV definition implied a message must pass *every* upstream check to qualify,
  which is stricter than how STBV is used in the Threat Model and Results (e.g., Section
  VI-C's `sybil_attack`/`semantic_manipulation` cases are caught by MBD but not by B3 --
  they still fall under the STBV concept of a semantic gap, not a requirement that all
  upstream layers pass). The new wording ("passes the trust checks available to upstream
  V2X layers") preserves the intended flow (upstream validation -> apparent trustworthiness
  -> semantic boundary -> AI reasoning receives manipulative meaning) without overspecifying.
- The fusion-policy sentence needed to read as a deliberate design property because that is
  exactly how it is used later (Section V-C's rank-maximum-composition argument, and the
  Limitations' framing of adaptive-attack regression as a checkpoint issue, not a fusion-logic
  flaw) -- the Introduction should set that expectation from the start.
- Contribution (iv) previously framed a bug-fix as a research contribution, which reviewers
  would reasonably flag; the paper's actual deployment contribution is the evaluation itself
  (what it found), including a real, disclosed adaptive-attack regression -- now stated
  plainly and consistent with the current Discussion/Limitations.

## 3. Old vs. new STBV definition

- Old: "a message that satisfies conventional communication, behavioral, and corroboration
  checks while crossing into AI reasoning with semantically inconsistent or manipulative
  content."
- New: "a message that passes the trust checks available to upstream V2X layers but carries
  semantically inconsistent or manipulative content into downstream AI reasoning."

The formal meaning is unchanged (upstream validation -> apparent trustworthiness -> semantic
gap -> manipulative content reaches AI reasoning); only the phrasing of "passes every check"
vs. "passes the checks available upstream" changed, removing the implication that all three
upstream layers must succeed simultaneously for STBV to apply.

## 4. "None evaluates" -> defensible claim

Changed to "These mechanisms do not directly evaluate whether...", preserving citations
\cite{b4,b5,b6} (PKI), \cite{b7} (MBD), \cite{r_cp_fabrication} (CP) unchanged, since the
claim those citations support (identity/behavior/corroboration mechanisms, not content
semantics) is unaffected by the wording change.

## 5. Contribution (iv) change

Old: emphasized discovering and fixing a synthesizer defect as the contribution.
New: "We evaluate the complete pipeline under live CARLA/SUMO deployment and iterative
adaptive attacks, exposing deployment-level variability across seeded reruns and a
substantial remaining robustness gap under adaptive semantic manipulation." This matches the
Results/Discussion framing: the synthesizer-defect fix is still described in Section VI-C
body text (untouched by this task), but the Introduction now states the *evaluation* --
including the negative adaptive-attack finding -- as the contribution, not the debugging
episode.

## 6. Adaptive robustness not overstated

No adaptive-attack numbers (21.6%, 41.2%) were added to the Introduction, per the task's own
instruction that the Introduction should describe scope, not results. Contribution (iv)
explicitly states "a substantial remaining robustness gap under adaptive semantic
manipulation" -- a limitation, not a capability claim. No sentence in the revised
Introduction claims or implies adaptive robustness.

## 7. No numerical results added

Confirmed by inspection: the revised Introduction contains no F1, ROC-AUC, recall, ASR,
latency, or other Results-section numbers. The only numbers present (n=10,098, n$\approx$9,900)
were already present in the original Introduction as benchmark sizes, not results, and are
unchanged.

## 8. No other section modified

Only the four Introduction paragraphs (lines 62, 64, 66, 68 in the pre-edit file) were
edited. Related Work, Threat Model, Architecture, Methodology, Results, Discussion,
Limitations, Future Work, Conclusion, all figures, tables, and equations are unchanged from
their state before this task.

## 9. Compilation status

`pdflatex` run twice. Output: `stbv_paper.pdf (9 pages, 514087 bytes)`. 0 LaTeX errors, 0
undefined references (grep-verified on both compile logs), page count unchanged at 9.

## 10. Reference/label status

0 duplicate labels, 0 missing citations (all `\cite{...}` keys in the revised paragraphs --
b1,b2,b3,b4,b5,b6,b7,r_cp_fabrication,b10,b11 -- are pre-existing keys, unchanged; no new
citation was added or removed). Figure/table/equation counts unchanged (no figures, tables,
or equations exist in the Introduction section itself).

## Terminology consistency check (Section 12 of the task)

- STBV definition: consistent with Threat Model's usage (Section III/IV), which describes
  STBV as content that reaches AI reasoning despite passing upstream layers case-by-case,
  not requiring all three upstream layers to pass simultaneously -- no inconsistency found.
- B3 terminology: "B3 Semantic Trust Gate" matches usage throughout Architecture/Results.
- Trust Decision Engine terminology: matches Section V's "Trust Decision Engine" usage
  exactly; no alternate name found elsewhere.
- Communication/behavioral/semantic trust terminology: consistent; grep confirms no use of
  "decision trust" as a fourth parallel evidence type anywhere in the manuscript (the
  original Introduction did not introduce that term either, so no correction was needed
  there, but the revised architecture paragraph now makes the Decision Engine's distinct
  role -- composing the three evidence types, not producing its own evidence -- explicit,
  removing any ambiguity a reader might have inferred from the old phrasing).
- Adaptive-attack interpretation: Contribution (iv)'s "substantial remaining robustness gap"
  is consistent with Discussion/Limitations' "genuine regression... unresolved" framing.
- CARLA/SUMO terminology: "live CARLA/SUMO deployment" matches Section VI-C's section
  headers and prose exactly.

No cross-section inconsistency was found that would require a change outside the
Introduction's scope.
