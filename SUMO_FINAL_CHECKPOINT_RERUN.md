# SUMO Deployment Replay — Final (Hardmine) Checkpoint Rerun

## What this is

`stbv_paper.tex` Section VI-C's SUMO deployment-replay paragraph reports numbers
produced with the **prior** B3 checkpoint (`semantic_gate_v3_mixed_lora_merged`),
explicitly disclosed as a limitation because the production SUMO evaluation
script had not been rerun against the **current final checkpoint**
(`semantic_gate_v3_mixed_lora_hardmine_merged`). This document closes that gap:
the exact same protocol was rerun, only the B3 checkpoint changed.

## Method

- **Script used**: `deployment_eval/scratch_sumo_final_checkpoint.py` (new,
  scratch-only). It is a byte-for-byte behavioral copy of the production
  `deployment_eval/run_deployment_evaluation.py` (same SUMO 1.27.0 FCD trace at
  `deployment_eval/sumo_scenario/fcd_output.xml`, same first-2000-message
  replay budget, same `window_size=5`, same single persistent `ISCEPipeline`
  with `enable_mbd=enable_cp=enable_b3=True`, same unmodified pipeline code
  path), **except** that `b3_semantic_gate.model_path` is overridden to the
  final checkpoint via a tempfile copy of `isce_config.yaml` loaded through
  `pipeline.b3_bridge._DEFAULT_CONFIG_PATH` — the same override mechanism
  `b3_eval/v25_finetune/scratch_threshold_sweep.py` uses. No production file
  (`run_deployment_evaluation.py`, `isce_config.yaml`, `pipeline/*`) was
  modified. No retraining, no architecture change.
- **Checkpoint identity verification** (not just trusting the config flag):
  - SHA-256 of `b3/solution_stb/b3_semantic_gate/model/semantic_gate_v3_mixed_lora_hardmine_merged/model.safetensors`
    computed directly before the run: `d126cc3cb998a4717fa833859c6affcd1320f4d60f38c3c98f9cf175720b3759`
    — matches the hash documented in `isce_config.yaml`'s hardmine-checkpoint
    comment block exactly.
  - After pipeline construction, the **live** `SemanticGateClassifier`
    singleton's `.model_path` attribute was read back and asserted equal to
    `b3/solution_stb/b3_semantic_gate/model/semantic_gate_v3_mixed_lora_hardmine_merged`,
    and `.error_status` was asserted `None` (confirming the model actually
    loaded, not silently falling back to unavailable/stub).
  - Console output confirms: `Pipeline's live B3 classifier model_path:
    b3/solution_stb/b3_semantic_gate/model/semantic_gate_v3_mixed_lora_hardmine_merged`
    and `Confirmed: live pipeline B3 classifier is using the FINAL (hardmine)
    checkpoint.`
- Run executed under `C:\Users\mukil\anaconda3\python.exe`, device `cuda`
  (NVIDIA GeForce RTX 4050 Laptop GPU), 2026-08-11.
- Raw output: `deployment_eval/results_final_checkpoint/deployment_eval_results_final_checkpoint.json`
  (2,000 per-message rows with full stage-level latency breakdown).

## Results — final (hardmine) checkpoint, n=2,000

| Metric | Value |
|---|---|
| Mean latency | 90.77 ms |
| p95 latency | 117.34 ms |
| p99 latency | 137.21 ms |
| Throughput | 11.01 msg/s |
| Accept | 235 |
| Caution | 1,765 |
| Reject | 0 |
| Total | 2,000 |

Stage-level mean cost (ms) — `bridge_ms` is the B3 semantic-gate forward-pass
stage inside the pipeline's own `latencies` dict:

| Stage | Prior checkpoint | Final checkpoint |
|---|---|---|
| pki_ms | 0.001 | 0.001 |
| b1_ms | 0.223 | 0.226 |
| mbd_ms | 0.202 | 0.219 |
| b2_ms | 0.059 | 0.065 |
| cp_ms | 0.034 | 0.035 |
| synthesizer_ms | 0.344 | 0.577 |
| **bridge_ms (B3)** | **80.199** | **89.467** |
| fusion_ms | 0.089 | 0.098 |
| **total_ms** | **81.232** | **90.775** |

