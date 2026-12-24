# Orchestrator Architecture Audit

Scope: investigate whether the STBV manuscript (`stbv_paper.tex`) and the actual codebase contain a real
"Orchestrator" component, and if so, represent it faithfully and minimally in the architecture figure
(`fig_architecture`, `\label{fig_architecture}`) and surrounding text. No new pipeline stages, trust scores,
or validation responsibilities were invented.

## 1. Architecture as claimed by the manuscript BEFORE this change

The Architecture section (`sec:architecture`) described the pipeline as a flat chain with no coordination
layer mentioned anywhere in prose or figure:

```
V2X Messages -> PKI -> B1 -> MBD -> B2 -> CP -> B3 -> Evidence Fusion -> Trust Decision Engine
                                                                    -> Adapters/Logging/APIs/Dashboard
                                                                    -> Final Trust Decision
```

The word "pipeline" was used loosely throughout (Introduction, Methodology, Results) to describe this chain,
but the term "Orchestrator"/"orchestration" did not appear anywhere in the manuscript prior to this change.
`ISCEPipeline.run()` was referenced once (Methodology, "the unmodified `ISCEPipeline.run()` implementation")
without explaining what that class does.

## 2. Actual implementation flow (from code)

File: `pipeline/orchestrator.py`, class `ISCEPipeline` (module docstring literally calls it "ISCEPipeline
orchestrator").

`ISCEPipeline.run(messages, context)` is a single method that, in order:

1. Runs PKI (`_run_pki`, opt-in, needs signature/cert/pubkey material) → `pki_result`
2. Runs B1/SCSV (`self.scsv.check_stateful(...)`) → `b1_res`, normalized to `b1_dict`; folds in PKI result
3. **Short-circuits to Reject** if B1 is fatal (skips MBD/B2/CP/B3 entirely, calls `trust_engine.decide()`
   directly with placeholder skipped-layer dicts, then returns)
4. Runs MBD (`_run_mbd`, opt-in) → `mbd_dict`
5. Runs B2 (`self.b2.explain_evidence(...)` or `self.b2.explain(...)`) → `b2_dict`
6. Runs CP (`_run_cp`, opt-in) → `cp_dict`
7. Runs the message Synthesizer + B3 bridge (`synthesize_message`, `classify_text`, with an optional
   multi-template ensembling branch) → `b3_result`
8. Folds CP's contradiction/corroboration signal into `b2_dict` (documented CP evidence-fold logic)
9. Calls `self.trust_engine.decide(b1_dict, b2_dict, b3_result)` — **the sole fusion point** — → `final_decision`
10. Runs each configured Adapter's `.adapt(final_decision)` → `adapted`
11. Returns a single result dict (`pki`, `b1`, `mbd`, `b2`, `cp`, `synthesized_message`, `b3`, `decision`,
    `reason`, `fusion`, `adapted`, `latencies`, ...)

`ISCEPipeline.__init__` also owns cross-call state used by MBD/CP (`_mbd_history`, `_projection_origin`) and
preloads the B3 model once at construction time.

**What it does and does not do:**
- It does **not** itself compute a trust score, validation score, or confidence value for any evidence
  source — every score/confidence/label comes from PKI, B1 (SCSV), MBD, B2, CP, or B3.
- It **does** perform one piece of routing logic that looks validation-adjacent: reading `b1_dict["fatal"]`
  and short-circuiting the run. This is sequencing/branching on another layer's output, not an independent
  validation judgment of its own — it does not add or alter any evidence, it only decides which stages to
  invoke next based on B1's `fatal` flag (already B1's own crypto/structural verdict).
- It sequences every stage, adapts each layer's I/O shape for the next (`_normalize_b1_result`, building
  `TrustEvidence` objects, flattening messages via `bridges.message_adapter`), maintains cross-message state,
  measures per-stage latency, and is the caller of `TrustDecisionEngine.decide()` and every `Adapter.adapt()`.

This matches "Orchestration = sequencing/routing/invoking/passing outputs/coordinating," not
"Trust/security validation."

## 3. Orchestrator location

`ISCEPipeline` wraps the **entire** stack, not a single insertion point. Its `run()` method is the only
caller of PKI, B1, MBD, B2, CP, the Synthesizer, B3, the Trust Decision Engine, and the Adapters — i.e., it
sits outside/around the whole chain (message ingestion through final adapted output), not "before B1" or
"after B3" as isolated in-line stages.

## 4. Orchestrator responsibilities

- Invoking each layer in the fixed order above.
- Normalizing/adapting each layer's output into the shape the next layer (or the Trust Decision Engine)
  expects (`_normalize_b1_result`, `TrustEvidence.from_*`, `to_flat_report`).
- Owning opt-in/ablation switches (`enable_mbd`, `enable_cp`, `enable_b3`) and the B1-fatal short-circuit.
- Maintaining pipeline-instance-lifetime state (`_mbd_history`, `_projection_origin`) so MBD/CP comparisons
  are consistent across calls.
- Measuring and returning per-stage latency.
- Invoking Adapters on the final decision and returning the aggregate result dict.

## 5. Components it coordinates

PKI, B1 (SCSV), MBD, B2 (Explainability/CSIA), CP, the Message Synthesizer, B3 (Semantic Gate bridge), the
Trust Decision Engine, and the configured Adapters.

## 6. Does it perform trust validation itself?

