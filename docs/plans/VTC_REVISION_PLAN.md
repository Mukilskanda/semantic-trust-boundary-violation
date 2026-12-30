# STBV revision after VTC Spring 2027

Working source: `papers/stbv_paper_vtc2027.tex`. Verify against the submitted PDF before editing. Preserve the submitted version and its results. The current YAML selects the mixed checkpoint, while the VTC draft headlines the hard-mined checkpoint. Record the exact code, weights, calibration, policy and data hashes for each new run.

## 1. Define the guarantee and test it

The VTC draft describes two successive applications of Yager's rule. The current orchestrator aggregates B1 and MBD through B2, adjusts the score and confidence using CP, then combines two masses once. Update the algorithm and figure to match the evaluated implementation. Yager's binary rule is commutative and generally non-associative. Document the fixed aggregation order and the reason for grouping correlated upstream signals.

For fixed upstream inputs, let U be the decision with B3 unavailable, F the thresholded fused score and S the semantic policy floor. With Accept < Caution < Reject, the current engine returns max(U,F,S) on nonfatal inputs. A vacuous semantic mass leaves the upstream mass unchanged. Thus the decision cannot fall below U. Fatal validation rejects before fusion. Explicitly distinguish the final label from the fused score and U from a raw B1 threshold. Check the stale-timestamp exception and the policy's unavailable branch when proving equivalence.

Reproduce the following direct engine probe with default policy, nonfatal invalid B1 and B2 validation score 0.20, and benign B3 confidence 0.99. These are synthetic inputs, not measured traffic.

| Upstream confidence | B3 unavailable | Benign B3 |
|---|---|---|
| 0.95 | 0.215 Reject | 0.612 Reject |
| 0.25 | 0.425 Caution | 0.891 Caution |

Add regression coverage for both cases, all semantic bands, threshold boundaries, fatal failures, and unavailable B3. Decide whether raw upstream rejections must also be preserved. If so, define an explicit upstream veto and measure the resulting false alarms. Remove the claim that monotonicity of the input mass mapping alone proves monotonicity of the fused score. Recheck the scope of determinism and totality.

## 2. Establish independent evaluation

Treat v2.5b as development data once its errors inform hard mining. Audit the provenance of every candidate checkpoint and previously inspected corpus. Freeze the model, calibration, threshold, templates and analysis plan before opening a new test set. Use independently authored, template-disjoint scenarios with paired benign and misleading claims, including legitimate emergencies. Group by source, scenario and template family. Check exact and near duplicates across splits. Document annotation agreement and adjudication. Keep the final labels inaccessible during development.

Compare TF-IDF/logistic regression, B3 alone, upstream alone, a simple maximum-severity policy and Yager fusion with identical inputs. Include a version with the same policy floors but without Yager. Report paired differences with scene-level confidence intervals, per-family results and errors by source. Test whether lexical cues explain performance using matched wording and changed context. Keep the existing 55-item probe exploratory.

## 3. Measure operational consequences

Separate benign Accept, Caution and Reject rates. Report both Caution-or-Reject and Reject-only false positives, with accident and emergency breakdowns. Evaluate downstream policies that pass advisory messages, request corroboration or suppress messages. Measure missed hazards, delayed warnings and unnecessary interventions. Choose operating points on validation data.

Exercise CP with populated event labels, consistent and contradictory reports, sparse coverage and unrelated traffic. Compare CP on and off on the same scenes. For adaptive attacks, report both conditional success on initially detected cases and end-to-end evasion on a common cohort across checkpoints. Track which upstream evidence still catches an evasion.

### Additional real-world dataset

- [ ] Shortlist a new field dataset with synchronized observations of the same vehicle from separate sensors, verifiable track associations and a separate reference for scoring. Check coverage of stationary vehicles, moving vehicles, occlusion and sensor disagreements.
- [ ] Reserve sites and time intervals before development. Use the [sealed evaluation protocol](../../papers/revision/SEALED_TEST.md) for independent labeling and overlap checks. Keep the reference measurements outside the receiver inputs.
- [ ] Compare the default two-sensor receiver and optional trajectory check on identical reports. Include missing, stale and conflicting observations. Report honest releases, timeouts, false forwards and delay by scene. Test whether the reduction in timeouts transfers beyond the inspected V2X-Seq cases.

## 4. Recheck deployment and revise claims

Replay timestamped SUMO arrivals at original pacing and peak load. Measure queue wait, service time, end-to-end p50/p95/p99, deadline misses, drops and backlog. Report startup separately. Repeat CARLA scenarios across seeds, including road closure, and show per-seed variation. Restrict real-time claims to the tested load and hardware.

Frame the contribution around the threat model, evidence integration and measured decision effects. Reconcile the B2 name with the active implementation. Verify every table against its run manifest, inspect figures at printed column width and complete bibliographic entries.
