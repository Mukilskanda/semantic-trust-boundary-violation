# Reproduce the paper's numbers

Written on 2 January 2027 for branch `paper/change-2-assignment`, checked in a fresh clone on Windows. It replaces `docs/evaluation/REPRODUCIBILITY_MAP.md`, which describes an older paper and checkpoint. Handover and custody rules are in [CONTINUE.md](CONTINUE.md) and [SEALED_TEST.md](SEALED_TEST.md).

## Baseline record

| | |
|---|---|
| Starting commit | `8e4c3461` |
| Active checkpoint | `semantic_gate_v3_mixed_lora_hardmine_merged`, SHA-256 `d126cc3cb998a4717fa833859c6affcd1320f4d60f38c3c98f9cf175720b3759` |
| Earlier mixed checkpoint | `semantic_gate_v3_mixed_lora_merged`, SHA-256 `638ed0fada07808317ddadb3e7d8ab76ff2895a9b344946e263b5c5f925d15b3` |
| B3 settings | Temperature 3.18, `confidence_aware_benign: false`, three scene templates averaged, word-swap variants averaged, 256 tokens |
| B3 risk bands | Attack label from 0.5. Medium risk from 0.60, high from 0.85 |
| Decision thresholds | Accept from 0.70, Reject below 0.40, reply deadline 5 s (a reply at exactly 5 s is late) |
| Roadside head | `pipeline/roadside_b3.json`, names the active checkpoint |
| Seeds | Benchmarks 42, SUMO 5001–5030 (archived) and 9001–9030 (new), CARLA 101–1010, pilot data 20270102 |
| Computer | i5-11400H, RTX 3050 Laptop 4 GB, driver 621.47, Windows 11 |
| Software | Python 3.15.2, PyTorch 2.16.0+cu134, transformers 5.27.1, tokenizers 0.23.3, scikit-learn 1.10.0, SciPy 1.18.1, NumPy 2.6.0, sentence-transformers 5.6.1, SUMO and TraCI 1.27.0, pytest 9.2.0 |
| Not available here | CARLA 0.9.16, `STBV_Research_Assets.zip` (only its extracted contents), Llama Prompt Guard |

`requirements.txt` describes the CI environment (Python 3.12), not this one. `field_hardmined.py` also needs `requests`.

## Set up a clean checkout

Use the clone and `git lfs pull` commands in [CONTINUE.md](CONTINUE.md). They work on Linux too, with `GIT_LFS_SKIP_SMUDGE=1` before `git clone`. Then:

1. Put the extracted archive at `STBV_Research_Assets/` in the repository root, or run `restore_assets.py` on the ZIP.
2. Create the benchmark files:

```bash
python benchmark/stbv_bench_v25.py
python benchmark/stbv_bench_v25b.py --benign 5000 --malicious 6200
python benchmark/stbv_bench_v25c.py
python ite_bench/build_ite_bench.py
```

3. Cache the two public models once, while online: `sentence-transformers/all-MiniLM-L6-v2` at `1110a243…` and `protectai/deberta-v3-base-prompt-injection-v2` at `90c9989b…`. Afterwards set `HF_HUB_OFFLINE=1` and `USE_HUB_KERNELS=NO`. Without them, recent transformers versions contact the hub at every switch between training and evaluation.

**Known traps**

- **Weights copied by hand** appear as modified in `git status`, and `freeze` then refuses to run. `git add` on that file clears it, because the content matches. `git lfs pull` avoids it.
- **Three versions of the v2.5 files exist.** Files made before 29 December 2026 have random template numbers. Texts, labels and grouping are the same in all versions, and so are the results. File hashes differ.
- **Windows writes these files with CRLF line ends, Linux with LF.** Their hashes therefore differ between systems. Freeze and run the sealed test on one machine.
- **The training audit** needs the archive's files at their original paths, not only in `STBV_Research_Assets/`.

## Which command and checkpoint is behind each result

| In the paper | Command in `papers/revision/` | Checkpoint |
|---|---|---|
| Confidence, ITE-Bench copies and template reuse | `paper_corrections.py` | Hard-mined (recorded), mixed |
| ITE-Bench table | `run_benchmarks.py ite`, then `benchmark_results.py` | Hard-mined |
| v2.5b, last two rows | `run_benchmarks.py v25b`, `b3_eval/v25_finetune/eval_hardmine_v25b.py` | Hard-mined |
| v2.5b, first three rows | Archived runs in `b3_eval/v25_finetune/` | Base, mixed, continued |
| Bare claim against scene report | `b3_format.py` | Hard-mined |
| Fusion rules | `semantic_comparison.py fusion` | Hard-mined (recorded scores) |
| B3 and TF-IDF on identical inputs | `semantic_comparison.py inputs` | Hard-mined |
| TF-IDF and intervals | `text_baseline.py`, `cluster_ci.py` | TF-IDF |
| Prompt guard | `guard_baseline.py` | ProtectAI |
| Field study | `field_results.py` | **Mixed**. See below |
| VeReMi | `veremi_mbd.py` | None, MBD only |
| CARLA decisions | `carla_rescore.py` on the recorded windows | Hard-mined |
| Second-computer CARLA check | [Commands, commits, device and outputs](carla_recheck/README.md) | Hard-mined |
| CARLA recordings | `deployment_eval/run_carla_paired.py` (live server) | Mixed |
| SUMO load | `sumo_queue.py` | Hard-mined |
| Load replay | `load_results.py` | Hard-mined |
| SUMO receiver | `sumo_claims.py receiver`, `receiver_timing.py` | Hard-mined |
| Cooperative perception | `collusion_study.py` | None, B3 is off |
| Adaptive attack | `adaptive_attack/run_adaptive_attack.py`, `results/adaptive_hardmined.json` | Hard-mined and mixed |

**Not in the paper:** the comparison for the unread-text fix, `unread_text_study.py`, results `results/unread_text_*.json`, commands in [UNREAD_TEXT_FIX.md](UNREAD_TEXT_FIX.md). On that branch the 256 tokens are the size of one window, not the limit of the message.

## What a checkout alone cannot rebuild

| Result | What is missing |
|---|---|
| Field study table | It is bound to the mixed model. Use `isce_config.yaml` from `ec3a7e53` and `evaluate_field.py` from `0626bace`, plus the field inputs in the archive. The table is then identical |
| Live CARLA runs | A CARLA server. The recorded windows are kept |
| The first three rows of the v2.5b table | Their checkpoints. The saved predictions remain |
| VeReMi | The public mixed-attack archive |
| 120 development scenes, sealed test | Custody files, never in the repository |

## Scripts that replace their output

`run_benchmarks.py`, `sumo_claims.py`, `sumo_queue.py` and `veremi_mbd.py` replace the file you name. These write to fixed places and replace archived files: `ite_bench/run_ite_ablation.py`, `baselines/run_baselines.py`, `field_results.py`, `b3_eval/v25_finetune/eval_hardmine_v25b.py`, the benchmark builders and everything in `figures_generated/scripts/`. Run them in a separate clone. The study scripts added in this revision refuse to replace a result file.

The comment beside `model_path` in `isce_config.yaml` quotes pipeline scores (F1 0.877, FPR 0.315) from before `confidence_aware_benign` was switched off. The current values are 0.918 and 0.189.
