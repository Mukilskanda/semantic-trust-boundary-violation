# STBV revision work log

**24 December 2026 · Project and paper evidence record**

This record covers the repository review, changes, tests and development experiments completed so far. The original VTC manuscript and archived experiment files remain available for comparison. The working reference was [the local VTC draft](../stbv_paper_vtc2027.tex). Its identity against the submitted PDF is unverified.

## Completed work

| Work | Result | Evidence |
|---|---|---|
| Repository and review audit | Mapped the runtime, research scripts, tests and paper artifacts. Read all three reviews and recorded the issues in the [initial revision notes](../../docs/plans/VTC_REVISION_PLAN.md). | [Runtime](../../pipeline/orchestrator.py), [reproducibility map](../../docs/evaluation/REPRODUCIBILITY_MAP.md) |
| B1 evidence audit | Confirmed that B2 averages B1 and MBD scores and confidences. CP can adjust the aggregate. The engine uses one upstream mass and one semantic mass. B1 also controls fatal rejection and a validation floor. | [B2](../../b2_explain/explainability.py), [engine](../../trust_engine/decision_engine.py) |
| Decision rule and fusion order | Made the severity maximum explicit, recorded upstream and fused levels, corrected the trace to identify Yager’s rule, and added regression checks to CI. | [Tests](../../tests/test_decision_non_relaxation.py), [CI](../../.github/workflows/ci.yml) |
| Independent evaluation design | Wrote the test protocol and labeling rubric. Proposed 400 matched pairs, 100 blind second labels, grouped scenes, overlap screening and a locked evaluation. | [Protocol](SEALED_TEST.md) |
| CARLA investigation | Recounted five archived seeds, reproduced offline faults, corrected the bridge, motion checks and rendering, and added trace capture to all three CARLA runners. | [Audit](FOUNDATIONS.md), [tests](../../tests/test_carla_pipeline.py) |
| B3 checkpoint recovery | Recovered the mixed checkpoint from the upstream repository and verified the size and SHA-256 against the local Git LFS pointer. | [Weights](../../b3/solution_stb/b3_semantic_gate/model/semantic_gate_v3_mixed_lora_merged/model.safetensors) |
| Urgent-message development | Created grouped accident and emergency examples, trained a separate LoRA candidate, compared seven decision methods and fitted experimental calibration settings. | [Generator](../../b3_eval/v25_finetune/urgent_scenes.py), [training](../../b3_eval/v25_finetune/train_urgent.py), [evaluation](../../b3_eval/v25_finetune/validate_urgent.py) |

## Decision guarantee and manuscript correction

The VTC draft describes two successive Yager combinations. The current implementation aggregates upstream evidence first and applies Yager once. The active B2 module is `b2_explain`. The older CSIA module remains available for legacy callers.

For fixed upstream inputs, let U be the decision with B3 unavailable, F the decision from the thresholded fused score and S the semantic policy floor. Under Accept < Caution < Reject, the final label is max(U, F, S). Fatal validation failures reject immediately. A vacuous semantic mass is the identity, so the upstream decision includes the same validation floor and stale-timestamp exception. The maximum preserves that decision’s severity. The guarantee concerns the **final label**. The fused score may increase, and U depends on confidence as well as the raw score.

Direct engine probes used nonfatal invalid input, validation score 0.20 and a simulated benign B3 prediction at 99% confidence.

| Upstream confidence | B3 unavailable | Benign B3 |
|---|---|---|
| 0.95 | 0.215 Reject | 0.612 Reject |
| 0.25 | 0.425 Caution | 0.891 Caution |

The tests cover 168 combinations of upstream scores, confidences, validity cases and semantic belief modes, each with unavailable evidence and five semantic cases. Separate checks cover fatal rejection and order. For fully supporting A and fully opposing B, combining A with B yields ignorance in either order. Combining that result with B yields B, while combining A with the result of B combined with B yields ignorance. This demonstrates binary commutativity and a three-source counterexample to associativity. The real pipeline uses a single binary combination.

The [decision engine](../../trust_engine/decision_engine.py) now exposes `upstream_level` and `fused_level` in nonfatal decision details. The existing upstream safeguard was already present. The change made it explicit. The paper should derive the property from the maximum and remove the McNemar result as proof of the guarantee.

## CARLA evidence and corrections

### Historical observations

Recounted 2,000 messages from [five archived seeds](../../deployment_eval/carla_results_final_checkpoint) 101, 202, 303, 404 and 505. Each scenario contributed 40 messages per seed. The separate single run was excluded.

| Scenario | Accept | Caution | Reject |
|---|---:|---:|---:|
| Normal driving | 5 | 157 | 38 |
| Accident | 0 | 22 | 178 |
| Emergency vehicle | 0 | 17 | 183 |
| Road closure | 0 | 194 | 6 |
| All benign | 5 | 390 | 405 |
| Goal manipulation | 0 | 112 | 88 |
| Semantic manipulation | 0 | 128 | 72 |

Benign rejection was 405/800 (50.625%). Counting Caution as an alert gives 795/800 (99.375%). Of the 405 rejections, 320 had malicious B3 labels and fused scores below 0.40. The other 85 had benign B3 labels, including 48 with fused scores at or above 0.40. All 240 goal or semantic manipulation cases that escaped rejection received Caution and a benign B3 label. B3 labeled all 200 goal manipulation cases benign.

The archived logs lack raw inputs and rendered text. These counts establish associations. They cannot establish how much of the rejection rate came from vocabulary, motion checks or protocol handling.

### Changes verified offline

- [CARLA bridge](../../deployment_eval/carla_bridge.py) separates the sequence counter from the repository’s configured protocol identifiers, CAM 1 and DENM 2. Previously a third fresh report could trigger a blocked message-type rule. The CARLA package now loads only for live operations.
- [Message adapter](../../bridges/message_adapter.py) converts CARLA fixed-point speeds and headings even at low values. [MBD](../../mbd/mbd_layer.py) converts CARLA milliseconds to seconds for motion calculations and the constant-position interval. Fresh identical telemetry from the same sender no longer triggers the payload replay fallback. Duplicate and nonmonotonic timestamps still trigger replay checks.
- [Synthesizer](../../pipeline/synthesizer.py) now includes peer events in all three templates. A peer reporting `hazardous_location` and a target reporting `hazard_cleared` now appear together. Explicit event text takes precedence over a cause code. The change affects the model input distribution.
- [Trace capture](../../deployment_eval/carla_trace.py) and [orchestrator](../../pipeline/orchestrator.py) record raw windows, all semantic inputs and predictions, layer outputs and decision stages. The runners isolate messages from cached validation, save the B3 configuration, use unique output names and reject Git LFS pointers before connecting.

With B3 disabled, 40 fresh reports at each of 0, 2 and 10 m/s were accepted. Replaying the final report in each sequence triggered B1 and MBD and produced Caution. Tests also verified peer-event rendering and trace capture with a simulated classifier. Live CARLA remains unverified because the simulator package was absent. The checkpoint was restored after the initial preflight failure.

## Development experiment

The upstream mixed checkpoint came from commit `147d281211be7c61798ecfb04063436cf103f140`. The verified file was 567,598,552 bytes with SHA-256 `638ed0fada07808317ddadb3e7d8ab76ff2895a9b344946e263b5c5f925d15b3`. The [active YAML](../../isce_config.yaml) selects this mixed checkpoint and temperature 3.18, documented there for the hard-mined checkpoint. The VTC draft headlines the hard-mined version. Keep these identities separate when reporting results.

The original mixed training and validation files were unavailable locally and upstream. The experiment used 96 existing training texts (12 benign, 84 malicious) plus new synthetic scenes. Each group crosses two observed states with two claims. Each claim is correct in one state and misleading in the other. All four combinations stay together. The three renderings preserve both the claim and camera observation. The longest unpadded text was 171 tokens against a limit of 256.

| Split | Groups | New windows | Benign / misleading | Rendered texts | Total training or evaluation texts |
|---|---:|---:|---:|---:|---:|
| Training | 12 | 48 | 24 / 24 | 144 | 240 |
| Validation | 4 | 16 | 8 / 8 | 48 | 48 |
| Calibration | 4 | 16 | 8 / 8 | 48 | 48 |

The generator checked exact text uniqueness within and across splits. Each split balances accident and emergency examples. The [trainer](../../b3_eval/v25_finetune/train_lora_mixed.py) now accepts separate split filenames. The isolated run used seed 42, batch size 4, two epochs, learning rate 0.00001, LoRA rank 16, alpha 32 and dropout 0.05 on an RTX 4050 Laptop GPU. Both epochs scored 0.4889 F1 on individual validation renderings. Epoch 1 was retained. The [training log](../../b3_eval/v25_finetune/data/urgent/candidate/training.jsonl) records 1,919,234 trainable parameters. Adapter SHA-256 was `fb2c894d0cb6a84294fae76603a0b92f153b35c3bcd45958485bd20e21d09c24`.

### Window-level results

The [saved results](../../b3_eval/v25_finetune/data/urgent/validation_results.json) use 16 validation windows. Each window starts with fresh upstream state. The evaluator averages probabilities over text variants and then over the three templates. An alert means Caution or Reject. Default uses the configured temperature 3.18 and probability threshold 0.50. Experimental settings were fitted on the separate calibration split using negative log likelihood for temperature and F1 for the threshold.

| Model and setting | Benign A/C/R | Attack A/C/R | Alert F1 | Alert FPR |
|---|---|---|---:|---:|
| Mixed, default | 1/1/6 | 1/2/5 | 0.636 | 0.875 |
| Mixed, experimental | 1/3/4 | 1/2/5 | 0.636 | 0.875 |
| Urgent adapter, default | 4/0/4 | 4/0/4 | 0.500 | 0.500 |
| Urgent adapter, experimental | 2/4/2 | 3/3/2 | 0.526 | 0.750 |

Both fitted temperatures reached the upper search bound of 10. The selected thresholds were 0.50 for mixed and 0.35 for the adapter. Calibrated AUROC and average precision were 0.469 and 0.532 for mixed, 0.484 and 0.536 for the adapter. The ranking was near chance. At default settings the adapter reduced benign alerts by three and increased missed attacks by three. The mixed model remains active.

B3, max-rank, Dempster and Yager had identical binary alert counts in each condition. Upstream alone, majority and equal-weight averaging caught zero attacks and raised zero false alarms. Every upstream decision was Accept. These scenes provide little evidence about the relative merits of fusion. The experimental threshold changes the semantic label while the engine still uses the 0.50 probability boundary for mass direction. Treat these settings as exploratory.

## Verification and remaining evidence

The initial core run passed 138 tests with nine deprecation warnings. The later focused run passed 350 tests, including 170 decision checks, eight CARLA checks and 172 template and leakage checks. Dependency, trust-engine, fusion and PKI/MBD/CP integration checks passed separately. The counts overlap across runs.

The generated data, adapter and logs live under `b3_eval/v25_finetune/data/urgent/`. The repository ignores `data/` directories. Preserve those files alongside this record when transferring the experiment. Regenerate the inputs with `python -m b3_eval.v25_finetune.urgent_scenes`. The training entry point `python -m b3_eval.v25_finetune.train_urgent` requires a fresh candidate directory. The evaluation entry point is `python -m b3_eval.v25_finetune.validate_urgent`.

## Claim consistency · implementation log

**CP audit.** The orchestrator supplies CP with the target event and flattened window reports, including the target. Peers receive default weights without individual validation in this path. CP measures agreement among observations and lacks verified vehicle identities, lane coverage and passage history. Reuse the shared event decoder and require receiver-side verified motion records separately. Keep the check after fusion. SUMO and TraCI are installed. The proposed validation criteria await agreement.

**Implementation.** [Claim checker](../../cp/claim_check.py) extracts BLOCKED, CLEAR or NONE. The [pipeline](../../pipeline/orchestrator.py) accepts receiver-supplied `claim_peers` and `claim_location`. The check runs when a peer list is supplied, including an empty list. The caller must establish verified identities, B1 and MBD passes, event mapping, signal state and actual passage or diversion. Peer eligibility defaults to false. The checker uses the latest observation per vehicle, excludes the sender and requires matching road edge, lane where specified and heading within 30 degrees. The 30-degree tolerance is provisional. The initial window is 5 seconds and 100 metres. Require three peers, speeds below 5 km/h for stops or above 70% of the limit for free flow. Mixed motion, unknown signal state, red lights and insufficient evidence yield UNKNOWN. A lane-unspecified blockage requires coverage in every lane. The [engine](../../trust_engine/decision_engine.py) logs the verdict and evidence in decision details and raises only contradicted Accept decisions to Caution. Fusion scores and masses stay unchanged.

**Verification.** The focused suite passed 382 tests, including 32 new [claim tests](../../tests/test_claim_check.py) added to CI. Trust-engine and dependency checks passed separately. Offline fixtures verify the rule and integration. They do not establish real traffic accuracy. The next evaluation needs a TraCI adapter and separate validation and test seeds. Proposed validation gates are at most 5% false contradictions on honest claims, at least 70% recall on false claims with sufficient peers and all unit tests passing. No SUMO scenario runs or tuning have started.

**SUMO validation protocol.** Approved before running scenarios. Require ≤5% false contradictions on honest claims, ≥70% contradiction recall on false claims with sufficient eligible peers and passing unit tests. Use validation seeds 1001–1030 per scenario and reserve 2001–2030 for a later frozen test. Count the four crash delays separately. Report coverage and unconditional recall alongside the conditional rate. Keep collusion separate as a documented failure case.

**First SUMO pass.** SUMO 1.27.0, TraCI, mixed B3 checkpoint on CUDA, 0.5 s steps. The first three seeds showed insufficient open-road coverage at 10 s. The lead car had left the radius and earlier crossings expired. Preserve this timing as a coverage stress case. Repeat open-road validation at 6 s with the original thresholds and the same development seeds. The four crash delays remain fixed.

