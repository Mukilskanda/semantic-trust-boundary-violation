# Reviewer concerns and the evidence for each

Concerns as listed in `docs/plans/STBV_Master_Plan.docx` (reviewers A, B and C). Status on 2 January 2027. This replaces `docs/manuscript/REVIEWER_RESPONSE_MATRIX.md`, which answers a reconstructed review.

| Concern | Answer now | Evidence | Still open |
|---|---|---|---|
| A, C: fusion can relax an upstream rejection | The final label is max(U, F, S), so it cannot | Proposition 1. `tests/test_decision_non_relaxation.py`, `tests/test_upstream_preservation.py`. No relaxed case in 19,998 benchmark messages ([fusion](results/fusion_rules.json)) | – |
| A: Yager's order changes outcomes | True in general. The engine combines exactly two masses once | [Worked example](WORKED_EXAMPLE.md) with a three-source counterexample. Algorithm 1 | – |
| A, B, C: test feedback, small external sample | v2.5b is labeled as development data throughout | [Sealed protocol](SEALED_TEST.md), runner and [rehearsal](rehearse_sealed.py) are ready | **The independent test itself.** Nothing in this branch replaces it |
| A, B: a word model does as well | Conceded. TF-IDF reaches F1 0.948 against 0.918 for the pipeline. On identical bare claims the two are tied | [Intervals](results/v25b_intervals.json), [format effect](results/b3_format.json), [same-input comparison](results/input_scope.json), [pilot with matched wording](B3_DECISION_MEMO.md) | Evidence that B3 helps beyond word patterns on independent messages |
| C: simpler fusion rules might do as well | Conceded. Maximum severity raises the same alerts. Fusion adds 26 attack rejections on ITE-Bench, and 103 attack and 210 honest ones on v2.5b | [Fusion rules](results/fusion_rules.json) | Team decision: keep Yager, or use the simpler maximum rule |
| A, B, C: urgent honest messages and false alarms | Accept, Caution and Reject are separate. Requests, releases and timeouts are counted | [Receiver timing](results/receiver_timing_9001.json), CARLA table, v2.5b by message type | 18.9% false alerts on v2.5b. About two thirds of them disappear with the bare claim |
| B, C: cooperative perception was untested | Tested on 142 populated messages, with each part switched off in turn | [Collusion study](results/collusion.json) | Small constructed set. Honest agreement still raises alerts |
| B: adaptive evasion, CARLA variation | Common cohort of 89 attacks, ten CARLA seeds with the range for each scenario | `results/adaptive_hardmined.json`, CARLA table | Fusion does not stop an attack that evades B3. Fresh CARLA runs with the active model, on a computer that can run it |
| A, C: real-time feasibility | Conceded at the trace load. One worker stays stable and under 100 ms up to 12 honest messages/s, against 44 to 499/s offered. Batching changes no decision and gains at most 20% capacity | [Load curve](results/load_traces.json), [queue](results/sumo_queue.json) | Faster inference |
| A: presentation and references | Paper compiles without undefined references | [Reproduction guide](REPRODUCE.md) with the command and checkpoint behind each result | Author check of every reference |
| C: established components | The paper now says so and names the contribution: integration with receiver actions, and measured costs. Naveed and Li is discussed | Related work section | Only the public abstract of Naveed and Li was read. Someone with IEEE access must read the paper |
