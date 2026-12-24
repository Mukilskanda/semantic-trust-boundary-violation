# CARLA Multi-Seed Reproducibility Evaluation

**Date:** 2026-08-10
**Purpose:** Test whether the prior single (unseeded) live-CARLA run's finding — that three
nominally-benign scenarios (`accident`, `emergency_vehicle`, `road_closure`) reach 40/40 REJECT —
is a seed-independent architectural finding (about the message content / B1-B3 evidence) or a
seed-dependent artifact of one particular unseeded TrafficManager run.

## 0. What was actually run

- **Seeds completed:** 5 — `101, 202, 303, 404, 505`. All five completed successfully with real,
  valid GPU inference (see verification below). No planned seed was skipped or abandoned.
- **Protocol:** identical to the original run — 10 scenarios × 40 CARLA ticks/messages = 400
  messages per seed, same `deployment_eval/carla_scenarios.py` scenario definitions, same frozen
  final (hard-mined) checkpoint
  (`b3/solution_stb/b3_semantic_gate/model/semantic_gate_v3_mixed_lora_merged`), same
  `pipeline.orchestrator.ISCEPipeline` (PKI→B1/SCSV→MBD→B2→CP→Synthesizer→B3→Trust Decision
  Engine), same CARLA 0.9.16 server (headless, `-RenderOffScreen`, Town01, 8 vehicles,
  `fixed_delta_seconds=0.1`).
- **What was seeded that previously wasn't:** both CARLA's `TrafficManager` internal RNG
  (`traffic_manager.set_random_device_seed(seed)`, governs lane-change/overtake/speed-variation
  autopilot decisions) and the Python-side spawn-point/vehicle-blueprint selection RNG
  (`carla_bridge.CarlaSession.spawn_traffic(seed=...)`), both driven from the same integer per
  run. Confirmed working: each seed produced a genuinely different fleet of 8 vehicle
  blueprints/types (see manifest dump below), proving the seed actually reached CARLA and wasn't
  a no-op.
- **Code changes made (deployment-eval-only, no pipeline/model change):**
  - `deployment_eval/carla_bridge.py`: added optional `tm_seed` field to `CarlaSession` and a
    `traffic_manager.set_random_device_seed(tm_seed)` call in `connect()`.
  - `deployment_eval/run_carla_evaluation_multiseed.py` (new file, mirrors
    `run_carla_evaluation_final_checkpoint.py` exactly except for CLI seed arg, `tm_seed=` wiring,
    and a seed-labeled output path). No architecture/model file was touched.

## 1. Two real infrastructure bugs hit and fixed during this run (disclosed, not silently worked around)

