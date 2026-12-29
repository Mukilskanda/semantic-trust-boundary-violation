# Change 5: benchmark contamination and clean evaluation status

## Finding

STBV-Bench v2.5b was initially generated as a template-disjoint evaluation sibling of v2.5. It cannot be treated as an untouched final test set for the current hard-mined checkpoint. The hard-mining report states that the prior checkpoint's v2.5b false positives and false negatives were inspected and used to choose the families and patterns for new training examples. Those examples were described as fresh paraphrases and the duplicate audit reports no exact or high-cosine matches. This rules out copied rows under the stated audit, but it does not undo the information flow from test errors into training-data design and checkpoint selection.

The repository also contains v2.5b threshold and confidence-policy sweeps. They use the final checkpoint and benchmark labels to compare operating points. Calibration temperature fitting uses a separate calibration split, but that does not make v2.5b independent of hard-mining and downstream policy analysis.

## Data-flow audit

| Data / artifact | Recorded use | Independence status for current final checkpoint |
|---|---|---|
| Original B3 fine-tuning data | The original B3 training corpus is not present; `B3_DATA_PROVENANCE_REPORT.md` says it cannot be recovered from this repository. | Cannot rule out all prior distributional overlap. |
| STBV-Bench v2.5 | Source for mixed-corpus fine-tuning and training/validation splits. | Training/development data. |
| STBV-Bench v2.5c | Described as training-only augmentation, generated with a separate template bank. | Training data; not a test candidate. |
| STBV-Bench v2.5b | Initially generated with a separate template bank and reported as evaluation-only. The hard-mining report then uses the prior checkpoint's 332 FP and 262 FN to select new training examples; final checkpoint and policy comparisons are also reported on v2.5b. | Development-influenced. Do not describe its current-checkpoint metrics as untouched held-out estimates. |
| Hard-mining rows | Described as newly written examples targeting v2.5b error clusters; audits check duplicate/near-duplicate similarity. | Their design was informed by v2.5b outcomes, even if no row was copied. |
| Calibration split | `calibrate_hardmine_checkpoint.py` fits temperature on `b3_eval/data/calibration_split.jsonl`. | Separate from v2.5b by the recorded script; does not resolve the hard-mining feedback. |
| Threshold/policy sweeps | `scratch_threshold_sweep.py` and `scratch_confidence_aware_sweep.py` explicitly read v2.5b and vary decision policy against its labels. | Additional development use. |
| ITE-Bench | Its audit reports zero exact text overlap with v2.5b and one exact match with v2.5c. It is used for layer ablations, not as a fresh, frozen semantic test. | Keep as an ablation benchmark; do not promote it to a clean final semantic test. |
| External semantic corpus ($n=117$) | Independently authored/generated and not built with the STBV generator. The current hard-mined checkpoint was evaluated on it to select seeds for adaptive-attack evaluation. The committed headline result is for an older checkpoint; the hard-mined result file referenced by the run report is absent from this workspace. | A useful small external cross-check, but not a replacement for a clean large final test. Current-checkpoint metrics need a reproducible rerun. |

## Evidence limits

- The hard-mining report explicitly names `direct_classifier_pmalicious.csv` from v2.5b as its error-mining source and says those observed clusters drove new training examples.
- Its duplicate audit asks whether newly authored examples resemble v2.5b text. A zero-match result does not test whether v2.5b labels and errors influenced example selection.
- The hard-mining report describes 91 new rows, while the leakage-audit script header says 110. The referenced `hardmine_v1_raw.jsonl` is absent from this workspace, so this discrepancy and the exact row-level provenance cannot be independently resolved here.
- The v2.5b dataset file and several final-checkpoint result artifacts referenced by reports are also absent from this workspace. Their recorded findings can be cited as repository documentation, but cannot be recomputed from the files currently available.
- A read-only attempt to score the present hard-mined checkpoint on the 117-message corpus failed before inference because the local Transformers/torchvision installation cannot import DeBERTa (`torchvision::nms` operator mismatch). No result file was changed and no new metric was produced.

## Recommended clean evaluation protocol

1. Freeze the current model, tokenizer, calibration temperature, semantic-risk thresholds, and TrustPolicy before any test scoring.
2. Obtain a new, independently authored or externally sourced corpus that was not used for training, hard-example selection, threshold choice, or checkpoint selection. Do not carve a new test subset from v2.5b after its errors have already informed hard-mining.
3. Record provenance for every row: source, authoring process, date, label rationale, attack family, prompt/template lineage, and a stable group identifier linking paraphrases or variants.
4. Before model scoring, assign whole groups to train/development/frozen-test partitions with a recorded seed. Keep each template family, prompt lineage, conversation, and paraphrase group in one partition. Use train for fitting, development for model and threshold decisions, and test once after the full system is frozen.
5. Run exact, normalized-text, template/group-ID, and near-duplicate checks across partitions. Publish the thresholds and flagged-pair counts; manually adjudicate high-similarity pairs without using test scores to redesign the model.
6. Freeze the test manifest and content hashes. The test owner should not expose test labels or per-example outputs during development. Record the checkpoint hash and configuration in the evaluation manifest.
7. Recompute B3 metrics, full-pipeline metrics, per-family metrics, calibration, confusion matrices, and any threshold-dependent comparisons on the frozen test. Keep v2.5b results as development-set diagnostics.

### Reproducible split and leakage-check pseudocode

```text
input: independently sourced rows with text, label, family, source,
       template_id, prompt_id, paraphrase_group_id
seed: publish before model scoring

normalize text; hash normalized text
group rows by the transitive closure of shared template_id, prompt_id,
  paraphrase_group_id, or exact-text hash
assign whole groups to train/development/test with the published seed,
  approximately 70/15/15 by row count, stratifying only where group
  structure permits; never split a group to hit an exact row count
assert pairwise disjoint group IDs, template IDs, and normalized text hashes
compute and publish cross-partition near-duplicate pairs using a declared
  similarity model and threshold; adjudicate before test labels are used
freeze each partition's row IDs and content hashes in a signed manifest
train and tune only on train/development; score test only after freezing
the model, tokenizer, temperature, risk thresholds, and policy
```

This is a protocol, not a claim that a clean partition has already been created. The required independent source corpus is not present in the workspace.

## Results requiring a clean rerun

At minimum, rerun the v2.5b headline direct-classifier F1/AUC, full-pipeline precision/recall/F1/FPR, confusion matrix, per-family results, benchmark-derived checkpoint comparisons, and all v2.5b threshold/confidence-policy sweeps on the new frozen test. Existing v2.5b values remain valid as measurements on that benchmark, but cannot support an independent final-test claim after benchmark-guided hard-mining.

Until a new frozen test and its current-checkpoint inference are available, the manuscript should identify v2.5b as development-influenced and state that large-scale independent semantic evaluation remains outstanding. No clean test split can be produced from the existing v2.5b examples after their error patterns have already guided development.