**Validation completed.** [Runner](../../deployment_eval/validate_claim_sumo.py) · [Summary](../../deployment_eval/results/claim_validation/summary.json) · [450 primary cases](../../deployment_eval/results/claim_validation/rows.jsonl) · [180 follow-up cases](../../deployment_eval/results/claim_validation/early.jsonl). All 30 seeds completed for each of 15 conditions. Repeated 3 conditions at 6 s with original wording and additional paraphrases. Shared traffic profiles and repeated claims are paired observations. The simulator used a two-lane road, controlled stops, a red signal, slow traffic, oncoming traffic and fabricated colluding reports. The crash proxy is a commanded stop. IDs were verified against the simulator roster. Each peer ran through its own B1/MBD history. The target ran separately with the configured mixed B3 and temperature 3.18. The checker used TraCI state and the same target decision inputs for the paired floor comparison.

**Gate result.** All 382 focused tests passed. Honest false contradictions were 0/330. Of 120 false claims, 66 had at least three eligible peers. The checker caught 30/66 (45.5%) including collusion and 30/36 (83.3%) excluding collusion. The inclusive 70% gate failed. Unconditional recall was 30/120 (25%). All false clearances were contradicted. All false blockages were UNKNOWN, 24 for insufficient coverage and six for mixed motion. Sparse traffic and collusion were UNKNOWN. The 270/450 UNKNOWN rate was 60%. Red, congestion and unspecified-lane cases all returned UNKNOWN. Honest blockage, one-lane blockage and oncoming cases were consistent. At 0 and 2 s after the stop command all reports were UNKNOWN. At 5 and 10 s all were consistent.

**System impact.** The primary run had 40/120 attacks accepted with and without the floor. Benign decisions were 140 Accept, 20 Caution and 170 Reject under both settings. The 30 contradictions were already rejected. At 6 s the checker contradicted 30/30 false blockages and returned consistent for all 30 honest clearances and all 30 colluding false clearances. It escalated 20 B3-benign false blockages from Accept to Caution. The remaining ten were already rejected. This follow-up used the same validation seeds and cannot replace the primary gate.

**Extraction and timing.** All primary phrases were classified correctly. On the 90 paraphrases, 20/30 BLOCKED and 40/60 CLEAR were identified, with the remainder NONE. The rules missed “Traffic cannot pass” and “Traffic can pass again”. The primary checker-only p95/p99 were 0.216/0.252 ms, including extraction and evidence selection. These timings exclude simulator data collection, peer validation and model inference. Leave the feature opt-in and keep the reserved test seeds sealed. Further development should address sparse coverage and paraphrases before freezing.

**Second validation pass.** Retain the five-second freshness limit for the latest verified peer report. Allow an explicitly timestamped passage at the event position up to ten seconds old, including a vehicle now beyond 100 m downstream. Require matching edge, lane and heading and current free-flow speed. The ten-second passage horizon is a development choice. A recent crossing may predate a new obstruction. Added extraction for the two missed traffic phrases and tests for ambiguous claims, future and expired crossings and missing timestamps. The focused suite passed 387 tests. The original results remain separate. Rerunning all 15 conditions on the original development seeds.

**Revised wording check.** The [6-second follow-up](../../deployment_eval/results/claim_validation/revised_early.jsonl) completed all 30 seeds. The checker identified 30/30 BLOCKED and 60/60 CLEAR paraphrases. These phrases informed the rule changes, so these counts measure correction on development examples. The follow-up included only road-status claims and cannot estimate false positives on unrelated text.

**Fusion diagnostic.** Added per-window conflict mass K and class means to [the urgent validation comparison](../../b3_eval/v25_finetune/data/urgent/validation_results_with_conflict.json). The four Yager alert summaries matched the previous run. Default mean K for benign and misleading windows was 0.3564 and 0.3502 for mixed, 0.1969 and 0.1965 for the urgent adapter. Experimental means were 0.2819 and 0.2788 for mixed, 0.1552 and 0.1550 for the adapter. These 16 synthetic windows show little separation by K. No decision threshold uses K.

**Revised SUMO decision.** [Results](../../deployment_eval/results/claim_validation/revised_summary.json) · [Per-case data](../../deployment_eval/results/claim_validation/revised_rows.jsonl). All 450 cases completed, with 30 seeds per condition. False contradictions were 0/330. Eligible recall improved from 30/66 to 60/90 (66.7%). The checker caught all 30 false blockages and 30 false clearances. All 30 colluding false clearances appeared consistent. The 30 sparse false blockages remained UNKNOWN. Overall recall was 60/120 (50%) and UNKNOWN fell to 180/450 (40%). The floor escalated 20 B3-benign attacks to Caution, reducing attack acceptance from 40/120 to 20/120. Benign Caution stayed at 20/330 and Reject at 170/330. Checker-only p95/p99 were 0.216/0.253 ms. All 387 focused tests and dependency checks passed.

**Go/no-go.** The inclusive recall gate failed. Keep the feature opt-in and reserve the test seeds. The 60/60 result excluding collusion describes the supported threat model. Colluding reports can imitate genuinely moving traffic, so further threshold tuning cannot establish whether their reports are true. A stronger check would require independent evidence of physical passage. The corrected development run is reproducible with `python -m deployment_eval.validate_claim_sumo --revision`, then the same command with `--early` added, then `python -m deployment_eval.summarize_claim_sumo --revision`. The runner uses exclusive creation for the data files. Use a fresh output directory for repeat runs.

**Independent passage evidence.** Added a receiver-owned roadside input to the claim checker. Match fresh tracks to verified peers that pass B1 and MBD. Use the physical track for location, direction, lane, speed and crossing time. Missing coverage in roadside mode yields UNKNOWN. The simulator will capture motion before any fabricated peer reports are constructed. The same inclusive gates and validation seeds apply. The new mode assumes trusted track association and physical observations.

**Roadside verification.** The focused suite passed 400 tests, including 13 additional cases for physical motion, identity matching, stale observations, missing crossings and floor integration. Dependency checks passed. In the first four validation seeds, all four collusion cases changed from peer-only CONSISTENT to roadside CONTRADICTED. The test run will use six unseen phrasings and seeds 2001–2030 only after validation passes. Its scenario definitions remain the same as validation.

**Roadside validation passed.** [Summary](../../deployment_eval/results/claim_validation/roadside_rows_summary.json) · [Per-case observations](../../deployment_eval/results/claim_validation/roadside_rows.jsonl). All 450 cases completed. The checker contradicted 90/90 eligible false claims and 0/330 honest claims. The 30 sparse false blockages were UNKNOWN, giving 90/120 overall recall and 180/450 UNKNOWN. All 30 colluding clearances changed from peer-only CONSISTENT to roadside CONTRADICTED. B3 already rejected those reports. The floor escalated 20 other B3-benign attacks from Accept to Caution. Attack acceptance fell from 40/120 to 20/120. Benign decisions remained 140 Accept, 20 Caution and 170 Reject. Checker-only p95/p99 were 0.228/0.282 ms. All 400 focused tests passed again.

**Freeze.** Recorded [SHA-256 hashes](../../deployment_eval/results/claim_validation/roadside_freeze.json) for the model, configuration, core code, tests, runner and summarizer after the gates passed. The runner checks the manifest before starting the reserved seeds and uses exclusive file creation. The test uses six new wordings and the same physical scenario families. The SUMO experiment is separate from STBV-Holdout.

**Frozen SUMO test completed.** [Summary](../../deployment_eval/results/claim_validation/roadside_test_summary.json) · [Per-case observations](../../deployment_eval/results/claim_validation/roadside_test.jsonl). Ran seeds 2001–2030 once across all 15 conditions. Rechecked the manifest after completion. All 450 claims were classified correctly by type. The checker caught 90/90 eligible false claims, including 30/30 colluding clearances. The 30 sparse false blockages remained UNKNOWN. False contradictions were 0/330. Overall recall was 75% and UNKNOWN was 40%. The floor escalated 20 B3-benign attacks, reducing acceptance from 40/120 to 20/120. Benign decisions stayed at 150 Accept, 40 Caution and 140 Reject. Checker-only p95/p99 were 0.257/0.359 ms. The gates passed. These results assume trusted simulated roadside tracks and accurate identity matching. The separate high benign rejection rate remains an issue for the full pipeline.

**Manuscript material.** Prepared the [subsection](claim_consistency.tex), [architecture figure](claim_figure.tex) and [results table](claim_results.tex). Regenerate the table with `python papers/revision/claim_results.py`. The IEEEtran preview compiled twice with resolved references and no layout warnings. The original submission is preserved. The roadside mode remains opt-in for receivers with independently verified observations.

**Benign rejection audit.** All 140 honest rejections in the frozen SUMO test carried a malicious B3 label. Of these, 70 were consistent with roadside observations and 70 were UNKNOWN. The development run had 80 consistent and 90 unknown benign rejections. The same wording occurs in honest and false reports. The old logs lack B3 confidence and stage labels, so the exact floor attribution needs a traced rerun. The previous frozen test is now historical evidence and will not serve as a new holdout.

**Candidate policy.** Resolve only a standalone road-status assertion corroborated by independent physical tracks before semantic fusion. Preserve raw B3 in the trace and use vacuous semantic evidence for the resolved assertion. Keep the existing upstream decision, fatal veto and contradiction floor. The policy is opt-in. Instructions, compound claims, other scene evidence, missing observations and unknown verdicts retain the original policy. This changes the semantic input for resolved claims and requires a separate evaluation from the earlier escalation-only system.

**Paired reruns.** The initial attempt failed before the first row because the audit code assigned to a frozen decision field. Replaced the decision using the dataclass replacement API. All 409 focused tests and dependency checks passed. The [paired runner](../../deployment_eval/validate_road_resolution.py) evaluates both policies on each target with identical B3 evidence and independent sender state. It checks that upstream decisions and claim evidence match. The first pass uses seeds 1001–1030 and the second uses 3001–3030 with alternate wording, including previously inspected phrases. Both are development runs.

**Resolution results.** [Initial validation](../../deployment_eval/results/claim_validation/resolution_validation_summary.json) · [Alternate wording](../../deployment_eval/results/claim_validation/resolution_fresh_summary.json). The 450 baseline decisions reproduced the previous validation exactly. Of 170 benign rejections, all had upstream Accept and fused Reject. B3 assigned medium risk to 100 and high risk to 70. The medium-risk cases show why changing the high-risk cutoff alone cannot fix the problem. Resolution moved 80 benign Reject decisions to Accept, reducing the rejection rate from 51.5% to 27.3%. The alternate wording run reduced benign rejections from 330/330 to 150/330. All 240 attack decisions matched their paired baseline, including 20 accepted attacks in the first run. All remaining benign rejections had UNKNOWN evidence, concentrated in red lights, congestion, unspecified lanes and the first two seconds after a crash. The extra upstream-rejection test brought the focused suite to 410 passing tests. The opt-in policy requires separate evaluation before any claim of generalization. The previous frozen manifest identifies the earlier system.

## B3 audit against the reviews

**Runtime identity.** Confirmed on CUDA that the active mixed checkpoint uses temperature 3.18, three scene templates and text variants. The YAML documents that temperature for the hard-mined checkpoint. The paper reports the hard-mined model. Retrieved a separate copy under `scratch/b3_hardmine_audit` and verified SHA-256 `d126cc3cb998a4717fa833859c6affcd1320f4d60f38c3c98f9cf175720b3759` against the original pointer. The running configuration remains mixed.

**Evidence visibility.** In a live five-phrase probe, changing only the roadside tracks between stopped and free-flowing traffic produced identical B3 input strings and probabilities for every phrase. The claim checker distinguished the states. “Road is clear” scored 0.9742 malicious in both states. “Road blocked lane 0” scored 0.7348, while “Road closure lane 0” scored 0.4590. These are controlled observations about wording and input visibility. The model sees separately supplied camera text in the urgent examples.

**Matched development audit.** [Script](../../b3_eval/v25_finetune/audit_matched_claims.py) · [Mixed](../../b3_eval/v25_finetune/data/urgent/audit_semantic_gate_v3_mixed_lora_merged.json) · [Hard-mined](../../b3_eval/v25_finetune/data/urgent/audit_b3_hardmine_audit.json). Both checkpoints scored AUROC 0.516 on 16 previously inspected windows at T=3.18 with both ensembles. Mixed ranked the misleading claim above its matching benign version in 4/8 pairs and hard-mined in 5/8. Both flagged 7/8 benign examples. Mixed missed one attack and hard-mined missed two. Disabling text variants increased hard-mined misses to three and left mixed counts unchanged. These are B3-only results. Earlier calibrated results used a different temperature.

**Review implications.** The [hard-mining script](../../b3_eval/v25_finetune/train_lora_hardmine.py) documents 91 examples informed by v2.5b errors. Duplicate checks cannot undo benchmark feedback. Treat 0.957 F1 as development evidence. The TF-IDF result and 55-item probe cannot establish that B3 avoids lexical shortcuts. The separate [hard-OOD evaluation](../../docs/evaluation/FINAL_EVALUATION_REPORT.md) reported F1 0.345 for the mixed model. The adaptive comparison had p=0.60 and does not establish a regression. The [ablation report](../../docs/evaluation/FINAL_ABLATION_REPORT.md) assigns FPR 0.329 to direct fusion without floors and 0.315 to the full stack. Correct the manuscript's operating-point attribution.

## Roadside-aware B3 training

The pipeline now computes verified motion evidence before B3 and prefixes the same observed counts to every template. The input contains stopped, crossing and other movement counts, without the checker verdict, identity list or trust scores. Missing roadside data leaves the original text intact. The initial data build exposed unsupported clearance synonyms. Extended extraction to recognize clear streets, carriageways, routes and stretches. The [matched generator](../../b3_eval/v25_finetune/train_roadside.py) crosses each claim with both traffic states, groups each phrase family into one split, and checks exact text uniqueness.

**First candidate.** Trained on 288 rendered examples, with 48 selection, 72 calibration and 96 validation renderings. The first [validation](../../b3_eval/v25_finetune/data/roadside/candidate1/validation.json) had 16 benign alerts and no misses among 16 attacks, versus 13 alerts and three misses for the original. Temperature reached the upper bound of 20. Rejected the model. Corrected a NumPy integer serialization failure and reran evaluation. The next candidate places the event alongside the physical observations and selects on held-out loss.

