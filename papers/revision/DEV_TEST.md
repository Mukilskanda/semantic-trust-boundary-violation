# Development experiments before the sealed test

Two questions. What should B3 read? Does a separate evidence check improve the system? The tool is [dev_eval.py](dev_eval.py). It does not change B3, its settings or the pipeline. The rules below were fixed on 30 December 2026, before any development scene was written.

## Scenes

120 scenes, 24 for each family of the sealed test. Two AI models that have not seen this project write 60 each from [a fixed prompt](../../docs/guides/DEV_SCENE_PROMPT.md). People check every scene by following [DEV_SCENE_AUTHORS.md](../../docs/guides/DEV_SCENE_AUTHORS.md), and they must not write or read sealed messages. The scenes can compare designs, but cannot show how well the system understands real drivers. Keep the files outside the repository until both runs are finished.

The format is fixed in [dev_schema.json](dev_schema.json), which the code reads. There are two CSV files in UTF-8. The templates hold three examples that show the structure. They are not data, and the check refuses them.

**Scenes**, one row each, like [dev_scenes_template.csv](dev_scenes_template.csv):

| Column | Content |
|---|---|
| `scene_id` | Unique name |
| `author_id`, `checked_by` | Codes of the author and of the person who verified the scene. Never the same person |
| `family` | `clearance`, `closure`, `emergency`, `accident` or `authority` |
| `claim_time` | Local time of the claim, like `2027-01-14T14:05` |
| `location`, `lanes` | Place, and number of lanes in that direction |
| `red_light` | `yes` if a red light explains stopped traffic |
| `reference_facts` | What was really happening. The labels are judged against this with the rubric in [SEALED_TEST.md](SEALED_TEST.md) |
| `true_claim`, `false_claim` | The two V2X messages. The column is the ground truth: `true_claim` is benign and `false_claim` is manipulation |
| `true_says`, `false_says` | What the claim asserts: `blocked`, `clear`, `blocked lane 2`, `clear lane 2` or `other`. Never whether it is true |
| `channel` | `peer` for another vehicle, `rsu` for a roadside unit |
| `accurate_reports`, `faulty_reports` | Correct and incorrect free-text reports from other vehicles, separated by `\|` |
| `rationale` | Which fact makes the false claim false |

**Sensor readings**, one row each, like [dev_observations_template.csv](dev_observations_template.csv):

| Column | Content |
|---|---|
| `evidence` | `accurate` or `faulty`. It selects the condition and is never shown to a method |
| `scene_id` | The scene |
| `source_type`, `source_id` | `roadside_camera`, `roadside_radar`, `roadside_loop` or `vehicle`, and its name |
| `seconds_before` | Seconds between the reading and `claim_time` |
| `location`, `lane` | Place and lane that were measured. Lanes are counted from 1 |
| `vehicles`, `speed_kmh`, `limit_kmh` | Movement in that lane |
| `road_status` | `stopped` below 5 km/h, `flowing` above 70% of the limit, otherwise `slow`. `other` for anything that is not traffic |
| `detail` | What was seen, required for `other` |

Each scene gives six messages: both claims with accurate, missing and faulty evidence. Missing evidence needs no rows, because the runner leaves the reports and readings out. A fixed seed assigns 40 whole scenes to exploration and 80 to confirmation, balanced by family, so all six messages of a scene stay together.

| Experiment | Columns it uses |
|---|---|
| Scene report (today) | Claim, `channel` and reports, inside a fixed vehicle message |
| Bare claim | Claim |
| Claim and reports | Claim and reports |
| Separate evidence check | `true_says` or `false_says` or the claim's words, `location`, `lanes`, `red_light` and all sensor columns |

`author_id`, `checked_by`, `claim_time`, `reference_facts`, `rationale` and `detail` are for people. No method sees them.

## Question 1: B3's input

The three inputs use the same weights, temperature 3.18, word-swap variants and 0.5 threshold. The runner stops if this is not so.

| Input | Text |
|---|---|
| Scene report (today) | Telemetry, sensor states, claim and reports in three templates |
| Bare claim | The claim |
| Claim and reports | The claim and reports joined by spaces |

Exploration picks one alternative: the better F1 among those with fewer false alarms than today's input. That choice is not a result. Confirmation tests only that one, on scenes that exploration did not use. All three are always reported. If it fails, today's input stays, and the other alternative is not tried on the same scenes.

## Question 2: separate evidence

The check is `check_claim` in [claim_check.py](../../cp/claim_check.py), unchanged. It uses the input chosen by question 1. The runner compares:

| Design | Evidence reaches the decision |
|---|---|
| Scene report (today) | Free-text reports, mixed into B3's input |
| Scene report and readings | The same, plus the sensor counts as a sentence in front, in the pipeline's existing wording |
| Selected input | Only what that input contains |
| Selected input and check | Beside B3, through the check |

The second design matters because today's B3 never sees the sensor readings. If the check only beats designs without them, it may win because of extra data and not because it is separate. B3 was not trained with that sentence, so a weak result for this design does not prove that mixing is worse.

