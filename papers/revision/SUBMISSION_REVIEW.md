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
- CARLA was not checked, because it does not run on this computer.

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

Most serious first.

1. **PKI was never active in an experiment.** No evaluation program passes a certificate authority, and the PKI module is an in-memory simulation. The paper shows PKI as a stage, gives "PKI/B1 report a valid certificate (1.00)" in the running example, and rates itself "full" for communication in Table I. It must say that valid signatures were assumed.
2. **B1 is called "Secure Cryptographic Validation"** but checks replay, age and plausibility. It does no cryptography.
3. **The fusion brings no measured gain.** Taking the more severe decision raises the same alerts. On v2.5b fusion only turns 313 Cautions into Rejects, 210 of them on honest messages. The paper says so, but title, abstract and contribution 2 still lead with fusion.
4. **A word-count model does as well.** TF-IDF reaches F1 0.948, the full pipeline 0.918.
5. **No independent test of semantic detection.** v2.5b guided development, and the semantic part of ITE-Bench repeats training templates. The probe with n=55 is mentioned without its result.
6. **The input is an assumption.** No V2X standard defines the free-text field. The motivation needs a source for such text in practice.
7. **High cost for honest traffic and low speed:** 18.9% alarms on v2.5b, 12 messages per second against 476.
8. **CARLA:** 771 of 2,390 attack windows are accepted, and all eight vehicles run in one town.
9. **No comparison with the closest systems.** SafeCoop and Guarded-V2X are discussed but not compared, and no learned detector is compared on VeReMi.
10. **Artifacts are not public,** so reviewers cannot repeat anything.
11. **Much material in 7 pages.** The conclusion gives no numbers and does not answer the research questions.

Smaller points: "We formalize" describes a definition in words. Table I is the authors' own rating without criteria. The field table and Algorithm 1 are not referred to in the text. The checkpoints have several names (final, hard-mined, continued, historical, mixed, previous, current).

## 7. Missing references

| Reference | Why |
|---|---|
| Zhou et al., *Prompt Overflow: What the Guardrail Inspects Is Not What the Model Infers*, [arXiv:2605.23196](https://arxiv.org/abs/2605.23196), 2026 | The same weakness as our unread text, for general guard models. It reports that overlapping windows can be bypassed too |
| Hamhoum and Cherkaoui, *MistralBSM*, [arXiv:2407.18462](https://arxiv.org/abs/2407.18462), 2024 | A language model as misbehavior detector on VeReMi attacks. The abstract reports 98% accuracy, on other attacks and windows than ours |
| Nayak, Gungor and Rosing, *Security in Collaborative Driving*, [Electronics 15(11), 2389](https://doi.org/10.3390/electronics15112389), 2026 | Recent survey that includes language models |
| DeBERTa, LoRA, temperature scaling, CARLA, SUMO | Used in the paper without a reference |

The first three were found by web search and read only in part. **Read them before citing.**

## 8. Conference rules

Read on 2 January 2027 on the [conference pages](https://events.vtsociety.org/vtc2027-spring/).

- **The regular track is closed** (final extension 14 October 2026).
- **[Recent Results](https://events.vtsociety.org/vtc2027-spring/recent-results/)** is open until **1 February 2027**. Decision 15 March, final paper 15 April. It is described as "rapid publication of emerging work". The pages do not say whether these papers appear in IEEE Xplore. Ask the organizers.
- **Workshops** are open until **8 January 2027**. Workshop 9 covers security and resilience of connected mobility.
- **Length:** up to 7 pages. Pages 6 and 7 cost 100 USD each. Our draft has 7 and is full. Whether references count is not stated.
- **AI tools:** they may improve text that authors wrote, not write it. Their use must be disclosed in the acknowledgment. **The paper has no such sentence yet, and several sentences were drafted by an AI tool** ([list](PAPER_CORRECTIONS.md)).
- Not stated on these pages: blind review, paper size, fonts, PDF eXpress.

## 9. What would help most

Without new experiments:

1. State that signatures were assumed valid, and rename or explain B1.
2. Lead with what was measured: reading the text finds attacks that the other layers pass, physical evidence beats wording, and what this costs. Present fusion as a design choice.
3. Reword the sentences drafted by AI and add the disclosure.
4. Add the references of section 7.
5. Give the result of the n=55 probe or remove it.
6. End with the answers to the four research questions.
7. Publish code and benchmark, or give reviewers access.

With new work, which needs approval:

1. The sealed test with outside writers and labellers. This matters most.
2. One learned detector on the same VeReMi split.
3. CARLA decisions with the fixed version, on another computer.

## Changed in the paper

Two corrections, no number: the limitation now also names text in fields that the scene does not show, and v2.5b also guided the choice of the final checkpoint. Both need rewording by the authors.

## Repeat it

```bash
R=papers/revision/results
python -m pytest -q tests/test_b3_input_completeness.py
python papers/revision/unread_text_study.py decisions $R/unread_text_submission.json
python papers/revision/unread_text_study.py latency $R/unread_text_latency_submission.json
python papers/revision/unread_text_study.py spread $R/unread_text_spread.json
python papers/revision/unread_text_study.py compare $R/unread_text_before.json $R/unread_text_submission.json
```