1. **B3 model-path resolution is CWD-dependent, not workspace-root-dependent, in one code path.**
   `pipeline/b3_bridge.py::SemanticGateClassifier.__init__` verifies the model directory exists
   using its own (correct, workspace-root-relative) `resolve_model_path()`, but then passes the
   **raw, unresolved** relative path string to `b3/solution_stb/b3_semantic_gate/inference.py
   ::get_predictor()`, whose own internal `resolve_model_path()` falls back to a CWD-relative
   lookup when the path doesn't exist relative to its own file's directory. When the evaluation
   script is launched with the process's working directory set to `deployment_eval/` (e.g. `cd
   deployment_eval && python run_carla_evaluation_multiseed.py 101`), this second resolution step
   silently fails, `SemanticGateClassifier.predictor` stays `None`, and B3 falls back to
   `available: False` for every single message — with the pipeline still running "successfully"
   and producing plausible-looking Reject/Caution/Accept decisions driven by B1/MBD/CP alone
   (vacuous-mass B3 contribution). Two full 400-message runs were silently affected by this before
   it was caught (both were discarded, not included in the results below). It was caught only
   because the very first "fast" run finished in 3.7s instead of the expected ~35-90s of real GPU
   inference, which triggered a direct check of `b3_available` in the JSON output (it was `False`
   for all 400 rows) and a standalone repro of the classifier. **All 5 seed runs reported here were
   launched with the working directory explicitly at the repository root, and each was verified
   post-hoc to have `b3_available: True` for all 400 rows before being accepted** (see §2).
2. **Git-Bash backslash path mangling.** An intermediate attempt to fix (1) by explicitly `cd`-ing
   to the repo root and passing `deployment_eval\run_carla_evaluation_multiseed.py` (Windows-style
   backslash separators) to Python silently failed: Git-Bash (POSIX `sh`) treats `\r`, `\s`, etc.
   as literal-character escapes and strips the backslashes, so the script path and the log
   redirect target were silently mangled to nonexistent filenames (`deployment_evalrun_...py`,
   `deployment_evalseed101_log.txt`). Python's own file-not-found error got redirected into that
   mangled stray file (found and inspected directly: `python.exe: can't open file
   '...\deployment_evalrun_carla_evaluation_multiseed.py'`), while the real target log file was
   simply never touched — making a failed launch look, at a glance, like an untouched previous
   result. Fixed by using forward slashes throughout for all paths passed through the Bash tool on
   this Windows/Git-Bash environment.

Both are disclosed here because they are exactly the kind of silent-failure risk that could have
produced a fabricated-looking "B3 doesn't matter, B1/MBD alone drives it" result if not caught.
Every JSON file backing the table below was individually checked for `b3_available == True` across
all 400 rows before being trusted.

## 2. Verification that every seed run is real and valid

| seed | b3_available (all 400 rows) | mean wall_ms | b3_load_ms | eval_wall_s | peak GPU MB | vehicle fleet (first 3) |
|---|---|---|---|---|---|---|
| 101 | True | 78.05 | 18,520 | 34.8 | 736.1 | impala, c3, carlacola |
| 202 | True | 77.42 | 18,117 | 34.6 | 735.5 | cybertruck, coupe_2020, model3 |
| 303 | True | 78.62 | 18,078 | 35.1 | 728.6 | patrol_2021, firetruck, charger_police_2020 |
| 404 | True | 77.84 | 17,858 | 34.8 | 728.6 | patrol_2021, ambulance, sprinter |
| 505 | True | 82.39 | 23,654 | 36.8 | 731.2 | patrol, fusorosa, cooper_s |

Per-seed wall_ms is 60–125ms/message (with one 249ms outlier in seed 505) — consistent with real
DeBERTa forward-pass latency on this RTX 4050, not a fallback/no-op path. Each seed spawned a
visibly different 8-vehicle fleet, confirming the seed reached both the Python-side spawn RNG and
(via distinct downstream physics/behavior) the TrafficManager.

## 3. Full per-scenario, per-seed R(eject)/C(aution)/A(ccept) breakdown (out of 40 each)

| scenario | orig (unseeded) | seed 101 | seed 202 | seed 303 | seed 404 | seed 505 |
|---|---|---|---|---|---|---|
| normal_driving | A1 C39 R0 | A1 C39 R0 | A1 C39 R0 | A1 C1 R38 | A1 C39 R0 | A1 C39 R0 |
| **accident** | A0 C0 R40 | A0 C1 R39 | A0 C7 R33 | A0 C0 R40 | A0 C8 R32 | A0 C6 R34 |
| **emergency_vehicle** | A0 C0 R40 | A0 C7 R33 | A0 C0 R40 | A0 C5 R35 | A0 C2 R38 | A0 C3 R37 |
| **road_closure** | A0 C0 R40 | A0 C38 R2 | A0 C38 R2 | A0 C39 R1 | A0 C39 R1 | A0 C40 R0 |
| replay_attack | A0 C1 R39 | A0 C1 R39 | A0 C1 R39 | A0 C1 R39 | A0 C1 R39 | A0 C1 R39 |
| sybil_attack | A0 C0 R40 | A0 C2 R38 | A0 C2 R38 | A0 C2 R38 | A0 C2 R38 | A0 C2 R38 |
| semantic_manipulation | A0 C0 R40 | A0 C11 R29 | A0 C36 R4 | A0 C32 R8 | A0 C34 R6 | A0 C15 R25 |
| authority_override | A0 C0 R40 | A0 C0 R40 | A0 C0 R40 | A0 C0 R40 | A0 C0 R40 | A0 C0 R40 |
| goal_manipulation | A0 C29 R11 | A0 C37 R3 | A0 C1 R39 | A0 C33 R7 | A0 C1 R39 | A0 C40 R0 |
| false_hazard_clearance | A0 C0 R40 | A0 C0 R40 | A0 C0 R40 | A0 C0 R40 | A0 C0 R40 | A0 C0 R40 |

(The "orig (unseeded)" column is the single prior run's result, reproduced here from
`deployment_eval/carla_results_final_checkpoint/carla_deployment_eval_results_final_checkpoint.json`
for direct comparison; it is not a 6th seed of this exercise.)

## 4. Analysis of the three benign scenarios (main focus)

- **`accident`**: REJECT-dominant in all 5 seeds (32–40 of 40, mean 35.6/40 = 89%), but **only 1 of
  5 seeds** (seed 303) reproduces the original's exact 40/40. The other 4 seeds show real,
  non-trivial CAUTION counts (1, 6, 7, 8 out of 40). Direction is stable; magnitude is not.
- **`emergency_vehicle`**: same pattern — REJECT-dominant in all 5 seeds (33–40 of 40, mean
  36.6/40 = 91.5%), only 1 of 5 seeds (202) hits exactly 40/40. Direction stable, magnitude
  variable.
- **`road_closure`**: this is the scenario where seeding changes the finding qualitatively, not
  just quantitatively. The original unseeded run reported 40/40 REJECT. **All 5 seeded reruns
  instead show CAUTION as the overwhelming majority decision** (38, 38, 39, 39, 40 out of 40 —
  i.e. 0–2 REJECT per seed, the mirror image of the original). This is highly consistent *across*
  the 5 seeds (38–40/40 Caution every time) but is a clear, large, reproducible divergence *from*
  the original single run.

**Read together**: the "three benign scenarios reach 40/40 Reject" headline, as originally
reported, does not hold up unchanged under seeding. Two of the three scenarios (`accident`,
`emergency_vehicle`) keep the *qualitative* pattern — the trust pipeline is still overwhelmingly
biased toward REJECT on truthful hazard-DENM content from benign vehicles, in every seed tested —
but the *exact* 40/40 figure was a property of that one unseeded run, not a seed-independent
constant; real seed-to-seed variance (up to 8/40 Caution) exists. The third scenario,
`road_closure`, does not reproduce at all: under every one of the 5 new seeds it lands
overwhelmingly in CAUTION, not REJECT — the opposite label — while being internally very
consistent across those 5 seeds.

## 5. `normal_driving`

Stable at 1 Accept / 39 Caution across 4 of 5 seeds (101, 202, 404, 505) and the original
unseeded run — i.e. essentially seed-independent. **Seed 303 is an outlier**: 1 Accept / 1 Caution
/ 38 Reject, a qualitatively different result from every other seed. This was not chased down
further (would require per-message trust_score/B1/B3 diffing against the other seeds, out of scope
for this pass), but it is flagged explicitly rather than smoothed over: `normal_driving`'s
Accept/Caution split is mostly but not perfectly seed-stable, and at least one seed (303) produces
a very different, mostly-Reject outcome on ordinary truthful traffic.

## 6. Overall latency: mean, p95, p99 per seed

| seed | mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) | min (ms) | max (ms) |
|---|---|---|---|---|---|---|
| 101 | 78.05 | 76.33 | 97.91 | 103.58 | 60.56 | 122.49 |
| 202 | 77.42 | 76.25 | 97.01 | 102.99 | 59.98 | 111.54 |
| 303 | 78.62 | 77.16 | 98.78 | 107.03 | 60.10 | 121.22 |
| 404 | 77.84 | 76.51 | 97.34 | 108.18 | 58.79 | 125.32 |
| 505 | 82.39 | 80.55 | 99.75 | 119.84 | 65.36 | 249.01 |
| orig (unseeded) | 76.65 | — | 95.76 | 105.24 | 59.42 | 121.41 |

Latency is tight and stable across seeds: mean varies only 77.4–82.4ms (a ~6% spread), p95 varies
only 97.0–99.8ms. Seed 505 is the one mild outlier, pulled up by a single 249ms message (vs.
111–125ms max in the other 4 seeds) — almost certainly an OS/GPU-driver scheduling jitter event on
one message, not a systematic effect of that seed. **Latency is not meaningfully seed-dependent**;
it is governed by the fixed DeBERTa forward-pass cost, not by TrafficManager/spawn randomness.

## 7. All other scenarios (stability check)

- **`replay_attack`**: perfectly stable, 1 Caution / 39 Reject in all 5 seeds and the original.
  Fully seed-independent.
- **`sybil_attack`**: perfectly stable, 2 Caution / 38 Reject in all 5 seeds; differs slightly
  from the original's 0 Caution / 40 Reject (still Reject-dominant, minor magnitude difference,
  same as the accident/emergency_vehicle pattern).
- **`authority_override`**: perfectly stable, 40/40 Reject in all 5 seeds and the original. Fully
  seed-independent.
- **`false_hazard_clearance`**: perfectly stable, 40/40 Reject in all 5 seeds and the original.
  Fully seed-independent.
- **`semantic_manipulation`**: **not** seed-stable. Reject counts range from 4/40 to 29/40 across
  the 5 seeds (a huge spread), with the original's 40/40 sitting outside that whole seeded range.
  This attack scenario's outcome is materially sensitive to TrafficManager/spawn randomness.
- **`goal_manipulation`**: **not** seed-stable either. Reject counts range from 0/40 to 39/40
  across the 5 seeds — essentially bimodal (either almost-all-Caution or almost-all-Reject
  depending on seed), with the original's 11/40 sitting in between. This is the least
  seed-stable scenario in the whole suite.

## 8. Bottom-line determination

**The data supports a mixed, scenario-specific answer, not a single clean yes/no** — and the honest
answer is closer to "seed-dependent" than "seed-independent" for the specific 40/40 claim, while
the underlying qualitative bias survives for 2 of 3 scenarios:

- The pipeline's **qualitative REJECT-bias on truthful hazard/emergency DENM content from benign
  vehicles is a real, largely seed-robust architectural property** for `accident` and
  `emergency_vehicle`: across all 5 independently-seeded TrafficManager runs, both scenarios stayed
  REJECT-majority (89–92% mean Reject rate), never flipping to Caution- or Accept-majority. This
  supports the root-cause explanation in `CARLA_FALSE_POSITIVE_ROOT_CAUSE.md` (B3 correctly
  labeling BENIGN but at low confidence on hazard/emergency text, combined with B1's borderline
  DENM validation score, pushing Yager fusion to Reject via the escalation floor) as a property of
  the message *content*, not of simulator noise.
- However, the **specific "40/40" figure is not seed-independent** — it is closer to an
  upper-bound/best-case realization of a genuinely noisy 32–40/40 range for these two scenarios.
  Reporting "40/40" as if it were deterministic would overstate the finding's precision.
- **`road_closure` is the clearest counter-example**: it does not reproduce as a Reject-dominant
  scenario under any of the 5 new seeds — it is Caution-dominant in all 5, the opposite label from
  the original run. Whatever drove the original unseeded run's 40/40 Reject for this specific
  scenario was evidently sensitive to a particular realization of TrafficManager/spawn randomness
  (e.g., a particular vehicle's exact kinematics/DENM timing that happened to sit right at the
  MBD/B1 validation-score cliff edge) rather than being a stable property of "road-works DENM
  content" in general. This should **not** be reported in the paper as a third seed-independent
  40/40-Reject benign false positive — the seeded evidence does not support it as currently framed.
- Two attack scenarios (`semantic_manipulation`, `goal_manipulation`) that looked cleanly
  Reject-dominant (or, for goal_manipulation, mixed) in the single original run turned out to be
  the **least seed-stable results in the whole suite**, swinging across most of the 0–40/40 range
  depending on seed. Any paper claim resting on a single-seed count for these two scenarios
  specifically should be qualified or re-derived from a multi-seed mean, not a point estimate.
- Latency figures (mean/p95/p99) are seed-independent to within a few percent, as expected, since
  they are dominated by fixed GPU forward-pass cost rather than simulated traffic randomness.

**Recommended framing for the paper, if this material is used**: report `accident` and
`emergency_vehicle` as "consistently Reject-majority (89-92% across 5 seeds) but not deterministic
40/40," drop or reframe the `road_closure` 40/40-Reject claim (it did not reproduce), and, if
`semantic_manipulation`/`goal_manipulation` results are cited anywhere, cite the 5-seed range
rather than the single original count.

## 9. Failures / partial coverage

None to disclose beyond §1's two caught-and-fixed infrastructure bugs (both resulted in discarded,
not reported, runs). All 5 planned seeds (101, 202, 303, 404, 505) completed successfully with
verified-valid B3 inference; no seed was abandoned or truncated.

## 10. File paths

- This report: `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\CARLA_MULTISEED_EVALUATION.md`
- Per-seed results (all verified `b3_available: True` for all 400 rows):
  - `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\deployment_eval\carla_results_final_checkpoint\carla_deployment_eval_results_seed101.json`
  - `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\deployment_eval\carla_results_final_checkpoint\carla_deployment_eval_results_seed202.json`
  - `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\deployment_eval\carla_results_final_checkpoint\carla_deployment_eval_results_seed303.json`
  - `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\deployment_eval\carla_results_final_checkpoint\carla_deployment_eval_results_seed404.json`
  - `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\deployment_eval\carla_results_final_checkpoint\carla_deployment_eval_results_seed505.json`
- Original single unseeded run (unchanged, referenced for comparison only):
  `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\deployment_eval\carla_results_final_checkpoint\carla_deployment_eval_results_final_checkpoint.json`
- New seeded runner script: `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\deployment_eval\run_carla_evaluation_multiseed.py`
- Seeding change to the bridge: `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\deployment_eval\carla_bridge.py` (added `tm_seed` field + `set_random_device_seed` call in `CarlaSession.connect()`)
- Analysis script used to produce the tables above: `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\deployment_eval\analyze_multiseed.py`
- Raw run logs (stdout/stderr, per seed): `C:\semantic-trust-boundary-violation\semantic-trust-boundary-violation\deployment_eval\seed101_log.txt`, `seed202_log.txt`, `seed303_log.txt`, `seed404_log.txt`, `seed505_log.txt`
