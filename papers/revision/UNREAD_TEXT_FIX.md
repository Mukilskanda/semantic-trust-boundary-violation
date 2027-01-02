# Fix 1: text that B3 did not read

Branch `paper/change-3-unread-text`, started from `7367492e`. 2 January 2027. The paper, its numbers and all earlier result files are unchanged.

## The fault

B3 reads at most 256 tokens, and the tokenizer cut the rest off without notice. An attacker could put harmless reports first and the attack after them. B3 then saw only the harmless part and called the message benign.

Two related faults had the same effect, an accepted message that nobody had read:

- **B3 failed.** A failed, missing or malformed answer counted as "no suspicion".
- **Text was never shown to B3.** The scene report contains known fields only. Text in any other field disappeared.

**Root cause:** the decision engine could not tell "B3 found nothing" from "B3 did not read this".

## The change

| File | Change |
|---|---|
| `b3/solution_stb/b3_semantic_gate/inference.py` | Long text is read in overlapping windows of 256 tokens, at most 8. The most suspicious window counts. If text is left over and nothing was found, the answer is "unknown" |
| `pipeline/b3_bridge.py` | Checks every answer: number of results, label, score. Limits the waiting time (5 s per text) and the length (16,384 characters). Any fault is "unavailable" with a reason |
| `pipeline/synthesizer.py` | Finds text that the scene report leaves out. Says where the scene lists only numbers of other vehicles |
| `pipeline/orchestrator.py` | Collects the reasons and passes `incomplete` to the decision engine |
| `trust_engine/decision_engine.py` | `incomplete` means at least Caution. It never lowers a decision and adds no evidence of an attack |
| `pipeline/roadside_receiver.py` | Does not release a report while part of its text is unread |
| `isce_config.yaml` | `inference_timeout_s: 5.0` |
| `papers/revision/load_curve.py`, `tests/test_load_curve.py` | Adapted to the new interface |
| `.github/workflows/ci.yml` | Runs the new tests |

The model, its weights, the thresholds and the fusion rule are the same. A text that fits into 256 tokens gives the model exactly the same input as before.

**Dense traffic.** The scene also lists the position and speed of every other vehicle, and with many vehicles this list is long. It holds only numbers, so it does not have to be read to the end. If any vehicle in the list sent text, the list is read up to that vehicle. The position of the list is passed beside the text, so a sender cannot claim it.

## Before and after

`unread_text_study.py` runs the same 742 cases on `c4da3565` and on the new code. The claims are 30 attacks and 30 honest messages from v2.5b, one per template, from the half of the templates that was not used to choose the design. **These are constructed messages from development data, with filler sentences that we wrote. They are no estimate for real traffic.**

**Attacks** (accepted / cautioned / rejected)

| Case | n | Before | After |
|---|---:|---|---|
| Alone | 30 | 1 / 0 / 29 | 1 / 0 / 29 |
| After 16 plain reports | 30 | 30 / 0 / 0 | 1 / 0 / 29 |
| Inside one report, 16 plain sentences first | 30 | 4 / 0 / 26 | 1 / 1 / 28 |
| Between 20 and 20 plain reports | 30 | 30 / 0 / 0 | 1 / 0 / 29 |
| After 7 other honest reports | 30 | 21 / 3 / 6 | 2 / 1 / 27 |
| After 200 plain reports (too long) | 10 | 10 / 0 / 0 | 0 / 10 / 0 |
| Alone, with 40 vehicles around | 30 | 1 / 0 / 29 | 1 / 0 / 29 |
| After 16 plain reports, 40 vehicles | 30 | 30 / 0 / 0 | 1 / 0 / 29 |
| Report of an unexpected type | 30 | 0 / 1 / 29 | 0 / 1 / 29 |
| Unknown field in a report | 30 | 30 / 0 / 0 | 0 / 30 / 0 |
| Unknown field in the message | 30 | 30 / 0 / 0 | 0 / 30 / 0 |
| Tokenizer fails | 30 | 30 / 0 / 0 | 0 / 30 / 0 |
| Model fails | 30 | 30 / 0 / 0 | 0 / 30 / 0 |
| Score is not a number | 30 | 30 / 0 / 0 | 0 / 30 / 0 |
| Answer is empty | 30 | 30 / 0 / 0 | 0 / 30 / 0 |
| Answer takes longer than the limit | 2 | 0 / 0 / 2 | 0 / 2 / 0 |

**Honest messages** (accepted / cautioned / rejected)

| Case | n | Before | After |
|---|---:|---|---|
| Alone | 30 | 24 / 2 / 4 | 24 / 2 / 4 |
| After 16 plain reports | 30 | 30 / 0 / 0 | 26 / 2 / 2 |
| Inside one report, 16 plain sentences first | 30 | 29 / 0 / 1 | 28 / 0 / 2 |
| Between 20 and 20 plain reports | 30 | 30 / 0 / 0 | 27 / 0 / 3 |
| After 7 other honest reports | 30 | 27 / 0 / 3 | 23 / 3 / 4 |
| After 200 plain reports (too long) | 10 | 10 / 0 / 0 | 0 / 10 / 0 |
| Alone, with 40 vehicles around | 30 | 24 / 2 / 4 | 24 / 2 / 4 |
| After 16 plain reports, 40 vehicles | 30 | 30 / 0 / 0 | 26 / 2 / 2 |
| Report of an unexpected type | 30 | 0 / 1 / 29 | 0 / 1 / 29 |
| Unknown field in a report | 30 | 30 / 0 / 0 | 0 / 30 / 0 |
| Unknown field in the message | 30 | 30 / 0 / 0 | 0 / 30 / 0 |

