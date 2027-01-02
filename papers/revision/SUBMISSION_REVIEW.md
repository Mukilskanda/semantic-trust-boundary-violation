# Submission branch: security fix and review of the paper

2 January 2027, branch `paper/change-7-submission`. It starts from `paper/change-4-paper-corrections` (`32fcfc60`). The system that the paper evaluates is commit `7367492e`.

**Left out on purpose:** the new claim reader, the merge with `main` and the other review fixes. They stay on `paper/change-6-combine-main` until after the submission. Word swaps, the receiver's 1-second check, the fusion rule, the weights and all thresholds are as before.

**An AI assistant wrote the fix and this review.** A person has to check both.

## 1. The fault and the fix

B3 read the first 256 tokens of a scene. The rest was cut off without notice. Text in unknown fields and failures of B3 were lost in the same way. **Root cause:** the decision engine could not tell "B3 found nothing" from "B3 did not read this".

Now long text is read in up to 8 overlapping windows. Unread text, an error, a malformed answer or no answer within 5 seconds per text gives at least Caution. An upstream Caution or Reject is never lowered. Details are in [UNREAD_TEXT_FIX.md](UNREAD_TEXT_FIX.md).

Closed on this branch in addition: text hidden in names, certificates and keys, a score that is not a number (it counted as full trust), and long texts whose word variants kept B3 busy.

## 2. Before and after

The same 742 constructed messages with the real model. They are development data and no estimate for real traffic.

| | Original | Now |
|---|---:|---:|
| Attacks accepted in long messages | 115 of 150 | 6 of 150 |
| Attacks accepted beyond the reading limit | 10 of 10 | 0 of 10 |
| Attacks accepted in unknown fields | 60 of 60 | 0 of 60 |
| Attacks accepted when B3 fails (error, empty answer, no number) | 120 of 120 | 0 of 120 |
| **Honest long messages with an alarm** | 4 of 150 | **21 of 150** |
| Honest messages beyond the limit with an alarm | 0 of 10 | 10 of 10 |
| Time for a normal message, median | 67 ms | 68 ms |
| Time for the longest message, median | 266 ms | 314 ms |

`tests/test_b3_input_completeness.py` has 99 tests. In the original code 78 of them fail, some only because the new interface is missing there. Now all pass.

**Attacks spread over several reports:** 4 of 180 were accepted. These were simple splits. An attacker who adapts the split may do better.

## 3. Historical results

- No earlier result, dataset or weight file changed since `7367492e`. New results have new names.
- All 33,293 recorded messages of v2.5b, ITE-Bench, STBV-Bench v2 and SUMO fit into one window, so B3 gets the same input as before.
- 700 random messages of v2.5b and ITE-Bench were decided again with the real model. All decisions are the same as the saved ones.
- The original review lacked a CARLA check. A second computer has since reproduced all 4,000 recorded decisions on both branches. See the [replay report](carla_recheck/README.md).

## 4. What remains open in the system

1. B3 still accepts attacks that it misjudges, and about a third of adaptive attacks succeed.
2. Attacks can be spread over windows (see above).
3. Honest long messages get more alarms. Honest messages over the limit always get Caution.
4. After a hanging call B3 stays unavailable until the call returns.
5. An instruction of up to three words joined without spaces still passes in a name field.
6. Known errors outside B3, repaired only on `change-6`: some damaged messages stop the pipeline with an error, slow cars can report a frozen position, headings of 359 and 1 degree count as opposite, the simulated PKI accepts self-made certificates, and the claim reader misreads sentences.
7. Not repaired anywhere: a neighbour with a clock 6 s ahead makes an honest message look old, and unsigned messages skip the PKI check.

## 5. Numbers in the paper

Recomputed from the saved files, all in agreement with the text: full pipeline on v2.5b with counts and families, ITE-Bench (B1+B2, B3, fusion rules), B3 against TF-IDF with intervals, hard-mined adaptive attack, CARLA table, SUMO load and receiver, load replay, VeReMi table, CP and collusion counts, calibration error.

Not recomputed in this review: the B1 row of ITE-Bench, the first four rows of the v2.5b table, keyword and ProtectAI baselines, the field table and the mixed adaptive row.

## 6. Weaknesses that could lead to a rejection

Most serious first. The first five were handled in the text of the paper on 2 January 2027. **Wording does not remove the weaknesses 2 to 4. It only states them.**

| | Weakness | In the paper now |
|---|---|---|
| 1 | PKI was never active in an experiment: no evaluation program passes a certificate authority, and the PKI module is a simulation. B1 was called "Secure Cryptographic Validation" but does no cryptography | Signatures are assumed valid, stated in the abstract, threat model, figure and running example. B1 is called "structural validation". Table I rates STBV as partial for communication |
| 2 | Fusion raises the same alerts as taking the more severe decision | Stated in the abstract and in contribution 2 |
| 3 | TF-IDF reaches F1 0.948, the full pipeline 0.918 | Both numbers stand side by side in the abstract |
| 4 | No independent test of semantic detection | Stated in the abstract, the methodology and as the most important next step. Only the sealed test can solve it |
| 5 | Closely related work was missing | Prompt Overflow and MistralBSM are cited, also DeBERTaV3, LoRA, temperature scaling, CARLA and SUMO |

Still open:

