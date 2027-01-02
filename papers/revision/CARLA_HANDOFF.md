# CARLA handoff for the submission branch

## Completed on a second computer

Both recorded-traffic checks passed. [Replay report](carla_recheck/README.md) includes the full commits, device, checkpoint hash, commands, final five console lines and four raw files. Copy 7 (`df1f3820`) and copy 6 (`8940cd53`) produced identical decisions on all 4,000 windows. Each matched all eight columns of its saved hard-mined CSV. The paper's ten scenario rows and per-seed alert ranges also match. Keep those figures.

| Policy | Honest ACCEPT / CAUTION / REJECT | Attack ACCEPT / CAUTION / REJECT |
|---|---:|---:|
| Without deferral | 1,574 / 36 / 0 | 771 / 819 / 800 |
| With deferral | 394 / 1,216 / 0 | 0 / 1,590 / 800 |

The original traces used the mixed checkpoint. The hard-mined replay matches 3,355 original decisions without deferral and 4,000 with it. The 645 changes comprise 611 more honest accepts and 34 more attack accepts. Both replays used the same recordings, so count the sample once. This check covers decisions only. Receiver actions, response delay and fresh simulator runs require separate evidence.

## 1. Trace the 771 accepted attacks before changing the policy

- [ ] Use [copy 7](carla_recheck/carla_copy7.csv) as the baseline. Select rows with `ground_truth` beginning with `attack:` and `before == ACCEPT`. Expect 374 false accident reports and 397 false congestion reports. All 771 become CAUTION with deferral. Include the other 29 attacks in these two families as controls.
- [ ] Join each row to its original `seed_<seed>.json` by seed, scenario and tick. Check uniqueness and 400 rows per seed. Keep the ten honest first replay windows in the honest totals. Replay whole seeds in order with fresh pipeline state per seed and policy. Filtering before running can change the history.
- [ ] Extend the diagnostic output of [carla_rescore.py](carla_rescore.py) using the trace returned by [evaluate_window](../../deployment_eval/carla_trace.py). Capture the normalized event, both cause codes, exact B3 input, prediction, confidence, availability, B1/B2 and fusion decisions, deferral flags and reason. Separate original mixed-checkpoint traces from new hard-mined traces. Check that enabling tracing preserves every decision.
- [ ] Compare the [scenario builders](../../deployment_eval/carla_scenarios.py) with the actual rendered input. The two claims are `accident` (2) and `traffic_condition` (1). Count missing tags, conflicting codes, incomplete reads and visible claims that B3 scores benign. Compare against genuine accident notices and collect genuine congestion controls. Use scenario, attacker labels and simulator truth only for scoring.
- [ ] If rendering loses a claim, fix the adapter or renderer and add a regression test. If the claim is visible, test whether independent observations contradict it. A plausible report can describe either a real or an invented event. Avoid a rule that treats the event name alone as an attack.

## 2. Connect structured notices to receiver verification

[The orchestrator](../../pipeline/orchestrator.py) sets `denm_deferred` and clears `road_status_deferred` for structured review. [RoadsideReceiver._verify](../../pipeline/roadside_receiver.py) requires `road_status_deferred` and a standalone road status. A structured notice therefore fails that guard. Confirm with a receiver test using the actual pipeline result before implementing a fix. The replay alone cannot establish a timeout count.

- [ ] Add an explicit structured-notice verification path. Keep the existing road-status and motion checks. Bind each request to its original claim, sender, site, direction and time. Require a matching request ID and fresh independent observations. Preserve B1/B2 vetoes, unread-text safeguards and existing REJECT decisions.
- [ ] Define evidence per claim. Test accident reports against independent incident observations, congestion against sustained queue and flow measurements with signal context, closures against verified closure records, and emergency approach against independently verified vehicle identity and direction. A single stopped vehicle or a sender's own repeated report is insufficient.
- [ ] Check evidence availability first. If recordings lack the necessary observations, keep the outcome unresolved and collect synchronized observations in new runs. Never use simulator labels as receiver evidence.
- [ ] Test request creation before action, valid confirmation, contradictory evidence, missing evidence, stale or future timestamps, wrong site, wrong sender, duplicate replies, expiry and cleanup. Verify that each confirmed report is released once and that unresolved reports never trigger an action.
- [ ] Audit [unverified_denm_notice](../../bridges/message_adapter.py) and the single-message guard. Test multi-message windows, missing or inconsistent codes, extra text, malformed containers, unknown events and the emergency station-type check. Verify that falling outside the narrow deferral rule cannot silently authorize a hazardous action. Keep extra instructions visible to B3.

## 3. Measure the cost to honest traffic

- [ ] The 1,216 honest cautions include all 400 accidents, 400 emergency approaches, 400 closures and 16 normal-driving windows. Track each group separately. The 1,590 attack cautions and 800 rejections are decision counts.
- [ ] Record initial decision, request, evidence source, terminal action, timeout and elapsed time per window. Report honest releases, unresolved cases, attack forwards, duplicate actions and time to release by scenario and seed. Count a timeout separately from a rejection.
- [ ] Compare both policies and the candidate on identical inputs. Require zero attack forwards in the receiver test, no new honest rejections, no weakened vetoes and fewer unresolved honest notices. Report any failures. Freeze the candidate before testing on new scenarios and seeds. Repeated checks on these 4,000 windows are development evidence.
- [ ] Run the focused tests below, then the full suite. Recheck affected SUMO receiver and load results after any shared policy change. Measure latency separately with the actual receiver and evidence collection enabled.

```bash
python -m pytest -q tests/test_carla_pipeline.py tests/test_receiver.py tests/test_claim_check.py tests/test_motion_claim.py tests/test_b3_input_completeness.py
python -m pytest -q
```

## 4. Small paper and reproducibility fixes

- [ ] Keep the [paper](../stbv_paper_vtc2027.tex) table explicitly labelled without deferral. Explain that 771 of 2,390 attacks were accepted under that policy. With deferral, all 771 moved to CAUTION, alongside all 1,200 honest accident, emergency and closure notices. Reserve claims about forwarding for measured receiver actions.
- [ ] Label the [development table](deployment_results.tex) as mixed-checkpoint recordings in its [generator](deployment_results.py) and regenerate it. Its 737 attack accepts and 647 honest cautions belong to that checkpoint. Keep the hard-mined results separate. Verify generated counts against the source for each arm.
- [ ] In the [rewording checklist](REWORD_CHECKLIST.md), qualify the 2.2% honest alert rate with “without deferral.” Use “recorded windows” for the recheck. Keep the second computer's environment in the replay report and preserve the original experiment environment in the paper.
- [ ] Update the [submission review](SUBMISSION_REVIEW.md) and [progress log](PROGRESS_LOG.md) after each experiment with the commit, model hash, policy flags, seeds, commands, outputs and failures. Preserve the original CSVs. Use new filenames for candidate results and keep model weights out of the handoff commit.
- [ ] Before submission, verify the final PDF against the tables, check page count and references, complete the author wording and AI-use statement, and test reviewer access. Track the sealed independent test and the learned VeReMi comparison separately. The CARLA replay cannot settle either question.