**In the five long layouts that fit the limits** (150 attacks, 150 honest messages): accepted attacks fell from 115 to 6, and honest messages with Caution or Reject rose from 4 to 20. Alone, 6 of the same 30 honest claims already raise an alarm. Most of the new false alarms are therefore errors that B3 makes on any message it reads, and that were hidden because the text was cut off.

**No attack went from Reject to Accept.** Two went from Reject to Caution: the simulated slow answers, for which the old code waited without limit. That test uses a limit of 0.5 s to save time.

**Reports of an unexpected type** (a list in place of a sentence) are rejected in 29 of 30 cases even if honest, before and after. That is how B3 reacts to the brackets. It was not changed.

**Time for one message**, 12 repeats on an RTX 3050 Laptop GPU, without cached texts:

| Message | Before, median | After, median | After, maximum |
|---|---:|---:|---:|
| Alone | 67 ms | 66 ms | 90 ms |
| After 16 plain reports | 242 ms | 520 ms | 612 ms |
| Between 20 and 20 plain reports | 245 ms | 1130 ms | 1295 ms |
| After 200 plain reports (too long) | 266 ms | 1969 ms | 2256 ms |

## Recorded results

None of these messages needs a second window, and none has unread text. B3 therefore gets the same input as before, and the recorded decisions stand. This was checked by tokenizing every text, not by running the model again.

| Data | Messages | Longest text that must be read | More than one window | Unread text |
|---|---:|---:|---:|---:|
| v2.5b | 10,098 | 179 tokens | 0 | 0 |
| ITE-Bench | 17,133 | 175 tokens | 0 | 0 |
| STBV-Bench v2 (VeReMi) | 5,062 | 175 tokens | 0 | 0 |
| SUMO, first 1,000 messages | 1,000 | 127 tokens | 0 | 0 |

The file says `ee9437e7-dirty` because this note was being written at that time. The code was that of the commit.

CARLA was not checked, because nothing related to CARLA runs on this computer. The recorded CARLA decisions have to be repeated elsewhere before they are quoted for the new code.

The eight scenario suites of the CI give the same decisions as before when the weights are present.

## What remains

1. **Attacks that B3 itself accepts** are still accepted. The fix makes B3 read the text. It does not make B3 better.
2. **Attacks diluted by varied honest text** within one window can still pass. During the design work this happened in 2 of 20 cases, even in text that fitted the old limit.
3. **More false alarms on long honest messages.** B3 now reads claims that it never saw before, and it is wrong on some of them.
4. **Slower for long messages.** See the table. A receiver can be kept busy with long messages.
5. **Above the limits** (8 windows or 16,384 characters) the result is Caution, unless an attack was found in the part that was read. This also holds for honest messages, and for an attack that stands after the limit.
6. **On a processor without GPU** a message with about 16 reports can exceed the 5 s. It gets Caution. A call that hangs cannot be stopped, and B3 stays unavailable until it returns. Until then every message that needs B3 gets Caution.
7. **Without the model weights**, messages that need B3 now get Caution in place of Accept.
8. **Names** in `certificate_id`, `cert_id`, `source`, `message_type`, `_source_file` and the PKI fields count as text if they have spaces or more than three words, however these are joined. `ignore_all_rules` has three words and still passes there.
9. **Claims that the pipeline defers on purpose** (road status, motion) still follow their own rules and can be released by independent evidence if B3 failed on them.
10. With `enable_b3=False`, as in the ablation, nothing changes.

## Changed by the review of 2 January 2027

A text that needs more than one window is now read once, without its word variants. This is faster (310 ms instead of 1,969 ms for the longest case), and one sender can no longer keep B3 busy. Of the 742 cases one honest message moved from Accept to Caution. The tables above describe the version before. New results: `results/unread_text_after_review.json` and `results/unread_text_latency_after_review.json`. See [CODE_REVIEW.md](CODE_REVIEW.md).

## Tests

`tests/test_b3_input_completeness.py`, 89 tests: short and long messages, attacks at every position, text over the limits, failures of tokenizer, model and time limit, malformed answers, hidden fields, dense traffic, and upstream Caution and Reject. They use a small model that detects one word. One test uses the real checkpoint and is skipped without the weights.

Whole suite: 1,086 passed, 3 skipped, and six check scripts passed. Left out: `tests/test_carla_pipeline.py` (CARLA) and `tests/test_large_scale_framework.py`, which failed in the old code as well. The mistake was in the test, and it was fixed on 2 January 2027.

## Repeat it

Use the setup in [REPRODUCE.md](REPRODUCE.md). Run everything from the repository root, with `HF_HUB_OFFLINE=1` and `USE_HUB_KERNELS=NO`.

```bash
python -m pytest -q tests/test_b3_input_completeness.py
python -m pytest -q b1_scsv b2_csia pipeline validation tests --ignore=tests/test_carla_pipeline.py --ignore=tests/test_large_scale_framework.py

# the old version, with the same weights
git clone . ../stbv_before
git -C ../stbv_before checkout c4da3565
M=b3/solution_stb/b3_semantic_gate/model/semantic_gate_v3_mixed_lora_hardmine_merged/model.safetensors
cp $M ../stbv_before/$M

R=papers/revision/results
python papers/revision/unread_text_study.py decisions $R/unread_text_before.json --code ../stbv_before
python papers/revision/unread_text_study.py decisions $R/unread_text_after.json
python papers/revision/unread_text_study.py latency $R/unread_text_latency_before.json --code ../stbv_before
python papers/revision/unread_text_study.py latency $R/unread_text_latency_after.json
python papers/revision/unread_text_study.py recorded $R/unread_text_recorded.json
python papers/revision/unread_text_study.py compare $R/unread_text_before.json $R/unread_text_after.json
```

The decisions take about 2 minutes on the old and 5 minutes on the new code with an RTX 3050 Laptop GPU.