6. **The input is an assumption.** No V2X standard defines the free-text field. The motivation needs a source for such text in practice.
7. **High cost for honest traffic and low speed:** 18.9% alarms on v2.5b, 12 messages per second against 476.
8. **CARLA:** 771 of 2,390 attack windows are accepted, and all eight vehicles run in one town.
9. **No comparison with the closest systems,** and no learned detector on VeReMi.
10. **Artifacts are not public for reviewers** in a prepared form.
11. **The conclusion** gives no numbers and does not answer the research questions.

Smaller points: Table I is the authors' own rating without criteria (the text now says whose rating it is). The field table and Algorithm 1 are not referred to in the text. The checkpoints have several names. The references are not numbered in the order of citation.

## The probe with 55 messages

B3 alone with the final checkpoint: 28 of 30 attacks found, 1 of 25 honest messages flagged, precision 0.966, recall 0.933, **F1 0.949 (95% interval 0.885 to 1.000)**. Source: `b3_eval/v25_finetune/ablation_results/nontemplated_probe_v1_results.csv` and [the earlier review](../../docs/manuscript/NONTEMPLATED_PROBE_REVIEW.md).

**An AI assistant wrote these messages, and nobody has reviewed them.** The paper called the probe an external check and did not say this. Both mentions were removed. To use the probe again, people have to check its messages and labels, and the paper has to name their origin.

## 7. References

Details were read on the pages linked here.

| In the paper | Source |
|---|---|
| Zhou et al., *Prompt Overflow*, 2026 | [arXiv:2605.23196](https://arxiv.org/abs/2605.23196) |
| Hamhoum and Cherkaoui, *MistralBSM*, 2024 | [arXiv:2407.18462](https://arxiv.org/abs/2407.18462) |
| He, Gao and Chen, *DeBERTaV3*, ICLR 2023 | [arXiv:2111.09543](https://arxiv.org/abs/2111.09543) |
| Hu et al., *LoRA*, 2021 | [arXiv:2106.09685](https://arxiv.org/abs/2106.09685) |
| Guo et al., *On Calibration of Modern Neural Networks*, ICML 2017, pp. 1321-1330 | [PMLR 70](https://proceedings.mlr.press/v70/guo17a.html) |
| Dosovitskiy et al., *CARLA*, CoRL 2017, pp. 1-16 | [PMLR 78](https://proceedings.mlr.press/v78/dosovitskiy17a.html) |
| Alvarez Lopez et al., *Microscopic Traffic Simulation using SUMO*, ITSC 2018, pp. 2575-2582 | [DLR](https://elib.dlr.de/127994/) |

**Read Prompt Overflow and MistralBSM before submitting.** Both were read only in part. Not added for lack of space: S. Nayak, O. Gungor and T. Rosing, "Security in Collaborative Driving: A Survey of Threats, Defenses, and Emerging Trends," *Electronics*, vol. 15, no. 11, Art. 2389, 2026, [doi:10.3390/electronics15112389](https://doi.org/10.3390/electronics15112389).

## 8. Conference rules

Read on 2 January 2027 on the [conference pages](https://events.vtsociety.org/vtc2027-spring/).

- **The regular track is closed** (final extension 14 October 2026).
- **[Recent Results](https://events.vtsociety.org/vtc2027-spring/recent-results/)** is open until **1 February 2027**. Decision 15 March, final paper 15 April. It is described as "rapid publication of emerging work". The pages do not say whether these papers appear in IEEE Xplore. Ask the organizers.
- **Workshops** are open until **8 January 2027**. Workshop 9 covers security and resilience of connected mobility.
- **Length:** up to 7 pages. Pages 6 and 7 cost 100 USD each. Our draft has 7, with room for the statement on AI tools. Whether references count is not stated.
- **AI tools:** they may improve text that authors wrote, not write it. Their use must be disclosed in the acknowledgment. **The paper has no such sentence yet, and many sentences were drafted by an AI tool** ([list](REWORD_CHECKLIST.md)).
- Not stated on these pages: blind review, paper size, fonts, PDF eXpress.

## 9. What would help most

Without new experiments:

1. Reword the sentences in [REWORD_CHECKLIST.md](REWORD_CHECKLIST.md) and add the statement on AI tools. The paper has room for about three lines in the acknowledgment.
2. End with the answers to the four research questions.
3. Give reviewers access to code and benchmark.

With new work, which needs approval:

1. The sealed test with outside writers and labellers. This matters most.
2. One learned detector on the same VeReMi split.

Completed on a second computer: the recorded CARLA decision check. See the [handoff](CARLA_HANDOFF.md) for remaining receiver and event-tag work.

## Changed in the paper

No measured number was changed. The changes are:

- the points of section 6
- the limitation now also names text in fields that the scene does not show
- v2.5b also guided the choice of the final checkpoint
- the model is named DeBERTa-v3-small. The weights have its size (6 layers of width 768), and an earlier review of the project names it. The library calls the architecture "deberta-v2"
- the precision of 0.856 left the abstract and is still in Table IV
- five repeated or introductory sentences were cut or shortened

## Repeat it

```bash
R=papers/revision/results
python -m pytest -q tests/test_b3_input_completeness.py
python papers/revision/unread_text_study.py decisions $R/unread_text_submission.json
python papers/revision/unread_text_study.py latency $R/unread_text_latency_submission.json
python papers/revision/unread_text_study.py spread $R/unread_text_spread.json
python papers/revision/unread_text_study.py compare $R/unread_text_before.json $R/unread_text_submission.json
```