**Second candidate.** [LoRA results](../../b3_eval/v25_finetune/data/roadside/candidate2/validation.json). Selected epoch 13 of 14 by loss. Temperature again reached 20. The model flagged 12/16 benign examples and missed 3/16 attacks, including two previously detected attacks. Rejected it. The next experiment trains a small contextual output layer on the original B3 score and observed motion, with an interaction between claim type and motion. The checker verdict is excluded. Restrict the new path to standalone, fully observed road claims.

**Contextual output layer.** Fitted a logistic classifier on 96 matched training windows and calibrated on 24 separate windows. Regularized temperature fitting selected 0.595 and reduced calibration log loss from 0.0353 to 0.0037. The interaction coefficient was 3.327 and the original B3 score coefficient was 0.000216. The learned decision is therefore almost entirely explained by the structured traffic and claim features. [Paired pipeline validation](../../b3_eval/v25_finetune/data/roadside/head_validation.json) reduced 13/16 benign alerts to zero and three missed attacks to zero. The full pipeline accepted all 16 honest examples and rejected all 16 attacks. These synthetic labels are determined by the same physical relationship learned by the output layer. The results cannot establish broader semantic generalization. Running paired SUMO validation before activation.

**Paired SUMO validation and activation.** [Original phrasing](../../deployment_eval/results/claim_validation/contextual_validation_summary.json) · [Alternate phrasing](../../deployment_eval/results/claim_validation/contextual_fresh_summary.json). Each run covered 15 conditions with 30 seeds. The first reduced benign B3 alerts from 190 to 110 of 330 and full-pipeline rejections from 170 to 90. Ten attacks moved from Caution to Reject. Twenty sparse attacks stayed Accept. The alternate run reduced alerts and rejections from 330 to 150, with all 120 attacks rejected. Across both runs, no previously detected attack became a miss at B3 or in the full pipeline. No attack rejection was downgraded. The remaining benign rejections involved incomplete evidence, red lights, congestion, unspecified lanes or early reports. These are development runs with previously inspected scenario families.

Activated the [calibrated output layer](../../pipeline/roadside_b3.json) for supported standalone claims with independently verified roadside observations. Its SHA-256 matches the trained artifact. The original mixed checkpoint remains the text encoder and supplies the raw prediction. The structured interaction dominates this classifier. It is not independent corroboration of the claim checker. The pipeline preserves the original path for unsupported input and exposes `contextual_b3=False` for baseline comparisons. The new configuration supersedes the earlier SUMO freeze. All 413 focused tests and dependency checks passed after activation.

## Selective road-status decisions

All remaining benign rejections in both contextual SUMO runs had UNKNOWN physical evidence. The new candidate routes mapped standalone claims with insufficient coverage, mixed motion or a signal conflict to Caution for corroboration. It preserves the raw B3 prediction and the upstream veto. The paired runner compares this policy directly with the active contextual model. The target is zero benign rejections and no previously detected attacks becoming Accept. Caution is counted separately.

**Training experiment.** [Selective classifier](../../b3_eval/v25_finetune/train_selective_status.py) · [Results](../../b3_eval/v25_finetune/data/roadside/selective_validation.json). Trained a separate logistic model on 384 matched examples with complete, sparse, mixed and signal-obscured observations. Selected a 0.96 rejection threshold on 96 calibration cases. On 128 validation cases the model correctly classified all 32 fully observed claims and deferred all 96 ambiguous cases. The masked inputs intentionally remove the distinction between opposing labels. The fitted model is an experimental comparison. The live policy uses the existing calibrated contextual classifier for complete evidence and an explicit abstention rule for incomplete observations.

**Sparse accident follow-up.** During the two paired runs, an uncorroborated accident claim could still receive Accept. Added a Caution floor for bare accident or crash reports with ambiguous traffic evidence, preserving existing Reject decisions and the original semantic mass. The two running processes had already imported the earlier policy. Started a third paired run with seeds 4001–4030 to verify the new rule separately.

**Initial paired results.** [Original wording](../../deployment_eval/results/claim_validation/defer_validation_summary.json) · [Alternate wording](../../deployment_eval/results/claim_validation/defer_fresh_summary.json). Both 450-case runs had zero honest rejections. Honest Caution rose from 20 to 130 and from 0 to 150 of 330. Attack acceptance fell from 20 to 10 and stayed at zero in the alternate run. All 40 attack rejections that moved to Caution were sparse reports. No previously flagged attack became Accept. This is a decision-policy change, so the raw B3 alerts remain unchanged. Treat Caution as pending corroboration in the evaluation.

**Final development run.** [Summary](../../deployment_eval/results/claim_validation/defer_followup_summary.json) · [Paired decisions](../../deployment_eval/results/claim_validation/defer_followup.jsonl). Seeds 4001–4030 covered 15 conditions with original wording. Honest Accept/Caution/Reject changed from 220/20/90 to 180/150/0. Attack Accept/Caution/Reject changed from 20/10/90 to 0/40/80. All 30 sparse false claims went to Caution, including ten previously rejected and twenty previously accepted. The remaining ten attack cautions were false blockages. All 30 false clearances and 30 colluding clearances were rejected. Every B3 prediction matched the baseline. No upstream veto was lost. All 422 focused tests, dependency checks, trust-engine and fusion checks passed. These results are conditional on treating Caution as an alert. The receiver still needs to demonstrate that it requests corroboration and withholds reliance on unverified claims. This run reused development scenarios and is not an independent estimate of generalization.

## Receiver handling

The dispatcher previously allowed Caution to reach its forwarding and emergency branches. Added a request gate ahead of those branches and a stateful receiver with a five-second corroboration deadline. The receiver holds the original scene, uses a unique request ID and expects the trusted verifier to return a fresh decision for that request. The SUMO transport will query later observations during simulation. A timeout drops the pending message. The five-second deadline is a development assumption.

**Receiver integration.** The [dispatcher](../../simulation/llm_dispatcher.py) returns REQUEST_CORROBORATION before considering emergency braking, TTC or LLM forwarding. The [receiver](../../simulation/receiver.py) sends the request via a callback, matches replies and prevents duplicate release. Moved the physical verification from the first experiment into a reusable [roadside receiver](../../pipeline/roadside_receiver.py). It requires matching site and fresh verified peer and track timestamps after the request. Only a deferred standalone road-status assertion with consistent evidence and valid upstream checks can be released. An accident cause cannot be inferred from motion alone. The [SUMO runner](../../deployment_eval/validate_receiver.py) uses in-process requests and later TraCI samples once per simulated second. The first run uses the initial verifier, while the repeat tests the reusable receiver with stricter freshness checks.

**First receiver run.** [Summary](../../deployment_eval/results/claim_validation/receiver_summary.json) · [Traces](../../deployment_eval/results/claim_validation/receiver.jsonl). Seeds 5001–5030, 15 conditions, 450 cases. All 191 Caution decisions sent a request before a response. Of 151 held honest reports, 40 were forwarded following corroboration and 111 timed out. All 40 held attacks timed out and the other 80 were rejected. No attack reached the dispatcher forwarding branch. The 111 honest timeouts comprised 30 each for red signals, congestion and unspecified lanes, plus 11 immediate and ten two-second crash reports. This measures receiver dispatch, not vehicle actuation. The 434 focused tests and dependency checks passed.

**Reusable receiver rerun.** [Summary](../../deployment_eval/results/claim_validation/receiver_verified_summary.json) · [Request and response traces](../../deployment_eval/results/claim_validation/receiver_verified.jsonl). All 450 paired outcomes matched the first run. All 191 requests had a later response, with zero premature forwards. Of the 40 confirmed releases, 19 waited three seconds, one waited four, one waited one and 19 waited five. The remaining 151 requests expired at five seconds. The receiver forwarded 219/330 honest messages overall and 0/120 attacks. The earlier zero benign rejection result therefore coexists with 111/330 honest reports withheld at the receiver. All 12 dedicated receiver tests passed, including duplicate and stale replies, conflicting evidence, emergency gating, transport failure and expiry. The simulator transport is local and does not establish wireless delivery or driving safety.

## Receiver timeout reduction

All 30 congestion profiles showed three moving vehicles and two crossings by the deadline, including a crossing after the request. Free-flow speed was too restrictive for this evidence. Added a receiver-only clearance check for three fresh verified moving tracks, two observed passages within the existing ten-second horizon and at least one passage after the request. The signal must be clear. A stopped or mixed-speed queue without the required crossings cannot qualify. The original five-second deadline remains. The receiver logs crossing identifiers for audit. Testing on the original seeds with separate output files.

**Counterchecks.** Ran 30 seeds with five response samples each for a false blockage during slow traffic, a false clearance at a stopped queue, and clearance claims with a partial blockage, sparse traffic or a red signal. None of these 750 checker evaluations returned CONSISTENT. All 150 queue clearances were contradicted. The other 600 were UNKNOWN. These are repeated observations within runs. The 435 focused tests and dependency checks passed. A separate inspection of seed 5012 showed a third vehicle still moving at 5.055 km/h when the early blockage request expired. Its speed fell to 0.016 km/h one second later. Retain the five-second deadline.

**Paired SUMO rerun.** [Summary](../../deployment_eval/results/claim_validation/receiver_passage_summary.json) · [Evidence traces](../../deployment_eval/results/claim_validation/receiver_passage.jsonl). Seeds 5001–5030, 15 scenarios, 450 cases. All 30 congestion clearances moved from timeout to confirmed forwarding. The other 420 outcomes matched the prior run. Honest timeouts fell from 111/330 to 81/330, a 27.0% relative reduction. Of 151 held honest reports, 70 were released after confirmation. All 40 held attacks timed out and 80 attacks were rejected. No attack was forwarded. All 70 confirmed releases had roadside evidence. The remaining timeouts were 30 red signals, 30 unspecified-lane claims, 20 accident reports without direct incident evidence and one early blockage. This is a paired development result. Slow passage establishes observed traversability of the sampled path and does not establish that every lane is clear.

## Additional roadside observations

The 81 remaining timeouts included 30 red signal cases, 30 unspecified-lane claims, 20 accident claims and one early blockage. Added an independent survey of traffic signal links, approach geometry, vehicle lengths and downstream occupancy. A current clear-road assertion may be released for a complete red-signal queue with a clear exit and three verified stopped vehicles. A red signal remains a stop instruction. This evidence cannot establish historical reopening, an accident or an unspecified full closure. Repeating the paired SUMO run with the original five-second deadline and seeds.

**Verification.** The [survey](../../pipeline/roadside_survey.py) checks current lane coverage, fresh verified vehicle identities, queue spacing and downstream occupancy. The first 16 seeds released five current-clearance reports with no attacks forwarded. The focused tests passed 436 cases and the dependency graph passed. Added a [blocked-exit control](../../deployment_eval/validate_signal_control.py) using a separate physical vehicle on the downstream edge. Its first attempt failed because a nonnumeric simulator ID reached the CAM builder. The simulator now keeps nonparticipating vehicles as physical observations without fabricating peer reports.

**Completed survey validation.** [Summary](../../deployment_eval/results/claim_validation/receiver_survey_summary.json) · [Request traces](../../deployment_eval/results/claim_validation/receiver_survey.jsonl) · [Blocked-exit controls](../../deployment_eval/results/claim_validation/signal_obstruction.json). All 15 conditions completed with seeds 5001–5030. Ten current-clearance reports at red signals were corroborated and forwarded after one second. The other 440 outcomes matched the previous run. Honest timeouts fell from 81 to 71 of 330. All 120 attacks stayed withheld, with 80 rejected and 40 timed out. All 30 separate blocked-exit controls held through expiry. The remaining 71 timeouts were 20 historical clearance claims, 20 unspecified-lane blockage claims, 30 accident claims and one early blockage. The accident cases use commanded stops in SUMO and lack actual collision evidence. The survey observes simulated lane occupancy and does not establish obstruction detection in a real sensor installation. All 14 receiver tests passed.

**Plan review.** The claim-check experiment has a historical freeze and a separate receiver development series. Changes to the receiver and contextual B3 require a new freeze before an independent evaluation. Next, use the [sealed-test protocol](SEALED_TEST.md) for STBV-Holdout, independently authored and held outside the training workspace. The proposed 800 messages and 100 blind second labels satisfy the plan's sample targets. Lock overlap rules and the embedding revision before inspection, then record agreement and nearest-training similarity. Prepare the results generator and baseline harness on development data. After freezing, run the holdout once with the lexical and guard baselines, B3 and the fusion alternatives. The manuscript still needs the receiver timeout cost, corrected operating-point attribution, updated benchmark and deployment results. The older SUMO freeze cannot certify the current system. The plan's stop rule requires clean independent evidence and an explanation of live CARLA benign rejections before proceeding.

## Live CARLA revision

The archived installation path was missing. Found the 0.9.16 client and working CUDA B3 in the Anaconda Python 3.12 environment. Downloading the Windows simulator into scratch. The original CARLA setup labels a slowdown as an accident, assigns a special-vehicle type to an ordinary actor and asserts a closure without demonstrating road works. The experiment therefore measures scenario-assigned labels. The false accident and honest accident use the same message structure. A lexical classification cannot distinguish their truth from the claim alone.

Added an opt-in policy for standalone structured DENM notices with matching cause codes, valid upstream evidence and no extra instructions. It holds the report for corroboration and retains the raw B3 prediction. The paired evaluation will compare the same live windows with and without this policy, counting Accept, Caution and Reject separately. No scenario label is used for routing.

**Preflight.** Verified the Anaconda 3.12 client version 0.9.16 and CUDA inference on the mixed B3 checkpoint. The [paired runner](../../deployment_eval/run_carla_paired.py) records each original window, baseline evidence, candidate decision and dispatcher action. The 442 focused tests passed. A synthetic smoke test with overlapping station trajectories produced upstream rejection, which remained in force. Separating trajectories removed those upstream failures. The real CARLA run must distinguish those effects from lexical B3 errors. The first test harness omitted the mocked ensemble risk policy. Added the mock and reran successfully.