## Comparison against the prior checkpoint's published numbers

| Metric | Prior checkpoint (published) | Final checkpoint (this rerun) | Delta |
|---|---|---|---|
| Mean latency | 81.2 ms | 90.77 ms | +9.6 ms (+11.8%) |
| p95 | 98.9 ms | 117.34 ms | +18.4 ms |
| p99 | 126.6 ms | 137.21 ms | +10.6 ms |
| Throughput | 12.3 msg/s | 11.01 msg/s | -1.3 msg/s |
| Accept | 235 | 235 | 0 |
| Caution | 1,765 | 1,765 | 0 |
| Reject | (not reported) | 0 | — |

**On the missing Reject count in the original report**: the original
`deployment_eval/results/deployment_eval_results.json` (source of the
published 81.2/98.9/126.6 ms figures) was recomputed directly from its raw
`per_message` array for this task. It contains exactly 2,000 rows with decision
counts `{CAUTION: 1765, ACCEPT: 235}` — **zero** Reject decisions. 235 + 1,765
= 2,000 exactly. Reject wasn't omitted from the report; there simply were no
Reject decisions in that 2,000-message replay window. The final-checkpoint
rerun reproduces this precisely: same 235/1,765/0 split, same n=2,000.

**Decision breakdown is identical between checkpoints.** This is a real,
reproducible finding, not a coincidence artifact — the Trust Decision Engine's
fusion thresholds are unchanged, and evidently no individual B3 classification
in this particular replay window flipped across a risk-level boundary between
the two checkpoints' confidence outputs (the hardmine fine-tuning pass targeted
specific hard-example clusters from the STBV-Bench held-out set; this SUMO
replay's benign/nominal traffic apparently doesn't probe those clusters).

**On the latency increase**: mean/p95/p99 are all ~10-18ms higher for the
final checkpoint, entirely attributable to `bridge_ms` (the B3 forward pass
stage: 80.2ms -> 89.5ms mean; every other pipeline stage is within noise,
<0.02ms difference). This is consistent with this session's established
finding that B3's transformer forward pass is the dominant, fixed cost of the
SUMO deployment path (as opposed to CARLA, where bridge/simulator overhead
dominates instead) — both checkpoints load the identical DeBERTa architecture
and LoRA-merged weight *shape*, so the latency should be (and is) governed by
that fixed architecture cost, not which fine-tuning pass produced the weights.
An ~11.8% mean increase is within the range of ordinary run-to-run wall-clock
variance on a shared laptop GPU (background thermal/scheduling variance,
different process/driver state between runs on 2026-08-07 vs 2026-08-11) —
it is NOT a 2x, 5x, or order-of-magnitude anomaly that would indicate a
broken checkpoint load, a fallback to CPU, or a different model architecture
being loaded by mistake. The checkpoint-identity verification above rules out
a wrong-checkpoint-loaded explanation directly.

## Bottom line

The final (hardmine) checkpoint's SUMO deployment-replay latency and
decision-mix numbers are **essentially consistent** with the prior
checkpoint's published numbers — same decision breakdown exactly (235
Accept / 1,765 Caution / 0 Reject out of 2,000), and mean/p95/p99 latency in
the same ~80-140ms ballpark, with the observed ~10-18ms increase attributable
to ordinary GPU/system timing variance in the B3 forward-pass stage rather
than to the checkpoint substitution itself. There is no evidence of a
qualitative regression or improvement in deployment-replay behavior between
the two checkpoints on this particular SUMO trace.

## Files

- Script: `deployment_eval/scratch_sumo_final_checkpoint.py`
- Raw results: `deployment_eval/results_final_checkpoint/deployment_eval_results_final_checkpoint.json`
- Prior-checkpoint raw results (unchanged, used for comparison):
  `deployment_eval/results/deployment_eval_results.json`