No. Every score, confidence value, validity flag, and risk label returned by `run()` is attributed to a
named layer (PKI/B1/MBD/B2/CP/B3) or to the Trust Decision Engine's fusion. The Orchestrator introduces no
new evidence and is not an input to Eq. `bba`/`conflict`/`yager` or to `TrustDecisionEngine.decide()`'s
signature. The one control-flow decision it makes (short-circuit on B1-fatal) consumes B1's own verdict; it
does not originate a verdict.

## 7. Final architecture order (unchanged component order, Orchestrator now explicit)

```
[ Orchestrator (ISCEPipeline.run()) -- coordinates flow, validates nothing ]
    V2X Messages -> PKI -> B1 -> MBD -> B2 -> CP -> B3 -> DS/Yager Fusion -> Trust Decision Engine
                                                                        -> Adapters/Logging/APIs/Dashboard
                                                                        -> Final Trust Decision
```

The component order itself did not change — only the Orchestrator's coordination role, which was previously
implicit, is now drawn and named.

## 8. Changes made to the figure (`fig_architecture`, `stbv_paper.tex`)

- Added a new `orchbox` node: a `densely dotted`, unfilled, neutral-gray (`black!55`) rounded rectangle,
  computed via `fit=` over every existing node from `V2X Messages` through `Final Trust Decision`
  (i.e., the entire pipeline, matching Section 3's finding that the Orchestrator wraps the whole stack).
  This style is deliberately distinct from both `existing` (light-gray filled box = pre-existing V2X
  mechanisms) and `proposed` (darker filled box = this paper's additions): it has no fill at all and a
  dotted rather than solid/dashed border, signaling "structural/coordination," not "validation."
- Added a small italic label above the dotted box: "Orchestrator (`ISCEPipeline.run()`) -- coordinates
  message flow below; validates nothing itself" — explicit about both what it is and what it is not.
- Widened the gap between the PKI node and B1 (`below=7mm` → `below=10mm` of `pki`) to fix a pre-existing
  label/box overlap: the "Proposed STBV Trust Framework" title (on the existing dashed inner box) was
  rendering on top of the "Public Key Infrastructure (PKI)" box even before this change (confirmed by
  rendering the pre-change figure). Fixed as part of the required visual-quality pass (task item 12); no
  other geometry was touched.
- Updated the figure caption to add one concise sentence naming the Orchestrator and its role, without
  lengthening the rest of the caption.

No new stage box was added, no existing box was removed or restyled, and the `existing`/`proposed` fill
styling on all prior nodes is unchanged.

## 9. Changes made to manuscript text

- `sec:architecture` intro paragraph: inserted two sentences naming the Orchestrator
  (`ISCEPipeline.run()`), stating it "invokes each stage in sequence and passes its output to the next,"
  lists the same chain as before, and explicitly states it "performs no cryptographic, behavioral, or
  semantic validation itself and contributes no evidence to the trust score." This is the single place the
  Orchestrator is explained in prose, per the task's "revise once, reference concisely elsewhere" instruction.
  No other subsection (Trust Boundary Analysis, Proposed STBV Architecture, Trust Decision Engine, Layer
  Validation, Deployment, Discussion, Conclusion) needed edits — none of them previously described a
  different or conflicting stage count, and none needed to re-explain orchestration.

## 10. Terminology changes

"Orchestrator" is now a defined term (tied explicitly to `ISCEPipeline.run()`), introduced once in
Section IV and then referenced only via the figure/caption. No other terminology ("layer," "stage," "trust
layer") was redefined; "layer" is still reserved for the six validation/decision components (B1, MBD, B2,
CP, B3, Trust Decision Engine) plus the pre-existing PKI/MBD/CP set, and is never applied to the
Orchestrator in the new text or caption.

## 11. Inconsistencies discovered

- One pre-existing cosmetic bug found and fixed: the "Proposed STBV Trust Framework" label overlapped the
  PKI box in the original (pre-audit) figure due to insufficient vertical spacing between the PKI and B1
  nodes. This existed before any Orchestrator-related edits (verified by rendering the unmodified figure
  from a snapshot of the file taken before this session's edits) and was fixed as part of the mandated
  visual-quality check.
- No stage-count inconsistency was found across the manuscript (Introduction, Contributions, Architecture,
  Methodology, Results, Deployment, Discussion, Conclusion): no section claimed a "six-stage" / "seven-stage"
  pipeline that would need updating, so no numeric stage-count language required correction.
- No other reference to "orchestrator"/"orchestration" existed anywhere in the manuscript before this change.

## 12. Confirmation: equations and trust calculations were NOT modified

Eq. `bba` (mass function), Eq. `conflict` (K), Eq. `yager` (Yager combination), the pignistic transform
$T_{Decision}$, the $\tau_H/\tau_L$ thresholds, and `TrustDecisionEngine.decide()`'s signature
(`b1_dict, b2_dict, b3_result`) are all untouched. The Orchestrator was not given a score, confidence, or
mass contribution anywhere, consistent with Section 6 above (it produces no evidence, per the actual code).

## LaTeX audit (post-change)

- Compiled twice with `pdflatex -interaction=nonstopmode stbv_paper.tex` (MiKTeX).
- `Output written on stbv_paper.pdf (9 pages, 519625 bytes).` — page count unchanged at 9.
- `grep -i "undefined\|latex error"` on the final log: **0 matches**.
- `grep -i "multiply defined"` on the final log: **0 matches**.

## Files modified

- `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\stbv_paper.tex`
  (Architecture intro paragraph; `fig_architecture` tikzpicture: new orchestrator style/box/label,
  PKI-to-B1 spacing fix, caption update)
- `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\ORCHESTRATOR_ARCHITECTURE_AUDIT.md`
  (this file, new)

No experiments, tables, metrics, or results were modified.