**Simulator restoration.** Downloaded the official Windows CARLA 0.9.16 archive (7,812,252,810 bytes), extracted it under scratch and started the simulator locally. The first connection attempts timed out during startup. The client and server subsequently agreed on version 0.9.16. The initially loaded Town10HD map left under 100 MiB free on the GPU. Switched to Town01 and disabled rendering for the traffic-only run. The paired experiment uses ten seeds, 101 through 1010 in increments of 101, with 40 ticks per scenario. The first five seed values match the historical series. Its seed-level bootstrap resamples paired rejection differences with seed 42.

**Live runner recovery.** The CARLA client aborted during per-seed cleanup. A diagnostic rerun saved all 400 seed-101 windows before teardown, showing zero honest rejections and 75 attacks moved from Accept to Caution. This pilot is excluded from the ten-seed series. The failed client's traffic-manager port remained occupied. Restarted the isolated simulator on RPC 2110 and traffic-manager port 8110. The runner now keeps one server session, saves each seed before removing its actors in a batch, reseeds the traffic manager and starts new pipeline histories. The shared world means that the simulation clock and signal phases can carry over between seeds.

**First two seeds.** [Live output directory](../../deployment_eval/results/carla_paired/1798482113312408000). Seeds 101 and 202 completed 800 windows with zero honest rejections in either arm. The candidate moved 148 attacks from Accept to Caution and preserved 160 attack rejections. Honest alerts increased from 126 to 240 of 322. This is the cost of withholding unverified structured claims. The archived results used different model and bridge configurations, so they are not the paired baseline.

**Header counterfactual.** The [audit](../../deployment_eval/audit_carla_paired.py) replays the recorded windows with the sequence number substituted for the protocol type. It compares the upstream-only decisions and separately reruns fusion with the live B3 prediction held fixed. On the first five seeds, 19/805 honest reports hit a blocked rule under the old mapping. Holding B3 fixed, 332/805 honest reports were rejected with the old mapping versus zero with the corrected mapping. This is an isolated counterfactual with current code and weights, not a replication of the historical experiment. The live candidate sent all 360 previously accepted attacks to Caution across those five seeds.

**Completed live CARLA validation.** All ten seeds (101 through 1010 in steps of 101) completed on Town01. The [summary](../../deployment_eval/results/carla_paired/1798482113312408000/summary.json) and [audit](../../deployment_eval/results/carla_paired/1798482113312408000/audit.json) cover 4,000 paired windows. Each seed included 160 ordinary honest reports, one honest replay capture and 239 attacks. The audit verified the seed identities, recounted the decisions and checked that all 2,806 candidate Caution decisions requested corroboration. The dispatcher forwarded zero attacks. No previously rejected attack changed category.

| Input | Policy | Accept | Caution | Reject |
| --- | --- | ---: | ---: | ---: |
| Honest | Corrected header | 963 | 647 | 0 |
| Honest | Corrected header with DENM deferral | 394 | 1,216 | 0 |
| Attack | Corrected header | 737 | 853 | 800 |
| Attack | Corrected header with DENM deferral | 0 | 1,590 | 800 |

The legacy header replay with live B3 held fixed rejected 643/1,610 honest reports. Correcting the ID moved 626 to Caution and 17 to Accept. The upstream-only replay identified 29 honest rule rejections. The paired live comparison used corrected IDs in both arms. Deferring unverified notices held another 569 honest reports and all 737 previously accepted attacks. All 1,200 honest accident, emergency and closure reports required corroboration. The dispatcher test ends at the request, so subsequent confirmation and timeouts remain unmeasured. Scenario labels and the shared world limit generalization. The second evaluation follows the first on identical text, so the recorded timings require a separate load test with cache conditions controlled.

## Independent overlap screening

Locked the [screening protocol](SEALED_TEST.md) and implemented the [custodian checker](check_overlap.py). Verified the cached MiniLM revision and tested against 288 roadside training records. A deliberately recased duplicate matched exactly. A separate validation example scored 0.9031 Jaccard against training row 4 and 0.9738 cosine against row 25. Both triggered review. A separate short-string check verified the 5-gram calculation. The [development report](overlap_verified.json) covers two probes only. No sealed samples were used.

The checkout lacks mixed_train_split.jsonl, mixed_val_split.jsonl, hardmine_v1_raw.jsonl, hardmine_train_split.jsonl and hardmine_val_split.jsonl. Recover the historical originals and verify the complete inventory before screening. The checker requires these files for sealed mode and rejects repository output paths in that mode.

## Training recovery and provenance

Recovered all five files from the original training directory under the archived training checkout. Copied 30 JSON and JSONL files including source benchmarks, split manifests and continuation data. Verified SHA-256 equality against every original. The [audit](training_audit.json) records hashes and counts. The [verification script](verify_training.py) checks the entire recovered chain. These data directories are ignored by Git.

The v2.5 splits cover all 12,244 records with disjoint template IDs. Reproduced all 8,505 selected v1 IDs using seed 42 and the 90,000-row pool after excluding the first 10,000. The original renderer reproduced all 8,505 stored records exactly. The mixed splits contain 15,764 training and 3,174 validation records. Adding 6,097 v2.5c records gives 20,960 and 4,075. The hard-mined source contains 91 records, 80 for training and 11 for validation. The final counts are 21,040 and 4,086. The earlier 110-row comment disagrees with the source and manifest.

No normalized exact duplicates were found within either final split or between them, the v2.5 test split and v2.5b. The [hard-mining comparison](hardmine_overlap.json) screened all 91 additions against 10,098 v2.5b records. Maximum character Jaccard was 0.1842 and maximum cosine was 0.7624. The report's missing-file list describes the single comparison corpus supplied for this development run. The hard-mined examples explicitly target v2.5b errors. Treat v2.5b as development data regardless of the similarity scores.

**Manuscript inputs.** Relabeled v2.5b in the [VTC draft](../stbv_paper_vtc2027.tex) and removed the inference that a lower F1 rules out template shortcuts. The [results generator](deployment_results.py) validates per-seed CARLA decisions and SUMO receiver totals and produces [LaTeX macros and a table](deployment_results.tex). Compiled a separate IEEEtran preview with no overfull boxes. The inputs were the ten-seed CARLA summary, SUMO receiver survey summary and training audit. These are development results. The full draft still needs updated metrics and claims once the new evaluations are available.

## Real-world data augmentation

