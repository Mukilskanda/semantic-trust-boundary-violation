# B3 pilot: decision memo

2 January 2027. [Audit](B3_PLAN_AUDIT.md) · [Plan](B3_EXECUTION_PLAN.md), committed in `c1e8ca3c` before the test part was scored · [Results](results/b3_pilot.json) · [Predictions](results/b3_pilot.jsonl) · [Example blocks](B3_PILOT_EXAMPLES.md)

**Decision: keep the current model.** A model that reads the claim together with the evidence learns the task and word models do not. But it failed one condition of the gate, and the data is simulated.

## Results on the test part

200 examples with decisive evidence, from 50 simulated situations. Means of three seeds, with the range for F1.

| Method | Input | F1 | Recall | False positive rate | Both claims right |
|---|---|---:|---:|---:|---:|
| TF-IDF, evidence (primary comparator) | Evidence | 0.667 | 1.000 | 1.000 | 0.000 |
| TF-IDF, best with word pairs | Both | 0.571 | 0.580 | 0.450 | 0.180 |
| TF-IDF, best joined | Both | 0.489 | 0.460 | 0.420 | 0.180 |
| A, today's B3 | Scene report with evidence | 0.351 | 0.270 | 0.270 | 0.270 |
| B, trained on claims only | Claim | 0.586 (0.46–0.66) | 0.757 | 0.757 | 0.123 |
| C, both, from B3's base model | Both | 0.608 (0.50–0.67) | 0.823 | 0.827 | 0.050 |
| N0, public entailment model, untrained | Both | 0.745 | 0.890 | 0.500 | 0.410 |
| **N, entailment model, trained** | Both | **0.891** (0.87–0.93) | 0.847 | 0.053 | 0.817 |
| D, N with the relation loss | Both | 0.915 (0.91–0.93) | 0.877 | 0.040 | 0.850 |
| E, D with the ranking loss | Both | 0.915 (0.88–0.93) | 0.893 | 0.060 | 0.833 |
| Direct rule, reads the text | Both | 0.000 | 0.000 | 0.000 | 0.000 |
| Direct rule, given the coded meaning | Both | 1.000 | 1.000 | 0.000 | 1.000 |

The evidence model flags every message, which gives F1 0.667 on balanced data. F1 alone is therefore misleading here.

| Difference in F1 | Value | 95% interval, situations | 95% interval, wordings |
|---|---:|---|---|
| N − primary comparator | +0.225 | 0.159 to 0.279 | 0.067 to 0.329 |
| N − TF-IDF with word pairs | +0.320 | 0.252 to 0.382 | 0.180 to 0.432 |
| N − N0 | +0.147 | 0.082 to 0.206 | 0.005 to 0.265 |
| D − N | +0.024 | 0.010 to 0.039 | 0.000 to 0.060 |
| E − N | +0.023 | 0.006 to 0.045 | −0.003 to 0.072 |

## The gate

| Condition for N, D and E | N | D | E |
|---|---|---|---|
| F1 above the primary comparator, both intervals above zero | Yes | Yes | Yes |
| False positive rate not higher | Yes | Yes | Yes |
| Recall interval not below −5 points | **No** (−23.7) | **No** (−19.7) | **No** (−16.0) |

The recall condition fails because the comparator flags everything and so misses nothing. Against the two word models that do separate the classes, N has 27 to 39 points higher recall. The gate was not changed afterwards. Whether a confirmatory study is worth doing is the team's decision.

## Where it fails

- **Route instructions from an authority: 58 of N's 62 errors**, out of 120 predictions in that family. The other four families have 4 errors in 480. The model confidently accepts "use Route 834" although the operator record says the diversion is withdrawn. In training, this family's evidence is a record and not a measurement.
- **It does not know when to stay silent.** Without decisive evidence, N still raises an alert in 56% of cases, D in 43% and E in 53%. A receiver would have to check for sufficient evidence first.
- **Irrelevant text matters.** One added sentence without any bearing changes 4 to 23 of 300 decisions.

## What this means

1. Today's B3 makes no use of evidence. With evidence in its scene report it stays at chance (AUROC 0.51).
2. The starting point decides. B3's base model did not learn to compare two texts, with any learning rate. The same architecture, pretrained on entailment, did.
3. The direct rule is perfect when it understands the claim, and understands none of the 200 when it must read the text. **Better claim reading is the cheaper improvement to try first.** It keeps the physical check transparent.
4. D and E help little, and not clearly over wordings. Three seeds and two test wordings per family cannot rank them.

## Limits

None of the 600 different pilot claims overlaps with known training or evaluation text (highest character similarity 0.27, highest cosine 0.79). Labels follow from a simulation that we wrote. The test part has ten claim wordings. Evidence phrases are the same in training and test. Nothing here estimates performance on real drivers' messages, and the comparison with word models depends on blocks that were built to defeat them.

## Before a confirmatory study

Fresh situations written and labeled by people, with new evidence phrasing and more authority records. A sufficiency check before the model. Five seeds. Then the regression suite: ITE-Bench, SUMO, recorded CARLA, adaptive attacks. Not done here, because no candidate passed the gate: the regression runs, temperature and threshold changes for production, and worst-group training (F).
