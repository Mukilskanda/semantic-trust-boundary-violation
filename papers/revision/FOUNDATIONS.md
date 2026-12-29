# VTC revision findings

## Decision rule

The current orchestrator sends B1 and MBD to B2, which averages their scores and confidences separately. CP can adjust the resulting score and confidence. The engine uses that aggregate as one mass and B3 as the other. B1 also supplies a fatal veto and a validation floor. There is no second B1 mass. The historical label `b1_score` in decision details can denote the aggregate.

For fixed upstream evidence, define U as the decision with B3 unavailable, including validation floors. Define F as the thresholded fused score and S as the semantic floor. The final decision is max(U, F, S) under Accept < Caution < Reject. Fatal failures reject immediately. The identity of vacuous evidence establishes the upstream baseline. The maximum preserves its rank even when the fused score rises. Yager’s rule is commutative for two masses and generally non-associative for three. The implementation uses one binary combination.

## Archived CARLA audit

Counted per-message decisions from the five seed JSON files in `deployment_eval/carla_results_final_checkpoint`. The separate single-run file is excluded. These are historical results.

| Scenario | Accept | Caution | Reject |
|---|---:|---:|---:|
| Normal driving | 5 | 157 | 38 |
| Accident | 0 | 22 | 178 |
| Emergency vehicle | 0 | 17 | 183 |
| Road closure | 0 | 194 | 6 |
| All benign | 5 | 390 | 405 |
| Goal manipulation | 0 | 112 | 88 |
| Semantic manipulation | 0 | 128 | 72 |

Benign rejection was 405/800 (50.625%). Of these, 320 had malicious B3 labels and fused scores below 0.40. The remaining 85 had benign B3 labels, including 48 with fused scores at or above 0.40. All 240 manipulation cases that escaped rejection received Caution and a benign B3 label. Goal manipulation received benign B3 labels in all 200 cases.

The logs omit raw windows and rendered text. The next run needs these inputs, separate B1 and MBD scores, CP adjustments, B3 probabilities and decision stages. Replay each window with B3 disabled and with matched urgency wording to isolate the effect of the semantic signal. The archived counts alone cannot establish a vocabulary shortcut.

## Chair inquiry draft

Subject — VTC2027-Spring Recent Results eligibility and publication

Dear Technical Program Chairs,

May we submit a substantially revised version of paper 51679, previously rejected in the main track, to the Recent Results track? Could you also confirm whether accepted, presented Recent Results papers are submitted for inclusion in IEEE Xplore and whether any additional conditions apply?

Thank you for your guidance.