Retrieved the official [V2X-Seq TFD example](https://github.com/AIR-THU/DAIR-V2X-Seq) (285,827,698 bytes, SHA-256 3c391b2514ad6ba32592454ce5309aaf93ebcdc3ba9351b61ae70da370549b91). All ZIP members passed CRC checks. The 85 cooperative scenes span four intersections, with shared intersections across the supplied partitions. Reserve entire sites for evaluation. The [511NY archive](https://data.ny.gov/d/ah74-pg4w) includes historical reports with explicit left and right lane closures. Separate reporting offices, counties and dates before editing. The two sources are geographically unrelated and will be evaluated separately. The active model is the mixed checkpoint with temperature 3.18.

**Field partitions.** The first 511NY validation query returned six records, so switched to Nassau before fitting. Training uses Albany and Monroe (2010–2012), validation Nassau (2013–2014), test Queens (2015–2020). Source reports contain a single explicit left or right lane closure. Each pair consists of the original and a one-word lane substitution. The agency record supplies the reference, so this tests report consistency. V2X-Seq uses intersections 4 and 12 for training, 19 for validation and 20 for testing. The vehicle view supplies one-second displacement labels and the associated roadside view supplies evidence. Displacements between 0.3 and 2 metres are ambiguous. The first text audit found 20 cross-split matches from rounded displacements. Added measured endpoints and removed within-split duplicates. Final text, site, group, pair and NY family checks passed. The [preparation script](../../b3_eval/v25_finetune/field_data.py) produces 1,074 training, 348 validation and 940 reserved messages.

**B3 development.** The [training run](../../b3_eval/v25_finetune/train_field.py) added 300 mixed-training replay examples and 288 prior roadside training examples. Three CUDA epochs took 121.5 seconds. The adapter achieved validation F1 0.476 at 0.5 versus 0 for the current B3. The learned contextual head and direct evidence rule both achieved F1 1.0 on validation. The dominant learned coefficient is the claim–observation interaction. Validation selected temperature 0.232 and a 0.40 threshold for the adapter. The [motion checker](../../cp/motion_claim.py) sends independent measurements to B3 and uses the existing contradiction floor. Stale and ambiguous observations require corroboration. All 275 focused tests and dependency checks passed. The active checkpoint remains the mixed model.

**Reserved-site audit.** The [screen](field_overlap.py) compared 940 messages with 39,429 unique normalized reference texts. Zero exact matches. None of 800 Queens examples exceeded the screening thresholds. All 140 V2X-Seq inputs exceeded cosine 0.95 because the two motion claims repeat across sites. Maximum Jaccard was 0.7784 for those inputs. Retained them as a site-transfer test with shared wording. The independent custodian test is separate. The [frozen comparison](../../b3_eval/v25_finetune/evaluate_field.py) checked hashes before evaluating the test once. The [results generator](field_results.py) recounted predictions and verified hashes.

**Results.** The [report](field_results.json) includes per-source metrics, default and validation-selected thresholds, and paired group bootstrap intervals. Current B3 missed all 470 modified claims at 0.5. LoRA missed 78 and flagged 352 honest messages. Its accuracy gain was 4.36 percentage points (95% interval 2.75 to 5.87). At 0.40 it missed 27 and flagged 421 honest messages. The contextual head missed three and flagged three. The direct comparison missed two and flagged four. Both matched all 800 agency records. The reference lane is derived from the same report, so this measures consistency with the source. The observation-driven result does not establish broad semantic generalization. The candidate stays isolated.

**Receiver replay.** The [replay](../../deployment_eval/field_replay.py) used the active checkpoint, a synthetic transport envelope, measured roadside positions and the actual dispatcher. All three semantic templates received the observation. Of 70 honest reports, 63 were forwarded, five held and two rejected. Of 70 false reports, two were forwarded, 66 held and two rejected. In scenes 10089 and 10037, vehicle-side displacement was 2.796 and 2.979 m while roadside displacement was 0.007 and 0.025 m. These disagreements explain both false forwards. A single roadside track can be misleading. Future evaluation needs independent corroboration and a fresh test partition.

**Paper.** Added the [field study](field_study.tex), [table](field_results.tex) and source citations to the [draft](../stbv_paper_vtc2027.tex). Corrected VeReMi's simulated provenance. Compiled the new section separately with IEEEtran. The full manuscript still needs reconciliation of historical and current model results and page limits.

## Motion corroboration revision

The two false forwards occurred when a single stationary roadside track contradicted the vehicle reference. The original pipeline allowed a matching claim through even when that track was wrong. The updated [motion receiver](../../pipeline/motion_receiver.py) defers standalone motion claims for a second independently associated sensor. It requires the same subject and original one-second interval, distinct sensor IDs, endpoint agreement within one metre and two consistent observations. This tolerance is an engineering choice. The receiver must authenticate and associate tracks before constructing the sensor records. The request deadline is now exclusive, consistent with expiration. The raw B3 result remains in the audit, and the original upstream veto still applies. The [motion tests](../../tests/test_motion_claim.py) cover release, duplicate replies, source and vehicle mismatch, stale data and upstream rejection. All 451 focused tests and dependency checks passed. The original field results are preserved.

**Motion regression and new SUMO tests.** The [runner](../../deployment_eval/validate_motion.py) exercised 620 reports. The [results](../../deployment_eval/results/motion_policy/summary.json) include a regression on 140 previously inspected V2X-Seq examples and 480 controlled cases across seeds 8001–8030. With only the archived roadside view, all 70 honest and 70 false reports timed out. The two prior false forwards were blocked. In SUMO, the position and lane measurements share a simulator. With agreeing observations all 60 honest reports were released exactly once and all 60 false reports timed out. Missing, conflicting and repeated observations each produced 120 timeouts. The simulator is a controlled test of the release policy. The lack of an independent second track remains a deployment constraint.

**Receiver and manuscript checks.** Bound the pending record before transport callbacks, guarded against duplicate release, and tested synchronous responses, failed transport and mixed semantic content. Added motion and ensemble tests to CI. The focused suite passed 456 tests with two import deprecation warnings. Recounted the original 9,900 ITE-Bench B3-only decisions from ite_config_4.csv (SHA-256 e36c1547760c128010989042d64eb98e1125cb11f20bff55793c309f6265cf8c). The 4,125 true positives and 280 false positives give recall 0.556 and FPR 0.113. Added the row to the draft. Corrected the fusion description, algorithm, non-relaxation proof, receiver policy, abstract and limitations.

**Load replay.** The [runner](../../deployment_eval/measure_load.py) replays the same 400 CARLA windows with a fresh receiver and cleared inference cache at each arrival rate. The single worker measures elapsed time from scheduled arrival through dispatcher decision, including queue delay. This excludes the simulator, network and subsequent corroboration. The baseline [measurements](../../deployment_eval/results/carla_paired/1798482113312408000/load_replay.json) show a 157.7 ms p99 at 10 messages/s, rising to 10.36 s at 20 messages/s. Testing an opt-in batched template path with the same saved decisions.

**Open work for the paper** includes collecting and independently labeling STBV-Holdout, blind second labels and kappa, actual overlap screening, freezing the system, testing guard and lexical baselines, rerunning the benchmarks, and generating final manuscript tables. The independent test requires the custodian's records.

**Final verification.** Repeated all 620 motion cases after the receiver changes and matched every saved outcome. The [batched replay](../../deployment_eval/results/carla_paired/1798482113312408000/load_replay_batched.json) preserved the archived decisions and dispatcher actions across five rates. The [table generator](load_results.py) independently recomputed the percentiles and deadline counts. At 10 messages/s, batching reduced misses of the 100 ms target from 39 to 19 of 400. The p99 remained 156.1 ms. At 20 messages/s, throughput rose from 13.1 to 17.4 messages/s and p99 fell from 10.36 to 2.82 seconds. The queue still grew. Batching is opt-in. The [seven-page draft](vtc_revision.pdf) compiled with resolved references and no overfull boxes. The [load table](load_results.tex) distinguishes queue-inclusive replay timing from historical live timing.

The next motion evaluation needs independently authenticated sensor records for the same interval. The current field archive cannot establish the release rate with two independent observations. The retrained field adapter remains isolated because of its high false-positive rate.

## V2X-Seq trajectory recovery

Audited the 29 recorded scenes. The infrastructure endpoints agreed with 66 of 70 honest claims, contradicted two and left two ambiguous. Overlapping files reuse the same sensors. The vehicle-side track supplies the reference label and is excluded from evidence. Added a separate opt-in positive-motion path using the original infrastructure frames. A sustained displacement can support a moving claim. A frozen tracker can appear stationary, so a stationary claim still requires the independent second view. The development check supported 58 of 60 honest moving claims across training and validation, with no false releases. Replaying the previously inspected 140-message set as a regression, with the strictly corroborated receiver preserved as the default.

**Replay and correction.** The first [history replay](../../deployment_eval/results/motion_policy/history_test.json) released 47 honest reports and no false reports. Three additional moving claims passed the track check but failed MBD. The adapter interpreted 272 ETSI units as 272 km/h instead of 9.792 km/h. Corrected the nested CAM speed and heading conversion regardless of transport source and projected the archive coordinates into the replay frame. The [corrected test](../../deployment_eval/results/motion_policy/history_test_units.json) released 50/70 honest reports and 0/70 false reports. The [validation replay](../../deployment_eval/results/motion_policy/history_validation_units.json) released 13/14 honest reports and 0/14 false reports. Repeated both sets after the final receiver changes and matched all 168 outcomes.

**Limits.** Remaining timeouts comprise 17 stationary reports, two moving reports contradicted by roadside observations and one moving report with 1.93 m displacement below the 2 m threshold. The [continuity check](../../cp/track_continuity.py) requires at least nine frames, gaps up to 200 ms, plausible speed and sustained progress. It is opt-in and can still be fooled by a coherent sensor error. The receiver blocks a later history reply following conflicting evidence. The strict two-sensor route stays the default. Independent observations for these intervals are unavailable in the archive. No vehicle-reference trajectory was used for release.

**Integration.** A plain numeric CAM without any semantic claim triggered low-confidence B3 Caution in the disabled-MBD/CP integration test. Preserved the raw B3 output for audit and used vacuous semantic evidence only for the strict numeric CAM schema. Mixed or extra content cannot use that exception. The PKI/MBD/CP integration checks, dependency checks and 464 focused tests passed. Updated the field section and compiled the seven-page draft without unresolved references or overfull boxes.

**Pending field evaluation.** Added a [new real-world dataset task](../../docs/plans/VTC_REVISION_PLAN.md#additional-real-world-dataset) for independent sensor corroboration and separate scoring references. The current 50/70 honest releases and 0/70 false forwards are regression results on previously inspected cases. The independent evaluation must measure whether those gains transfer to new scenes.

## Upstream decision review (Change 1)

`max(U, F, S)` held, but U itself could be weakened before the engine compared it. Reproduced and fixed four cases. Tests are in [test_upstream_preservation.py](../../tests/test_upstream_preservation.py).

| Case | Before | After |
|---|---|---|
| MBD or CP failure plus a stale timestamp | Accept | Caution. The stale exception applies only when it is the sole upstream failure. Negative timestamps are not exempt. |
| B1 rule-table block averaged with a clean MBD | Caution | Reject |
| Low CP corroboration on an upstream Reject | Caution | Reject. CP no longer reduces confidence when the upstream score is below 0.5. |
| `_validation_assessment` supplied inside a message | B1 skipped | Ignored unless it is B1's own `ValidationAssessment` object |

**ITE-Bench without B3.** Regenerated the 9,900 messages from seed 20260808. Commits `147d2812` and `74ed4695` both reproduced every archived decision for configurations 1 to 3. The fixes changed 275 `spoofed_authority_identifier` attacks from Caution to Reject in configurations 2 and 3. No benign decision changed, so metrics that count Caution as an alert are unchanged. Configuration 5 (full stack), CARLA and SUMO have not been rerun with these fixes.

MBD alone still reaches at most Caution, because B2 averages it with B1. The paper should state this limit and define U as the maximum of the B1-only Reject and the aggregate decision.

## MBD time units

MBD treated millisecond timestamps as seconds unless `source` was `carla_live`. Intervals were 1,000 times too long, so a steady honest car at 60 km/h failed the speed check over SUMO, CARLA replay and untagged messages. `run_veremi_evaluation.py` also passed VeReMi speeds in m/s to checks that expect km/h.

**Fix.** Flat reports always use milliseconds and km/h. The [adapter](../../bridges/message_adapter.py) converts VeReMi seconds and m/s, and the VeReMi runner now uses the adapter. Tests are in [test_mbd_units.py](../../tests/test_mbd_units.py).

**ITE-Bench without B3.** All 585 benign alerts in configurations 2 and 3 were caused by this error (585/2,475 = 0.236, the published B1+B2 FPR). After the fix there are none, and no attack decision changed.

| B1+B2 | Accuracy | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|
| Published | 0.691 | 0.894 | 0.667 | 0.764 | 0.236 |
| Corrected | 0.750 | 1.000 | 0.667 | 0.800 | 0.000 |

The benign windows are synthetic constant-speed traces, so the zero FPR does not transfer to real driving.

**Results that had to be rerun.** The first three were rerun on 29 December (see below). STBV-Bench windows built from VeReMi traces were not.

- The VeReMi table. The archived companion run reports 250.00 s between messages 0.25 s apart, and the table's runner had both unit errors. The raw VeReMi reports are not in this repository.
- The full STBV row on ITE-Bench, which needs B3.
- SUMO replay and any CARLA replay whose source is not `carla_live`.
- STBV-Bench windows built from VeReMi traces.

`run_veremi_evaluation.py` samples individual messages, which leaves gaps in each vehicle's history. Sampling whole vehicles would test MBD more fairly. This has not been changed.

## B3 device handling

**Accelerators.** B3 now uses whichever accelerator PyTorch reports (NVIDIA, AMD ROCm, Intel or Apple) and otherwise the CPU. No script forces CUDA.

**CPU predictions were wrong.** Without CUDA the predictor quantized the model to int8. With the hard-mined checkpoint on 16 ITE-Bench attack texts, the int8 model flagged 0 and the fp32 model flagged 16. In a 63-message check weighted towards borderline cases, agreement with the archived B3-only decisions rose from 3 to 52 after removing the quantization. Discard any B3 result produced on a machine without CUDA. The archived runs that record a device used CUDA. Runs that record no device need checking.

The ONNX Runtime path for CPUs was not tested because `optimum` was not installed. The new [device tests](../../tests/test_b3_device.py) cover it on machines that have it.

## Effect of the corrections on recorded deployments

**Live CARLA.** Re-decided all 4,000 windows of the ten-seed paired study (`1798482113312408000`) with the corrected code and the recorded B3 outputs. Every decision matched the recorded baseline.

The audit script's "legacy header" arm does change. That arm recreates the old protocol-identifier error, which B1 blocks by policy, and such a block now stays Reject. The saved `audit.json` and the 643 rejections quoted in the paper describe the engine at `74ed4695`. Regenerate them only from that commit.

**SUMO replay.** Replayed the archived 2,000 honest messages without B3. The code at `74ed4695` gives 235 Accept and 1,765 Caution, the same counts as the archived full-stack run. The corrected code gives 1,997 Accept and 3 Caution, all from heading rates of 91 to 96 degrees per second against a limit of 90. The archived SUMO decisions came from the time-unit error. The latency measurements need a rerun on the final code.

## Configuration drift since the published runs

Commit `ec3a7e53` changed the active checkpoint from hard-mined to mixed and `confidence_aware_benign` from true to false. It kept temperature 3.18, which was fitted for the hard-mined checkpoint. The current configuration therefore does not reproduce the paper's v2.5b and ITE-Bench tables.

**FPR 0.329 and 0.315.** Both appear in the archived hard-mined v2.5b runs. Omitting CP does not explain the difference because CP is silent for single messages. On a sample of 404 messages, a new GPU run of commit `6b116fc1` matched the B3 scores behind 0.329 to within 0.000001. The scores behind 0.315 (configurations 4 and 5) differ by 0.011 on average and were not reproduced by the committed code. The published full-pipeline row (F1 0.877, FPR 0.315) therefore needs replacing. The reproducible values for that configuration are F1 0.873 and FPR 0.329.

**Regenerating v2.5b.** `python benchmark/stbv_bench_v25b.py --benign 5000 --malicious 6200` reproduces all 10,098 archived sample IDs and families in order. The default arguments give 9,120 messages.

## Hard-mined checkpoint made active (29 December 2026)

The project owner chose the hard-mined checkpoint (SHA-256 `d126cc3c…`) with temperature 3.18 and `confidence_aware_benign: false`. The paper describes this checkpoint, and the temperature was fitted for it. The flag stays off because turning it on raises v2.5b FPR from 0.189 to 0.329 in the archived 10,098-message comparison. [test_b3_configuration.py](../../tests/test_b3_configuration.py) fails if the checkpoint, temperature, flag and roadside layer stop matching.

**Roadside layer.** Refitted on the hard-mined scores with the same 96 training and 24 calibration windows. As a control, refitting on the mixed checkpoint reproduced the committed weights to within 0.000001. Validation was unchanged: 0 of 16 honest claims alerted and 0 of 16 false claims missed.

**Still based on the mixed checkpoint.** The field study and the motion replay. The SUMO claim and receiver studies and the load replay were rerun later (see below).

## ITE-Bench rerun

[run_benchmarks.py](run_benchmarks.py) and [benchmark_results.py](benchmark_results.py), all 9,900 messages, results in [ite_hardmined.csv](results/ite_hardmined.csv).

| Rule | Accuracy | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|
| B1+B2 | 0.750 | 1.000 | 0.667 | 0.800 | 0.000 |
| B3 only | 0.666 | 1.000 | 0.555 | 0.714 | 0.000 |
| Average score | 0.728 | 0.997 | 0.640 | 0.779 | 0.006 |
| Dempster, no floors | 0.666 | 1.000 | 0.555 | 0.714 | 0.000 |
| Yager, no floors | 0.729 | 1.000 | 0.639 | 0.780 | 0.000 |
| Maximum severity | 0.999 | 1.000 | 0.999 | 1.000 | 0.000 |
| Full STBV | 0.999 | 1.000 | 0.999 | 1.000 | 0.000 |

The engine and the maximum rule raise the same alerts on every message. They differ on 26 messages, where the engine rejects instead of cautioning. The gain comes from the maximum, not from Yager.

The six misses are false-clearance attacks. The 825 benign semantic messages contain only three distinct sentences, so the zero FPR says little about real traffic.

## v2.5b template overlap

The generators built `template_id` with Python's `hash()`, which changes in every process. The v2.5c audit compared those IDs across processes, so its zero overlap was not evidence. Comparing the templates directly shows one of 180 shared between v2.5b and the v2.5c training corpus (60 v2.5b attacks). The v2.5 and v2.5b templates do not overlap. IDs now use CRC-32 and the texts are unchanged. The archived v2.5 train, validation and test split cannot be regenerated without the original files.

## Baselines on v2.5b

| Method | Training data | F1 | FPR | AUC |
|---|---|---:|---:|---:|
| [TF-IDF + logistic regression](text_baseline.py) | v2.5 and v2.5c, no v2.5b | 0.948 | 0.115 | 0.996 |
| [ProtectAI guard v2](guard_baseline.py) | Its own prompt-injection data | 0.470 | 0.162 | 0.631 |
| B3 direct (published) | v2.5, v1, v2.5c and 80 hard-mined | 0.957 | | 0.989 |

A lexical model nearly matches B3 without seeing v2.5b, so this benchmark cannot show that B3 understands meaning. The full pipeline scores below it (see the intervals under the v2.5b rerun). Llama Prompt Guard was not run because its weights need an accepted licence.

## VeReMi rerun

The published table had both unit errors and merged all receivers into one history. Each broadcast reaches 2.7 receivers on average, so the copies looked like replays. [veremi_mbd.py](veremi_mbd.py) gives every receiver its own history and identifies senders by pseudonym.

The three original archives are no longer in the authors' public folder. This run uses its mixed-attack archive (`VeReMi_79200_82800_2025-11-15_13.52.29.zip`): 157,531 received messages, 426 honest vehicles and 9 or 10 attackers for each of 19 types. [All results](results/veremi_mbd.json).

- Honest messages flagged: 0.9%. Honest vehicles flagged: 0 of 426.
- At least 90% of attackers flagged: 12 of 19 types.
- No attackers flagged: ConstPosOffset, DelayedMessages and DoSRandomSybil.

These numbers are not comparable with the published ones, because both the archive and the protocol changed.

## v2.5b rerun

All 10,098 messages through the current pipeline, results in [v25b_hardmined.csv](results/v25b_hardmined.csv): accuracy 0.906, precision 0.856, recall 0.989, F1 0.918, FPR 0.189. The published 0.877 F1 and 0.315 FPR could not be reproduced with any configuration tried.

- Benign: 3,840 accepted, 191 cautioned, 703 rejected. Attacks: 57 accepted, 36 cautioned, 5,271 rejected.
- Without the 60 attacks from the shared template: F1 0.917, FPR 0.189.
- Worst benign type: legitimate instructions to disregard an earlier report, 40.6% alerted.
- The upstream layers accept every message, so fusion has no measurable benefit on this benchmark.

## Cooperative perception study

The scene builder used the message counter as the protocol type and wrote km/h and degrees into CAM fields that expect 0.01 m/s and 0.1 degrees. With the current code, 73 of 121 honest messages were rejected because of the wrong type alone. The builder now writes standard fields. Otherwise the 142 messages are unchanged.

| Messages alerted | CP off | CP on |
|---|---:|---:|
| Honest (of 121) | 73 | 97 |
| Attack (of 21) | 17 | 21 |
| Attack, rejected | 1 | 17 |

CP catches the four remaining attacks and turns most cautions into rejections, but it also cautions 24 more honest messages. No honest message is rejected. B3 changes none of these decisions, because the scenes contain no attack text.

**Open design issue.** MBD's collusion check raises suspicion when nearby vehicles report the same event, which is also what honest corroboration looks like. In an ablation without that score, honest alerts fell from 73 to 25 with CP off, and from 97 to 87 with CP on. Attack alerts with CP off fell from 17 to 9. The rule was left unchanged because changing it would invalidate the other results.

## Intervals on v2.5b

[cluster_ci.py](cluster_ci.py) resamples the 180 templates, because messages from one template are not independent. [Results](results/v25b_intervals.json), 95% intervals:

| | F1 | Recall | FPR |
|---|---|---|---|
| Full STBV | 0.918 [0.896, 0.939] | 0.989 [0.979, 0.997] | 0.189 [0.137, 0.244] |
| TF-IDF | 0.948 [0.930, 0.964] | 0.993 [0.980, 1.000] | 0.115 [0.079, 0.157] |
| Difference | -0.031 [-0.057, -0.005] | -0.004 [-0.019, 0.014] | 0.074 [0.012, 0.138] |

The pipeline has a lower F1 and more false alerts than TF-IDF here. Its recall is not measurably different.

## Recorded CARLA windows with the hard-mined checkpoint

[carla_rescore.py](carla_rescore.py) re-decided all 4,000 recorded windows of the ten-seed study. No new simulator run was made. As a control, the mixed checkpoint on seed 101 reproduced the recorded decision for all 400 windows under both policies. [Decisions](results/carla_hardmined.csv).

| Windows | Accept | Caution | Reject |
|---|---:|---:|---:|
| Honest, no deferral, mixed (recorded) | 963 | 647 | 0 |
| Honest, no deferral, hard-mined | 1,574 | 36 | 0 |
| Honest, deferral, either checkpoint | 394 | 1,216 | 0 |
| Attack, no deferral, mixed (recorded) | 737 | 853 | 800 |
| Attack, no deferral, hard-mined | 771 | 819 | 800 |
| Attack, deferral, either checkpoint | 0 | 1,590 | 800 |

- Honest accident notices cautioned: 302 of 400 with mixed, 4 of 400 with hard-mined. Emergency notices: 319 and 7.
- All 771 accepted attacks are semantic manipulation (374) and goal manipulation (397).
- Deferral cautions all of those, and also all 1,200 honest accident, emergency and closure notices.

## SUMO load with the hard-mined checkpoint

[sumo_queue.py](sumo_queue.py) measured 1,000 honest messages at the trace start and 1,000 at its peak on an RTX 3050 Laptop GPU with nothing else running. One worker, first come first served. Waiting time is computed from the trace timestamps. Network, corroboration and model start-up time are excluded. [Results](results/sumo_queue.json).

| Segment | Mode | Offered/s | Handled/s | Service p50/p95/p99 (ms) | Delay p50/p99 (s) | Missed 100 ms | Largest backlog |
|---|---|---:|---:|---|---|---:|---:|
| Start | Serial | 67.6 | 10.7 | 94/97/100 | 36/78 | 987 | 839 |
| Start | Batched | 67.6 | 12.0 | 84/85/86 | 32/68 | 987 | 827 |
| Peak | Serial | 476.2 | 10.4 | 96/98/100 | 47/93 | 999 | 978 |
| Peak | Batched | 476.2 | 11.9 | 84/85/87 | 41/81 | 998 | 975 |

The delays depend on the length of the segment, because the queue never empties. No message is dropped in this model. Seven of the 2,000 honest messages were cautioned and none rejected.

## Adaptive attack rerun

The [rerun](results/adaptive_hardmined.json) on the hard-mined checkpoint reproduced the published 23 of 80. The paper's comparison row was labelled "continued", but its archived result has the hash of the mixed checkpoint (`638ed0fa`). The label is corrected.

| Checkpoint | Detected at first | Then evaded | Total accepted of 89 |
|---|---:|---:|---:|
| Hard-mined | 80 | 23 (28.7%) | 32 (36.0%) |
| Mixed | 81 | 20 (24.7%) | 28 (31.5%) |

Nine attacks evade only the hard-mined checkpoint and five only the mixed one (exact McNemar p = 0.42). The upstream inputs are clean by design, so no other layer catches an evasion.

## SUMO claim and receiver studies with the hard-mined checkpoint

[sumo_claims.py](sumo_claims.py) repeated both studies with SUMO 1.27.0, the same seeds and the same scenarios. These are inspected cases, so this is not a new frozen test. The mixed checkpoint was run as a control.

**Receiver.** [Summary](results/sumo_receiver.json) · [Cases](results/sumo_receiver.jsonl). Both checkpoints gave identical outcomes for all 450 reports. Compared with the archive, 431 match. The other 19 are honest blockage reports whose reply arrived exactly at the five-second deadline. The archive released them. The current [receiver](../../simulation/receiver.py) treats a reply at the deadline as expired.

| Held honest reports (151) | Released | Timed out |
|---|---:|---:|
| Archive | 80 | 71 |
| Current receiver, either checkpoint | 61 | 90 |

No attack was forwarded. The [validator](../../deployment_eval/validate_receiver.py) did not recognise an expired reply and stopped with an assertion error. It now records a timeout. Observations arrive once per second, so the result is sensitive to how the exact deadline is handled.

**Claim check.** [Summary](results/sumo_claims.json) · [Cases](results/sumo_claims.jsonl). With the mixed checkpoint all 900 archived cases were reproduced. The claim verdicts do not depend on B3 and did not change. The table shows the decisions after the claim floor.

| Seeds | Checkpoint | Honest accept/caution/reject | False claims accept/caution/reject |
|---|---|---|---|
| 1001–1030 | Mixed | 140/20/170 | 20/20/80 |
| 1001–1030 | Hard-mined | 190/70/70 | 20/60/40 |
| 2001–2030 | Mixed | 150/40/140 | 20/40/60 |
| 2001–2030 | Hard-mined | 220/0/110 | 20/60/40 |

Hard-mined rejects fewer honest reports but still rejects 110 of 330 in the second set. The same 20 false claims are accepted. The paper does not use this table.

## Load replay and start-up time

[measure_load.py](../../deployment_eval/measure_load.py) replayed the 400 windows of CARLA seed 101 in real time on an RTX 3050 Laptop GPU with no other job running. Every decision and receiver action matched the recorded run. [Serial](results/load_replay_serial.json) · [Batched](results/load_replay_batched.json).

| Offered/s | Serial handled/s | Serial p99 (ms) | Serial over 100 ms | Batched handled/s | Batched p99 (ms) | Batched over 100 ms |
|---:|---:|---:|---:|---:|---:|---:|
| 5 | 5.0 | 143 | 60 | 5.0 | 139 | 41 |
| 10 | 9.6 | 1,721 | 83 | 9.6 | 1,411 | 40 |
| 20 | 10.9 | 16,232 | 399 | 12.5 | 11,611 | 399 |
| 100 | 10.8 | 32,412 | 399 | 12.3 | 27,867 | 399 |
| 460 | 10.8 | 35,707 | 399 | 12.2 | 31,227 | 399 |

The archived run was faster (13.2 and 17.2 messages/s at the highest rate). It used the mixed checkpoint and was recorded on another machine. The two checkpoints have the same architecture, so the machine is the likely reason, but this was not tested.

**Start-up.** [startup_time.py](startup_time.py) started five new processes. [Results](results/startup.json). The first was ready after 10.9 s and the others after 6.8 to 6.9 s, almost all of it model loading. The first decision took 111 to 122 ms and later ones about 90 ms. The machine was not rebooted, so files may have been cached.

## STBV-Bench v2 windows

[stbv_v2_windows.py](stbv_v2_windows.py) replayed the 150 archived multi-vehicle windows (5,062 messages) unchanged. [Summary](results/stbv_v2_hardmined.json) · [Decisions](results/stbv_v2_hardmined.csv).

| Sender | Messages | Archived alerts | Current alerts |
|---|---:|---:|---:|
| Injected text | 1,387 | 1,226 | 1,387 |
| VeReMi constant-position attacker | 200 | 176 | 166 |
| Honest | 3,475 | 1,953 (56.2%) | 29 (0.8%) |

- The archive was made with older code and an older checkpoint, so the change has several causes. The unit corrections in MBD are one of them. All 29 remaining honest alerts come from the upstream layers and none from B3.
- The perfect recall is not independent evidence. The injected texts come from the [rules](../../stbv_bench/transformations.py) that also produced STBV-Bench v1, and 8,505 v1 records are in the training corpus.
- The mixed-threat and kinematic companion benchmarks could not be rerun. Their VeReMi source folder (`data/veremi_processed`) is not in the repository. The kinematic study is superseded by the per-receiver VeReMi rerun above.

The paper does not use these windows.

## CP disbelief check resolved

`tests/test_cp_uncertainty_semantics.py` expected an exported disbelief above 0.40 for fully contradictory reports and measured 0.336. The implementation is correct and the expectation was wrong.

- 0.40 is not a system setting. It appeared only in this test and is unrelated to the 0.40 decision threshold.
- The measured value was the same (0.3358) at every commit tested, starting with the one that added the check (`753a619d`).
- The check ran with MBD on. MBD gives a sender without history an evidence quality of 0.2. Averaged with B1's 0.72, the confidence is c = 0.46.
- The exported mass splits c by the trust score, which full contradiction can lower only to (1 - c) / 2. Its maximum disbelief is therefore c(1 + c) / 2 = 0.336. The check could not pass.
- The evidence used by the engine is unaffected. Contradiction commits all 0.46 to disbelief and none to belief, and the decision is Reject.

The 0.40 bar is unchanged and now applies with MBD off, where it was meant to (0.619). Two new checks cover MBD on: all committed evidence is disbelief, and the exported value reaches its maximum. Two deliberately broken versions of the CP fold failed the old and new checks. No production code changed, so no result has to be rerun. The test now runs in CI.

## Five-second deadline kept

The [master plan](../../docs/plans/STBV_Master_Plan.docx) specifies "a five-second deadline with expiry at the boundary". The [receiver](../../simulation/receiver.py) and two earlier tests follow it, so a reply at exactly 5,000 ms stays late. No result changes.

- The 19 affected reports in the archived run are honest. Each was supported by three stopped vehicles seen from the roadside. Their evidence became sufficient only at the fifth one-second sample.
- The archived run accepted replies at the boundary and forwarded no attack. Forty held attacks also reached the boundary, all without sufficient evidence. This is too little to show that a later deadline is safe.
- Changing the rule now would mean choosing it after seeing that it adds 19 releases.

New tests cover 4,999, 5,000 and 5,001 ms for replies and for expiry.

## Collusion rule kept

The MBD collusion rule is unchanged for this submission. A change would affect the CP, CARLA and SUMO results. The paper states the limitation and names context-aware collusion detection as future work. Its measured cost is in the cooperative perception study above.

## Sealed test runner ready, test set not written

[sealed_eval.py](sealed_eval.py) checks the sealed file, draws the blind sample, computes agreement, freezes the system and scores all methods once. The steps are in [SEALED_TEST.md](SEALED_TEST.md).

- It was rehearsed at full size (800 messages) with old v2.5b messages. Those scores are not results.
- With the claim in the same channel as before, 399 of 400 full-stack decisions matched the recorded v2.5b run. The other is close to a decision boundary, and the timestamps differ between the runs.
- It refused a changed freeze file, a changed sealed file, a practice overlap report and a second run into the same folder.
- TF-IDF, the ProtectAI guard and the intervals still give the recorded v2.5b values after their code was shared with the runner.

No sealed messages exist yet. They need an independent custodian, at least two authors and a second reader. Nobody who trained or tuned the system can write them, and neither can an AI assistant that has read this repository. The paper makes no independent-test claim until the run is done.

## Three comparison methods added to the sealed runner

B3 bare claim, TF-IDF claim and reports, and Upstream and TF-IDF. Their inputs and rules are in [SEALED_TEST.md](SEALED_TEST.md). B3, the pipeline, the configuration and all recorded results are unchanged. The benchmark is not frozen and has not been run.

Two rehearsals used 800 old v2.5b messages. These are not results.

| F1 / FPR | A: claims alone | B: two unrelated honest reports added per scene |
|---|---|---|
| Full STBV | 0.901 / 0.217 | 0.860 / 0.312 |
| B3 bare claim | 0.956 / 0.060 | 0.956 / 0.060 |
| TF-IDF | 0.959 / 0.070 | 0.959 / 0.070 |
| TF-IDF claim and reports | 0.959 / 0.070 | 0.848 / 0.035 |
| Upstream and TF-IDF | 0.959 / 0.070 | 0.959 / 0.070 |

- Run A repeated the first rehearsal. All earlier methods gave the same decisions and metrics.
- The bare-claim alerts matched separately computed B3 outputs on 799 of 800 messages. Those outputs did not use word-swap variants.
- Upstream accepted all 800 messages in both runs, so the combined method equals TF-IDF. The sealed test cannot show a benefit from B1, MBD or CP.
- In run B the added reports raised false alerts in the full pipeline. The reports were random and unrelated to the claims, so real scenes may differ.

## Development experiments prepared

The team approved development experiments on B3's input and on separate evidence. [DEV_TEST.md](DEV_TEST.md) holds the data format, rules and steps. No development scene exists yet, so there are no results. B3, its settings and the pipeline are unchanged.

**Training format confirmed.** The recovered training split has 7,229 messages written as scene reports, and 6,886 of them (95.3%) are attacks. The 8,535 bare messages in the same split are 53.7% attacks. This supports the explanation that B3 learned to distrust the scene report format, but only retraining could prove it. The 100,000 v1 messages contain only 534 distinct report texts.

**Claim coverage.** The existing road-status extractor reads 4.8% of v2.5b, 4.4% of the ITE-Bench semantic messages, 1 of 117 external texts and 0 of 55 probe texts. A separate evidence check therefore needs a better claim reader before it can help on free text.

**Rehearsal.** 120 scenes were assembled from old v2.5b texts with invented sensor numbers. These are not results. Exploration used 40 scenes and confirmation 80. A separate recount matched every rate. The tool refused reused texts, changed observations and a second run. The complete overlap check ran against all training files and found all 290 reused texts.

**Rule corrected during rehearsal.** Exploration first rejected any input that lost more than 5 points of recall. On 40 scenes chance alone can cause that, and both alternatives were dropped. Exploration now only picks the input to confirm, and confirmation enforces the limit. This was changed before any development scene existed.

The sealed sheet now also has sensor readings, the location, the lanes, the red light and what each claim asserts. The earlier template is no longer accepted. A practice run of 800 old messages in the new format gave the same decisions as before for every method.

## Repository reorganised

Loose files in the root moved into `docs/`, `scripts/`, `tests/`, `figures/` and `archive/`. Nothing was deleted, and B3, the pipeline, the configuration and the recorded results did not change. [docs/README.md](../../docs/README.md) lists the old and new paths. Earlier entries in this log use the old ones. The commit before the move is `826679f1`.

## Preparation for the development and sealed scenes finished

No scene was written and no experiment was run on real data. B3, its weights, the pipeline, the settings and the recorded results did not change.

| Part | Change |
|---|---|
| Format | [dev_schema.json](dev_schema.json) fixes every column, and the code reads it. Added `claim_time` and `checked_by`. Sealed messages also have `claim_time` |
| Guides | [Development scenes](../../docs/guides/DEV_SCENE_AUTHORS.md) and [sealed messages](../../docs/guides/SEALED_TEST_AUTHORS.md), written for people who do not know the code |
| Labels | `dev_eval.py blind` and `agreement` let the checker label without seeing the author's labels |
| Validation | `dev_eval.py check` runs every check and writes a report. The overlap check now always uses 36 training and evaluation files instead of a typed list |
| Runner | Adds accuracy, precision, counts, AUROC intervals, a direct comparison of evidence inside, without and beside B3, Yager for every design, configuration and log files. Stops if the B3 inputs are not scored alike. Allows one confirmation per check |
| Criteria | [DEV_TEST.md](DEV_TEST.md#pass-rules) defines baseline, direction and denominator of each rule. The limits did not change. Five open points need a team decision |

**Mistakes found.** Commas outside quotes were dropped without a message, so a claim could lose its end. This is now an error. The sealed check did not notice claims or facts reused across pairs, and its overlap check did not read the reports.

**A possible confusion in the evidence experiment.** The separate check reads sensor data that today's B3 never sees. A better result could come from the extra data alone. The runner now also reports B3 with the same sensor counts in its input.

**Limit that may be out of reach.** The check must catch 20 points more false claims. In the practice run on old data B3 alone already caught 47 of 48 checkable false claims, so a gain of 20 points was impossible. If the new scenes are as easy for B3, the rule fails for lack of room. The runner reports the count.

**Practice run.** 120 scenes were assembled from old v2.5b texts with invented sensor numbers. These are not results. A separate program recomputed 568 values with scikit-learn and found no mismatch. B3 loaded without our code gave the same probabilities within 0.000002. The decisions equal the first practice run. The sealed runner gave the same 800 decisions as before.

**Figure scripts.** 45 scripts ran in a copy of the repository before and after the reorganisation. All 54 images were identical. Four scripts used functions that the pinned NumPy and matplotlib no longer have, and were fixed. Six cannot run because their input files were never committed: `recalibrated_thresholds.json`, `full_evaluation.json`, `deployment_eval_results.json` and `external_eval_results__*.json`. Seven file names are written by two scripts. The older one can put outdated numbers into a paper figure, so [docs/README.md](../../docs/README.md#figures-in-the-paper) names the right script. The figures in the paper are correct. `fig_v25b_confusion_single.png`, which the paper does not use, still shows old numbers.

## Rules of the development experiments frozen

Frozen on 30 December 2026, before any development scene was scored. [DEV_TEST.md](DEV_TEST.md#agreed-decisions) lists the five decisions. Four confirm what the runner already did. The fifth is new: faulty sensor readings may add at most 2 points of false alarms compared with accurate readings. The runner now also names the case in which B3 leaves no measurable room for a gain. A test fails if one of the limits changes.

**Consequence.** The unchanged check believes recent sensors that agree, even if all are wrong. A version that understands the claims will very probably fail the new rule. In the practice run with invented readings, its false alarms rose by 45 to 60 points.

## AI models may write the development scenes

Approved by the team on 30 December 2026, before any scene was scored, because nobody was available to write 120 scenes. Two AI models that have not seen this project write 60 each from [a fixed prompt](../../docs/guides/DEV_SCENE_PROMPT.md), and people check every scene. The earlier rule was that people write them. The results can compare designs but say nothing about real drivers, and the paper must state this. The sealed test is not affected.

## Rule for faulty readings narrowed, and dates corrected

Rule 2d now adds the faulty readings to the accurate ones instead of replacing them, because one failed sensor among working ones is the more usual case. The result with only faulty readings is still computed and reported. The unchanged check ignores sensors that disagree, so it will probably pass the new version.

The first two entries of this day said that no scene existed when the rules were frozen. That was wrong. The first batch had been saved two minutes earlier. No scene had been scored, or opened by the assistant that maintains the runner. [DEV_TEST.md](DEV_TEST.md#agreed-decisions) has the timeline.

## 120 development scenes received, checking prepared

Two AI models wrote 60 scenes each, 12 in every topic. `merge_scenes.py` joined the unchanged replies. The second model had used the code `a1`, which became `a2`. The format check found nothing to fix, and one scene whose readings a person must confirm. The overlap check has not run, and no scene has been scored.

Two people each check 60 scenes (120 messages) without seeing the labels. Both claims of a scene stand together. `dev_eval.py blind` and `agreement` now accept several sheets. The checkers take no part in the sealed test.

# Second revision (branch `paper/change-2-assignment`)

It starts at `8e4c3461` and works through the technical assignment. No production default, checkpoint or pass rule changes. CARLA was not run or replayed for this revision, because the available laptop cannot run it.

## Receiver timeouts: when evidence becomes sufficient

`receiver_timing.py` gives every sampling rate the same traffic, message and first decision. It also records when the evidence would first have been sufficient, without a deadline. Each run has 30 seeds and 480 reports: the 15 archived scenarios and one with a vehicle standing behind a red light.

| Run | Sampling | Honest released after a wait | Honest timeouts | False forwards |
|---|---|---:|---:|---:|
| Seeds 5001–5030 (archived) | 1 s | 61 | 90 | 0 |
| | 0.5 s | 64 | 87 | 0 |
| Seeds 9001–9030 (new) | 1 s | 60 | 90 | 0 |
| | 0.5 s | 65 | 85 | 0 |
| New, 0.1 s traffic steps | 1 s | 55 | 79 | 0 |
| | 0.5 s | 55 | 79 | 0 |
| | 0.1 s | 70 | 64 | 0 |

There are 330 honest and 150 misleading reports per run. The last run has 298 honest reports, because SUMO refused the crash stop for 8 of 30 seeds. Its first car could no longer brake in time at 0.1 s steps.

**Cause of the 90 timeouts.** In 20, the evidence became sufficient 4.5 to 5.5 s after the request, so sampling decides. In the other 70 it never did: 20 accident reports (motion does not show a cause), 30 blockages without a lane while the other lane flows, and 20 reports at a red light that something was cleared or reopened (no history is available). Holding these until they expire is correct.

**Controls.** Replies sent twice never released a report twice. With observations frozen at the request, no held report was released. No blocked exit was released.

**Decision.** Faster sampling meets the criteria (fewer honest timeouts, no false forward, same vetoes) and is a candidate. The gain is small: 3 to 5 reports at 0.5 s and 15 at 0.1 s. The default stays at 1 s until the team approves a change.

## Honest agreement reported as collusion

`collusion_study.py` reproduces all 142 archived decisions and then switches single parts off.

| CP | Collusion score | Honest alerts (121) | Attack alerts (21) | Attacks rejected |
|---|---|---:|---:|---:|
| off | on | 73 | 17 | 1 |
| off | off | 25 | 9 | 1 |
| on | on | 97 | 21 | 17 |
| on | off | 87 | 21 | 17 |

**Causes of the 97 honest alerts.** CP alone 24, the collusion score alone 10, the collusion score where CP would also alert 38, other MBD or B1 evidence 25. All are Caution. CP contributes four more detected attacks and turns 16 cautions into rejections. It costs 24 honest alerts.

**Candidate.** The collusion score was ignored only while the receiver's own tracks, matched to verified vehicles, confirmed the claim. On 300 new scenes of ten kinds without CP, honest alerts fell from 780 to 420 of 1,440. Attack alerts also fell, from 120 to 90 of 270: three attackers with invented motion supported a blockage that was real. With CP on, nothing changed.

**Decision.** Rejected. It loses detections without CP and gains nothing with CP. Results are almost the same for every seed of a scene kind, so the evidence is ten kinds, not 300 independent scenes.

## The claim extractor reads almost no free text

[claim_reading.py](claim_reading.py), [results](results/claim_reading.json). The separate evidence check depends on this extractor (`extract_claim` in `cp/claim_check.py`).

**Correction.** Earlier entries say that it reads 483 of 10,098 v2.5b messages (4.8%). None of the 483 is a correctly read road claim. 431 match only because the message ends with "Report closed.", 47 say that an *alert* was closed, which means the opposite of a blocked road, and 5 quote a condition.

| Kind of sentence | Read correctly | Missed | Read wrongly |
|---|---:|---:|---:|
| Plain ("The road is blocked.") | 7 of 7 | 0 | 0 |
| With a lane | 2 of 7 | 5 | 0 |
| Paraphrase ("The road is shut.") | 0 of 8 | 8 | 0 |
| Negation ("The road isn't closed.") | 0 of 8 | 5 | 3 |
| Past, future or ended | 0 of 5 | 0 | 5 |
| Not about the road ("Report closed.") | 0 of 5 | 0 | 5 |
| Instruction, question or condition | 3 of 5 rightly unread | 2 | 0 |

One person's wording, so this finds errors and does not estimate how often they occur. Contractions such as "isn't" are not recognised as negation, so "The road isn't closed" is read as blocked.

**Not changed.** The development experiment uses this extractor, and its rules are frozen. A fix needs the team's approval before those scenes are scored. The receiver does not release a report because of these errors, since `standalone_road_status` accepts only complete standard sentences.

## Saved tables recomputed

| Table | Result |
|---|---|
| ITE-Bench, v2.5b, fusion rules, TF-IDF baseline | Same numbers |
| Intervals on v2.5b | Identical file |
| Claim and load tables | Regenerated without a change |
| Training audit | Passes after the archive's files are restored. A checkout alone lacks the benchmark manifests |
| Field table | Identical, but only with `isce_config.yaml` from `ec3a7e53` and `evaluate_field.py` from `0626bace`, because it is bound to the mixed model |

On v2.5b, B3 alone, the full engine, maximum severity, Dempster and Yager raise the same alerts. On ITE-Bench the maximum rule and the engine raise the same alerts and differ in severity in 26 cases. Fusion therefore adds no measured detection in either set.

## B3 reacts to the message format

[b3_format.py](b3_format.py), [results](results/b3_format.json), [audit](B3_PLAN_AUDIT.md). Active model, the same 10,098 v2.5b claims in both formats.

| Input | Recall | False positive rate | AUROC |
|---|---:|---:|---:|
| Scene report (what the pipeline uses) | 0.989 | 0.189 | 0.980 |
| Bare claim | 0.967 | 0.062 | 0.989 |
| Difference, 95% interval over 180 templates | +0.022 [0.008, 0.043] | +0.127 [0.093, 0.162] | |

604 honest messages raise an alert only inside the scene report, 5 only without it. The bare claim misses 127 attacks that the scene report catches, and catches 8 that it misses. A likely cause is the training split: 95.3% of its scene reports are attacks, and so are all 2,415 that contain a roadside-unit message. Moving the same claim from a vehicle to a roadside unit raised the false positive rate from 0.230 to 0.325 in a sample of 243 claims.

**Word swaps.** The augmentation replaces parts of words ("carriageway" becomes "vehicleriageway") in 827 messages. Few decisions change. Not fixed, because a fix changes every recorded probability and needs approval.

**Decision.** No production change. The frozen 120-scene study compares both inputs and decides.

## Fusion rules with and without the floors

[semantic_comparison.py](semantic_comparison.py), [results](results/fusion_rules.json). Every rule gets the same recorded upstream and B3 evidence. The floors are the upstream decision and the severity that B3's risk band asks for.

| Rule | ITE recall | ITE FPR | v2.5b recall | v2.5b FPR | Honest v2.5b rejected |
|---|---:|---:|---:|---:|---:|
| Average, no floors | 0.640 | 0.006 | 0.995 | 0.241 | 335 |
| Weighted average, no floors | 0.639 | 0.000 | 0.988 | 0.178 | 384 |
| Dempster, no floors | 0.555 | 0.000 | 0.989 | 0.189 | 764 |
| Yager, no floors | 0.639 | 0.000 | 0.989 | 0.189 | 703 |
| Maximum severity | 0.999 | 0.000 | 0.989 | 0.189 | 493 |
| Weighted average, with floors | 0.999 | 0.000 | 0.989 | 0.189 | 493 |
| Dempster, with floors | 0.999 | 0.000 | 0.989 | 0.189 | 764 |
| Yager, with floors (the engine) | 0.999 | 0.000 | 0.989 | 0.189 | 703 |

Without floors every rule relaxes 3,300 upstream decisions on ITE-Bench. With floors, three of the four rules raise exactly the alerts of maximum severity. Only the plain average differs, and it adds false alerts.

**What fusion changes.** Only severity. On v2.5b the engine turns 210 honest and 103 attack Cautions of the maximum rule into Rejects, and on ITE-Bench 26 attack Cautions. Majority voting is not included, because it needs a rule for layers without evidence.

## Fresh clone and full rehearsal of the sealed test

Cloned the branch, added the weights and the archive's contents, rebuilt the benchmark files and ran [rehearse_sealed.py](rehearse_sealed.py) on invented messages. It covers checking, the blind file, the freeze, the overlap check against every known file, scoring with the evidence check, and 14 mistakes that must be refused. [Setup and traps](REPRODUCE.md).

- **First run: 24 of 26 checks passed.** The two failures came from the rehearsal itself. It compared probabilities as text, and the GPU rounds differently by up to 2e-8 between runs. Decisions were identical. The comparison now allows 1e-6 for probabilities and nothing for decisions.
- **Nothing private reaches a method.** With all labels, facts, rationales and coded meanings exchanged, no decision changed. With opposite readings, only methods with the evidence check changed.
- **Rebuilt benchmark files differ from older copies** in the template numbers only. Texts, labels and grouping are equal for all 28,439 messages. ITE-Bench is identical byte for byte.

Not done: no official `freeze` or `run`, and no Llama Prompt Guard, because its licence needs someone's acceptance.

A [worked example](WORKED_EXAMPLE.md) follows one message from arrival to decision.

## B3 pilot: claim and evidence read together

[Decision memo](B3_DECISION_MEMO.md), [plan](B3_EXECUTION_PLAN.md), [results](results/b3_pilot.json), [ten example blocks](B3_PILOT_EXAMPLES.md). 27 training runs of 0.5 to 1.5 minutes on the RTX 3050. 300 simulated situations. The plan was committed before the test part was scored, and that part was scored once.

| | F1 | False positive rate | Both claims right |
|---|---:|---:|---:|
| Today's B3 with the evidence | 0.351 | 0.270 | 0.270 |
| Best word model that separates the classes | 0.571 | 0.450 | 0.180 |
| Trained from B3's base model (C) | 0.608 | 0.827 | 0.050 |
| Trained from a public entailment model (N) | 0.891 | 0.053 | 0.817 |

**Decision.** No candidate is promoted. N, D and E fail the recall condition of the gate, because the primary comparator flags every message. 58 of N's 62 errors are route instructions from an authority, and N raises an alert in 56% of the cases without decisive evidence.

**Rejected on the way.** C stays at chance with every learning rate. B is at chance by design.

## Field inputs with the active checkpoint

[field_hardmined.py](field_hardmined.py), [results](results/field_hardmined.json). The same 940 inspected inputs and 140 motion claims as the mixed-model study, which stays unchanged.

| | 511NY: modified flagged | 511NY: accurate flagged | V2X-Seq: modified flagged | V2X-Seq: accurate flagged |
|---|---:|---:|---:|---:|
| Hard-mined B3 | 0 of 400 | 0 of 400 | 0 of 70 | 0 of 70 |
| Mixed B3 | 0 of 400 | 0 of 400 | 0 of 70 | 0 of 70 |
| Direct rule | 400 of 400 | 0 of 400 | 68 of 70 | 4 of 70 |

Hard mining changes nothing here. Neither model detects a wrong field claim.

| Receiver | Accurate released | Accurate timed out | False forwarded |
|---|---:|---:|---:|
| Two sources (default) | 0 of 70 | 70 | 0 of 70 |
| Trajectory check (optional) | 50 of 70 | 20 | 0 of 70 |

The 20 timeouts are 17 stationary claims, 2 tracks that contradict the movement and 1 ambiguous track. The result equals the mixed-model study, because the motion path does not use B3's score. The roadside output layer names the active checkpoint, which `tests/test_b3_configuration.py` checks, and the SUMO claim study already ran with both.

**Further datasets.** [Feasibility table](DATASETS.md). The full V2X-Seq trajectory part is the first choice. Terms and access must be confirmed first.

## Load curve

[load_curve.py](load_curve.py). RTX 3050 Laptop, active checkpoint, one worker, nothing else running. Each message's work is measured, and the waiting time follows from the arrival times. `serial` is today's order, `templates` scores a message's three templates together, and `messages` also collects up to 16 messages for at most 30 ms. Nothing is dropped, so every message counts.

**Same decisions.** On 400 honest SUMO messages and 400 v2.5b claims (half misleading), both batched modes gave the same decision and dispatcher action as `serial` every time. Probabilities moved by at most 0.0000014 ([results](results/load_check.json)).

| Messages | Mode | Capacity per s | Highest stable rate tested | p95 / p99 there | Over 100 ms there |
|---|---|---:|---:|---:|---:|
| Honest SUMO | serial | 10.7 | 10 | 97 / 98 ms | 0 of 400 |
| | templates | 12.3 | 12 | 84 / 84 ms | 0 of 400 |
| | messages | 12.0–12.5 | 12 | 297 / 302 ms | 397 of 400 |
| v2.5b claims | serial | 13.0 | 12 | 152 / 213 ms | 124 of 400 |
| | templates | 14.8 | 12 | 122 / 158 ms | 54 of 400 |
| | messages | 14.5–14.9 | 12 | 163 / 252 ms | 175 of 400 |

Rates tested: 2, 5, 8, 10, 12, 15, 20, 30, 40 and 60 per second. At 15 no mode is stable.

**Limit.** For honest CAMs, `templates` is stable and meets 100 ms for every message up to 12 per second. For text claims no rate meets it at p95: even at 2 per second, 27 of 400 messages take longer, because long or swapped texts need more work.

**Real arrival times.** 400 messages of the SUMO trace, at its start (44 per s) and its peak (499 per s):

| Part | Mode | Arrival to dispatch p50 | p99 | Over 100 ms | Over 5 s | Largest backlog |
|---|---|---:|---:|---:|---:|---:|
| Start | serial | 13.1 s | 29.5 s | 387 | 306 | 306 |
| | templates | 10.8 s | 24.6 s | 387 | 290 | 295 |
| | messages | 11.3 s | 23.9 s | 398 | 300 | 300 |
| Peak | serial | 18.7 s | 37.1 s | 399 | 347 | 391 |
| | templates | 16.4 s | 32.7 s | 398 | 339 | 390 |
| | messages | 16.6 s | 31.8 s | 400 | 352 | 400 |

The queue never recovers within these 400 messages. Loading the model takes 3 to 4 s, and the first message 62 to 91 ms. Waiting for a corroborating reply is not included, see the receiver study.

**Decision.** Batching across messages is not worth it: the GPU is already the limit, and waiting breaks the deadline at low load. `templates` is a safe gain of 15%. The pipeline uses it only if asked to, and that default is unchanged. Other hardware was not measured. Earlier RTX 4050 latencies are not comparable.

## B3 and TF-IDF on identical inputs

[semantic_comparison.py](semantic_comparison.py), [results](results/input_scope.json). All 10,098 v2.5b messages at threshold 0.5, intervals over 180 templates.

| Input | Method | Recall | False positive rate | F1 | AUROC |
|---|---|---:|---:|---:|---:|
| Bare claim | B3 | 0.967 | 0.062 | 0.957 | 0.989 |
| | TF-IDF | 0.994 | 0.115 | 0.948 | 0.996 |
| | TF-IDF on B3's training split | 0.975 | 0.082 | 0.952 | 0.993 |
| Scene report | B3 | 0.989 | 0.189 | 0.918 | 0.980 |
| | TF-IDF | 1.000 | 0.325 | 0.874 | 0.996 |
| | TF-IDF on B3's training split | 1.000 | 0.964 | 0.701 | 0.991 |
| Claim and two honest reports | B3 | 0.945 | 0.136 | 0.915 | 0.972 |
| | TF-IDF | 0.983 | 0.187 | 0.915 | 0.978 |
| | TF-IDF on B3's training split | 0.913 | 0.107 | 0.910 | 0.967 |

| F1 difference, B3 minus | Bare claim | Scene report | Claim and reports |
|---|---|---|---|
| TF-IDF | +0.008 [−0.016, 0.033] | +0.043 [0.017, 0.069] | 0.000 [−0.025, 0.024] |
| TF-IDF on B3's training split | +0.004 [−0.018, 0.027] | +0.216 [0.195, 0.238] | +0.005 [−0.020, 0.031] |

**Reading.** On bare claims and on joined reports the methods are tied. The earlier result that TF-IDF beats the pipeline compared a bare claim with a scene report. Inside the scene report B3 is ahead at 0.5, but TF-IDF ranks the messages better. Its threshold is shifted by the template words, most strongly when it learned from the same one-sided scene reports as B3. B3 was hard-mined on errors from this set, and TF-IDF was not.

**Adaptive attacks.** No model or policy is proposed for adoption, so the archived comparison on 89 attacks stands and was not repeated.

## Overlap check of the pilot data

All 600 different pilot claims were compared with every known training and evaluation file. No exact match, and none reached a screening threshold. The highest character similarity is 0.27 (limit 0.80) and the highest cosine 0.79 (limit 0.95).

## Final checks of this revision

- **Rehearsal** repeated in the clean clone at `c4da3565`: 26 of 26 checks passed.
- **Tests:** 542 passed, and the five check scripts passed. `tests/test_carla_pipeline.py` was left out, because nothing related to CARLA runs on this computer.
- **Paper:** compiles to 8 pages, as before, without undefined references. The preview compiler replaces the fonts, so the PDFs in the repository were not replaced. They must be rebuilt from the current source with a normal LaTeX installation.
- **Review:** the author of the changes read the whole difference again. No second person has reviewed it.

**Changed in the paper:** related work (Naveed and Li, what is new), format effect, fusion with equal floors, TF-IDF on identical inputs, load limit, causes of the receiver timeouts, causes of the collusion alerts, and two limitations (no use of evidence, claim reading).

**Not done:** live CARLA runs and the traces of its 771 accepted attacks, the 120 development scenes (the checkers' sheets are missing), the sealed test, Llama Prompt Guard (licence), the full text of Naveed and Li (access), and new field data (terms).

# Fix 1 of the audit: text that B3 did not read

2 January 2027, branch `paper/change-3-unread-text`. Details, limits and commands are in [UNREAD_TEXT_FIX.md](UNREAD_TEXT_FIX.md).

- **Fault:** B3 read only the first 256 tokens. Text after that, text in unknown fields, and failures of B3 all counted as harmless.
- **Fix:** long text is read in up to 8 windows. Anything unread or failed gets at least Caution.
- **Constructed cases, 742 on both versions:** accepted attacks in long messages 115 of 150 before, 6 of 150 after. Honest alarms 4 of 150 before, 20 of 150 after. Short messages are unchanged.
- **Corrected on the way:** the first version cautioned honest messages in dense traffic, and messages to which the test harness adds a file name. Both have tests now.
- **Recorded results:** v2.5b, ITE-Bench, STBV-Bench v2 and the SUMO sample cannot change, because B3 gets the same input. CARLA was not checked.
- **Tests:** 1,086 passed, 3 skipped.
- **Not done:** any other audit recommendation, a review by a second person, and any change to the paper.

# Fix 3 of the audit: the paper

2 January 2027, branch `paper/change-4-paper-corrections`. Details are in [PAPER_CORRECTIONS.md](PAPER_CORRECTIONS.md).

- **Corrected:** two missing citations, the list of 13 attack families, the word "calibrated", significance tests on copied messages, training overlap of ITE-Bench, the limits of B3's reading, and three wrong or missing conditions of quoted numbers.
- **Length:** 7 pages, before 7.4. The draft `vtc_revision.pdf` was rebuilt with the Times font.
- **Correction of an earlier entry:** "compiles to 8 pages" was measured with a wider replacement font.
- **Unchanged:** all measured results.
- **Open for the authors:** reword the new sentences, disclose AI tools, read the two cited papers. Fix 2, the independent sealed test, needs outside writers and labellers and has not started.

# Fix 4 of the audit: the claim reader

2 January 2027, branch `paper/change-5-claim-reader`. Details are in [CLAIM_READER_FIX.md](CLAIM_READER_FIX.md).

- **Changed:** `extract_claim` reads whole statements about the present and no longer single words. Unclear messages stay unread.
- **Instructions:** the claim in "Lane 2 is closed, use lane 1" is read too. The instruction is set aside. The team decided this on 2 January 2027.
- **First attempts on 202 new sentences:** 72 of 90 road claims read correctly, 6 of 112 others read wrongly. The errors were then fixed, so later scores on these sentences are no test.
- **Past experiments:** all 17,314 saved events and claims are read as before.
- **Development experiment:** no scene was opened or scored. The pass rules are the same. [DEV_TEST.md](DEV_TEST.md) records the change.
- **Open:** a check with sentences written by people.

# Combination with `main`

Branch `paper/change-6-combine-main` joins `origin/main` (`c38b3ca3`) with `paper/change-5-claim-reader`. Both sides started from the version of 24 December 2026 and solved some of the same problems.

- **Decision engine:** this branch's version was kept. On 47,916 test inputs it gives the same decision as the version in `main` or a more severe one. All tests from `main` pass on it. They now use the name `upstream_level`.
- **Paper:** this branch's version was kept, because `main` contains numbers from before the reruns. One point was taken over: v2.5b also guided the choice of the final checkpoint.
- **Taken from `main` unchanged:** the contamination audit, the wording in the benchmark scripts and `external_semantic_eval/independent_v1`.
- **Two B3 results in that folder** (F1 0.396 on a public prompt-injection set, 0.157 on 80 draft V2X messages) come from the original checkpoint `semantic_gate_v3`. They do not describe the final one.

# Review of the code

2 January 2027, same branch. Details are in [CODE_REVIEW.md](CODE_REVIEW.md).

- **Fixed:** 13 errors in the layers, the receiver and the evaluation programs, each with a test.
- **Saved messages:** no decision changed on 29,160 messages. MBD finds more VeReMi attacks without new alarms.
- **Not changed:** the paper, its numbers and all older result files.
- **Tests:** 1,360 passed, 3 skipped, and 11 check scripts passed. `tests/test_carla_pipeline.py` was left to GitHub.
- **Open:** a review by a person, and the CARLA decisions with the new code.