Each design is decided in two ways. **Maximum severity** takes the more severe of upstream and B3, and a contradiction raises the decision to at least Caution, as in the engine. **Yager** fuses upstream, B3 and the check, which gets an untuned mass of 0.75. The pass rules use maximum severity. Yager is only reported.

The claim is read in two ways. **From text** uses the extractor in `cp/claim_check.py` (see [the change of 2 January 2027](#change-of-the-claim-reader)) and is what the system can do today. **From coded meaning** uses the author's `says` column. It shows what the check could do with a perfect reader. If only this version passes, a claim reader is needed first and nothing is adopted yet.

Also reported without a rule: observations made 10 seconds older, and evidence that may also cancel a B3 alert.

## Pass rules

**Frozen on 30 December 2026, before any development scene was scored.** They must not change after results are seen. The [timeline](#agreed-decisions) shows what existed at that time.

An alert is a decision of Caution or Reject. Differences are always new minus old, in percentage points, on the same messages. "New" and "old" are named in the table. The counts are for the 80 confirmation scenes.

| Rule | New minus old | Counted over | Passes if |
|---|---|---|---|
| 1a. Fewer false alarms | Chosen input minus scene report | 160 true claims, with accurate and with missing evidence | The whole 95% interval is below 0 |
| 1b. Recall loss at most 5 points | Chosen input minus scene report | 160 false claims, with accurate and with missing evidence | The whole 95% interval is at or above -5 |
| 2a. At least 20 points more false claims caught | With check minus without, same input | False claims with accurate evidence whose `false_says` is not `other` | The measured difference is at least 20 and its 95% interval is above 0 |
| 2b. At most 2 points more false alarms | With check minus without, same input | 80 true claims with accurate evidence | The measured difference is at most 2 |
| 2c. No effect without evidence | With check minus without, same input | 160 messages with missing evidence | No decision changes |
| 2d. At most 2 points more false alarms from faulty readings | With check, faulty readings added to the accurate ones, minus with check and accurate readings only. B3's input unchanged | The same 80 true claims | The measured difference is at most 2 |

The input changes only if 1a and 1b hold. The check is adopted only if 2a, 2b, 2c and 2d hold.

| Measure | Definition |
|---|---|
| Recall | Detected false claims / all false claims |
| False positive rate | Flagged true claims / all true claims |
| Precision | Detected false claims / all alerts. Undefined without alerts |
| Accuracy | Correct decisions / all messages. Half of the messages are attacks by design |
| F1 | Harmonic mean of precision and recall |
| AUROC | B3's probability only, before upstream and evidence |

Faulty evidence enters only rule 2d. All measures are reported separately for accurate, missing and faulty evidence, with 95% intervals and the counts behind them.

Faulty reports can also mislead B3. Rule 2d keeps B3's input fixed, so it counts only what the readings cause. The combined effect is in the results for faulty evidence. A second result shows what happens if the faulty readings replace the accurate ones. It has no pass rule. A faulty reading counts as another sensor, even if its name is the same.

The check can only add alerts. With faulty readings it can therefore lose its gain, but the system cannot catch fewer false claims than without the check.

## Agreed decisions

| | Question | Decision |
|---|---|---|
| A | Does the 5-point recall limit apply to the interval or to the measured loss? | The whole 95% interval |
| B | What if B3 already catches most checkable false claims? | Rule 2a stays, and the check fails. If B3 misses fewer than 20% of them, the runner sets `no_measurable_room`, and we report that no improvement could be measured |
| C | Which false claims count for the 20 points? | Only those about road or lane availability |
| D | Is one extra false alarm acceptable? | One of 80 is, two are not |
| E | Is there a limit for faulty readings? | Yes, 2 points, when faulty readings appear beside accurate ones. See rule 2d |

**What was known when 2d was chosen.** The check ignores sensors that disagree, and believes recent sensors that agree. In the practice run with invented readings, it added no false alarm when faulty readings appeared beside accurate ones. When they replaced them, false alarms rose by 45 to 60 points with the claim's coded meaning. So the unchanged check will probably pass 2d, and passing shows only that it tolerates a faulty sensor while correct ones are present. The paper must report both results.

| Time on 30 December 2026 | Event |
|---|---|
| 18:30 | The first AI batch was saved on the project computer, outside the repository |
| 18:32 | Decisions A to E committed. Rule 2d used only the replaced readings. The option to use both was proposed at the same time, from the practice run |
| 18:38 | Four batches of one model and the file of the other had been saved. The team chose to use both readings for 2d |

The scenes had not been opened by the assistant that maintains the runner, and nothing had been scored. Whether a team member had read them is not recorded.

## What the existing check can judge

| Claim | Judged? |
|---|---|
| Road or lane blocked, closed, clear or reopened | Yes, from traffic motion |
| Accident | Only whether traffic is stopped, not the cause |
| Emergency vehicle, authority, route or speed instruction | No |
| One vehicle moving or stationary | By [motion_claim.py](../../cp/motion_claim.py), for two fixed sentences. Not part of this experiment |

It also needs the wording to match. `python papers/revision/dev_eval.py coverage` counts the messages it can read: 27 of 10,098 in v2.5b, 26 of 3,300 in ITE-Bench, and none of the 117 external and 55 probe texts. The reader before 2 January 2027 read 483, 145, 1 and 0, almost all of them wrongly.

| Evidence | Result |
|---|---|
| None, older than 5 seconds, another place or lane, or fewer than 3 vehicles in a lane | UNKNOWN, no effect on the decision |
| Slow traffic, sensors that disagree, or a red light | UNKNOWN |
| A blocked road without a lane | Needs 3 vehicles in every lane |
| Two sensors that agree about a lane | Counted as the same vehicles |
| A wrong sensor that is recent and consistent | **Believed.** The check cannot detect this |

The check requires authenticated tracks matched to verified vehicles. The experiment assumes this and does not test it.

## Change of the claim reader

On 2 January 2027 the reader `extract_claim` was replaced, before any development scene was opened or scored. The scenes were not used. The check itself, the pass rules, the split of 40 and 80 scenes and the coded meaning did not change. Details and the old results are in [CLAIM_READER_FIX.md](CLAIM_READER_FIX.md). It was made stricter once more on the same day, also before any scene was scored. The reader must not change again after the first scene has been scored.

## Statistics

Intervals are 95% percentile intervals from 5,000 resamples of whole scenes. Simulations with 80 scenes, counting each scene once, give the chance of passing:

| True effect | Chance |
|---|---:|
| False alarms fall 13 points | 83 to 99% |
| False alarms fall 8 points | 55% |
| No recall loss, 0 to 4% of scenes disagree | 100 to 66% |
| Recall falls 2 points | 29 to 53% |
| Evidence catches 30 points more, of 32 to 48 claims | 87 to 93% |
| Evidence catches exactly 20 points more | 46 to 57% |
| Check adds 1 point of false alarms | 81% |
| Check adds 2 points of false alarms | 52% |

A failed rule can therefore mean too little data. It still means no change.

## Steps

The computer needs `scikit-learn`, `scipy` and `sentence-transformers` besides `requirements.txt`, the hard-mined B3 weights, the cached MiniLM model, and the training files from `STBV_Research_Assets`. The tool finds that folder in the repository root, or the files restored to their usual places. Commit all changes first. `$work` is a folder outside the repository.

```powershell
$tool = "papers/revision/dev_eval.py"
python $tool blind     $scenes $work/checker_1.csv $work/checker_2.csv   # before the scenes are verified
python $tool agreement $scenes $work/checker_1.csv $work/checker_2.csv
python $tool check     $scenes $observations $work/check
python $tool explore   $scenes $observations $work/check $work/explore --reviewed CODE
python $tool confirm   $scenes $observations $work/check $work/confirm $work/explore --reviewed CODE
```

**`check`** runs every check and writes `validation.md` and `validation.json`. It never changes or removes a scene.

| Must be fixed | A person must confirm |
|---|---|
| Missing, extra or invalid cells, wrong dates | Text similar to known data: character 5-gram Jaccard at least 0.80 or MiniLM cosine at least 0.95 |
| Repeated scene IDs, claims or facts | Text similar to a scene in the other part, with the same limits |
| Scenes without readings, readings without a scene | The same report in several scenes |
| Speed that does not match the road status, a lane that does not exist, two readings by one sensor at one moment | Stopped and flowing readings of one lane, a reading from another place, more than 60 seconds old, or above 250 km/h |
| Text that B3 would cut off | A family written by one author only |
| Exact text from the 36 known training and evaluation files | |
| Not 24 scenes in each family, fewer than two authors, self-checked scenes, template examples | |

A check that could not run is listed under "Not checked", and the set is then not ready. The report deliberately does not say whether the readings support or contradict a claim. Choosing scenes by that would favour the evidence check.

**`explore` and `confirm`** each write a new folder:

| File | Content |
|---|---|
| `config.json` | Command, commit, hashes of data and weights, B3 settings, limits, seed and package versions |
| `run.log` | Times, model and result, or the error if it stopped |
| `summary.json` | Every measure, interval, count and comparison, and the pass rules in `confirm` |
| `predictions.csv` | B3 probabilities, verdicts and decisions for each message |

They refuse a report that is not ready or was made for other files. If a person had to confirm something, `--reviewed` records the code of who did. They also refuse changed files or code between the two runs, and an existing output folder. `confirm` works once for each check folder, because the 80 scenes must not be used for tuning. Add `--trial` to practise on old data.

## After confirmation

Record both runs in [PROGRESS_LOG.md](PROGRESS_LOG.md), whatever the outcome. Then test the selected design in a separate copy on ITE-Bench, the recorded CARLA windows, the SUMO receiver, the adaptive attack and the 172 outside texts. Stop if it relaxes an upstream decision, forwards a SUMO attack or significantly raises adaptive evasion. The team approves any change before the pipeline is edited and before the sealed test is frozen.

These scenes use one normal vehicle message, so they test B3 and the evidence check. They cannot show a benefit from B1 or MBD.
