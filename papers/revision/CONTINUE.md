# Continue the STBV revision

This research branch starts at `147d281211be7c61798ecfb04063436cf103f140`. Start with the [master plan](../../docs/plans/STBV_Master_Plan.docx), [progress log](PROGRESS_LOG.md), [draft](vtc_revision.pdf), [development experiments](DEV_TEST.md) and [independent test protocol](SEALED_TEST.md). Keep historical outputs and candidate models distinct. The reserved-site field study and all inspected cases are development evidence. The new independent test requires separate custody.

## Second revision

Branch `paper/change-2-assignment` starts at `8e4c3461`. It changes no production default, checkpoint or pass rule. Read these first:

| Question | File |
|---|---|
| What was run, and what came out | [Progress log](PROGRESS_LOG.md), part "Second revision" |
| How to reproduce each table | [REPRODUCE.md](REPRODUCE.md) |
| Should B3 be replaced | [B3_DECISION_MEMO.md](B3_DECISION_MEMO.md) |
| What answers each reviewer | [REVIEWER_RESPONSE.md](REVIEWER_RESPONSE.md) |
| Which field dataset next | [DATASETS.md](DATASETS.md) |
| How to practise the sealed test | [SEALED_TEST.md](SEALED_TEST.md), "Practise first" |

**Decisions for the team**

1. Receiver sampling every 0.5 s or 0.1 s in place of 1 s. Fewer honest timeouts, no false forward in the tests.
2. Repair of the word swaps that damage words (`_generate_tta_variants`). It changes every recorded probability.
3. The claim reader is repaired, see [CLAIM_READER_FIX.md](CLAIM_READER_FIX.md). Open: should it also read a claim that comes with an instruction ("closed, take the ring road")? Decide before the 120 development scenes are scored.
4. Yager fusion or the simpler maximum rule. Both raise the same alerts.
5. Whether the sealed test scores the sensor readings. The path is ready and switched off.
6. Whether to collect human-written situations for a B3 that reads evidence.

## Fix 1 of the audit

Branch `paper/change-3-unread-text` starts at `7367492e`. It changes the production default on purpose: B3 reads long messages to the end, and a message that B3 could not read gets at least Caution. Read [UNREAD_TEXT_FIX.md](UNREAD_TEXT_FIX.md). The paper still describes the old behaviour. Before its text or numbers change, the recorded CARLA decisions have to be repeated with the new code, and a second person should check the fix. The other audit recommendations are not started.

## Fix 3 of the audit: the paper

Branch `paper/change-4-paper-corrections` starts at `1c5a2613`. It corrects errors in the paper, cites two missed papers and cuts it to 7 pages. Read [PAPER_CORRECTIONS.md](PAPER_CORRECTIONS.md), which also lists the new sentences that the authors must check and reword before submission.

## Checkout and verify

Use Git LFS for the hard-mined B3 checkpoint. Avoid downloading unrelated weights and preserve exact bytes for frozen inputs.

```powershell
$env:GIT_LFS_SKIP_SMUDGE = "1"
git clone -c core.autocrlf=false --single-branch --branch paper/change-1-trust-engine https://github.com/Mukilskanda/semantic-trust-boundary-violation.git
cd semantic-trust-boundary-violation
git lfs pull --include="b3/solution_stb/b3_semantic_gate/model/semantic_gate_v3_mixed_lora_hardmine_merged/model.safetensors" --exclude=""
Get-FileHash b3/solution_stb/b3_semantic_gate/model/semantic_gate_v3_mixed_lora_hardmine_merged/model.safetensors
```

The expected SHA-256 is `d126cc3cb998a4717fa833859c6affcd1320f4d60f38c3c98f9cf175720b3759`. A small LFS pointer cannot run inference. The asset archive also includes the verified weights.

## External inputs

Ask the project owner for `STBV_Research_Assets.zip` and the private handover packet. The research archive contains historical training and continuation splits, the benchmark sources, ITE-Bench inputs, 511NY snapshots, V2X-Seq TFD example, field inputs, adapter weights and configuration. Verify the embedded SHA-256 manifest. Extract in a separate temporary directory and copy the missing paths into a disposable checkout. Replace the mixed model pointer with the verified weight if necessary. Keep the branch copies of existing files. The archive preserves the original local provenance paths in training manifests. For exact historical verification perform the audit on the extracted original assets and compare with `training_audit.json`.

The supplied archive has SHA-256 `a2ad0d44665d40f293b72e900ba1793fa6e0354c2d075e8fc04d6cef294d7779`. To restore it directly from the repository root, use the following command. The script checks the archive hash and every entry, preserves the public audit's relative checkpoint path and replaces only a matching Git LFS pointer. The archive holds the mixed weights. The active hard-mined weights still need the LFS command above.

```powershell
python papers/revision/restore_assets.py ../STBV_Research_Assets.zip
```

Install SUMO and netconvert on PATH, and install a matching CARLA 0.9.16 server and client for live experiments. Use Python 3.12 for CARLA. The field training environment used Python 3.13, CUDA PyTorch 2.7.1+cu118, transformers 5.12.1, PEFT 0.20.0, SciPy 1.16.3, scikit-learn 1.7.2, requests 2.32.3, sentence-transformers 5.6.1 and TraCI 1.27.0. The root requirements describe a different environment. Check the GPU and model availability on each host. Cache the pinned MiniLM revision from the protocol before screening. Use the authoritative source archives under their access terms.

## Initial checks

```powershell
python tests/verify_dependency_graph.py
python -m pytest -q tests/test_decision_non_relaxation.py tests/test_claim_check.py tests/test_receiver.py tests/test_motion_claim.py tests/test_carla_pipeline.py pipeline/tests/test_b3_ensembling.py
python tests/test_pki_mbd_cp_integration.py
python papers/revision/verify_training.py
python papers/revision/claim_results.py
python papers/revision/load_results.py
python papers/revision/field_results.py
python -m deployment_eval.audit_carla_paired deployment_eval/results/carla_paired/1798482113312408000
```

The field table requires the exact frozen input files. On Windows use the original path separators in the freeze manifest. Some runners use exclusive output creation. Work in a separate copy with a fresh output directory for reruns. Never replay a reserved test to tune a candidate. Keep STBV-Holdout outside this checkout.

The revised motion path has an optional single-track check. The default requires two sources. The 50/70 honest releases and zero false forwards describe a regression on inspected data. The field adapter is experimental. The active checkpoint is the hard-mined model since 29 December 2026. The CARLA windows were re-decided with it, and the load replay and the SUMO claim and receiver studies were rerun with it. The live CARLA runs used the mixed model. The motion replay and field inputs were repeated with the active model on 2 January 2027, with the same outcomes. The historical CARLA and SUMO studies predate later policy changes. Re-freeze the full system before the next independent study.
