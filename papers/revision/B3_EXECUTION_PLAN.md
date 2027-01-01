# B3 execution plan

Written on 2 January 2027, after the [audit](B3_PLAN_AUDIT.md) and before any training. Later changes are marked with their date.

## Data

`python papers/revision/b3_pilot_data.py b3_eval/v25_finetune/data/pilot` writes 300 simulated situations, 60 per family, and a manifest (seed 20270102). The folder is not in Git, and the build is deterministic.

| Part | Situations | Examples | Use |
|---|---:|---:|---|
| Train | 180 | 1,080 | Fitting every learned method |
| Validation | 40 | 240 | Learning rate, epoch, lexical settings, the gate for D and E |
| Calibration | 30 | 180 | Temperature |
| Test | 50 | 300 | Scored once per selected candidate |

Two thirds of the examples have decisive evidence. Situations, sites and claims never cross parts. Training shares no claim wording with the other parts, and the test shares none with any part. Validation and calibration share their wording. Evidence phrases are the same in all parts.

## Candidates

| | Start | Input | Loss |
|---|---|---|---|
| A | Active model, unchanged, with its normal word swaps and temperature | Claim. Claim and evidence. Scene report with the evidence as a roadside message | none |
| B | Base checkpoint | Claim | Binary |
| C | Base checkpoint | Claim and evidence as a pair | Binary |
| D | Base checkpoint | As C | Binary + 0.25 × relation (supported, contradicted, insufficient) |
| E | Base checkpoint | As D | As D + 0.25 × ranking with margin 0.5 between the same claim with opposite evidence |

LoRA rank 16, alpha 32, dropout 0.05. Batches of two whole situations (12 examples). Learning rates 1e-5, 5e-5 and 2e-4, up to 10 epochs, stop after two without a lower validation loss. Seeds 1, 2 and 3. The proposal had two learning rates and five epochs. The third rate and the longer limit were added because one epoch has only 90 steps. F (worst-group training) is not planned: 36 situations per family are too few to tell a weak family from noise.

## Comparators

- TF-IDF and logistic regression on the same training rows. The grid covers words (1–2), characters (3–5) and both, inputs claim, evidence, joined, separate fields, and fields with every claim word × evidence word, four regularisations and two document frequencies. The best validation F1 is the primary comparator.
- The direct rule with the existing text extractor, and with the coded meaning as an upper bound.

## Measures

On decisive examples: F1, recall, false positive rate, precision, AUROC, AUPRC, log loss and Brier score after temperature, both claims correct per situation and state, and ranking accuracy for the same claim with opposite evidence. Also the change of the probability when an irrelevant sentence is added, and the alert rate without decisive evidence. Differences use 5,000 paired resamples, seed 42, over situations and again over wordings, with all three seeds pooled.

## Amendment of 2 January 2027, before the test part was scored

Candidate C did not learn. At 5e-5, 2e-4 and 5e-4 its training loss stayed at 0.69 to 0.70, the value of guessing. The code is not the cause: the same model learned 12 situations perfectly in 336 steps. In a matched block no single word predicts the label, so training must find the comparison itself, and the base checkpoint was never trained to compare two texts.

- **New candidate N.** C's data and loss, started from `cross-encoder/nli-deberta-v3-small` (Apache-2.0, SHA-256 `ebc79588…`). It is the same DeBERTa-v3-small architecture, already trained to decide whether one text contradicts another. Evidence is the premise and the claim the hypothesis. Its contradiction output starts as "attack" and its entailment output as "honest".
- **N0** is N before training.
- **D and E use N's start and input**, because C's start fails gate 1. Gate 1 now applies to N.
- **B has one learning rate**, 5e-5. By design it can only be at chance.
- Training uses 16-bit precision. The network lookups of the model library are switched off.
- **More lexical comparisons.** The best lexical validation F1 (0.667) belongs to an evidence-only model that flags every claim. It stays the primary comparator as planned. N is also compared with the best joined model and the best model with word pairs.
- This choice was made on the validation part, which has one claim wording per family. The test part has two others.

## Gates

1. **D and E are trained only if** C has a higher validation F1 than the best lexical model in all three seeds, and gets both claims right in at least 70% of validation pairs.
2. **A candidate is worth a confirmatory study only if**, on the test part, its F1 exceeds the best lexical model and the lower end of the interval is above zero over situations and over wordings, the false positive rate is not higher, and the lower end of the recall difference is at least −5 points.
3. No pilot result changes production. That needs fresh situations written by people, the regression suite, and approval.

**Stop** if a part leaks into another one, if a claim-only or evidence-only model beats chance clearly on validation, or if a run diverges in all seeds.

## Budget

One GPU with 4 GB, at most two training processes at once. 9 runs each for C and N, 3 for B, and 3 each for D and E at N's learning rate.

## Commands

```bash
python papers/revision/b3_pilot_data.py b3_eval/v25_finetune/data/pilot
python papers/revision/b3_pilot.py lexical
python papers/revision/b3_pilot.py train C --seed 1 --lr 5e-5
python papers/revision/b3_pilot.py report papers/revision/results/b3_pilot.json
```
