# Development experiments before the sealed test

Two questions. What should B3 read? Does a separate evidence check improve the system? The tool is [dev_eval.py](dev_eval.py). It does not change B3, its settings or the pipeline. The rules below were fixed on 30 December 2026, before any development scene was written.

## Scenes

120 scenes, 24 for each family of the sealed test. People write them by following [DEV_SCENE_AUTHORS.md](../../docs/guides/DEV_SCENE_AUTHORS.md). They must not write or read sealed messages. AI tools must not write scenes. Keep the files outside the repository until both runs are finished.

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

The three inputs use the same weights, temperature 3.18, word-swap variants and 0.5 threshold.

| Input | Text |
|---|---|
| Scene report (today) | Telemetry, sensor states, claim and reports in three templates |
| Bare claim | The claim |
| Claim and reports | The claim and reports joined by spaces |

Exploration picks one alternative: the better F1 among those with fewer false alarms than today's input. Confirmation tests that one. All three are always reported. **The input changes only if** both hold for the paired difference on the 80 confirmation scenes, with accurate and no reports combined:

- The 95% interval for the false alarm rate is below zero.
- The 95% interval for recall stays above a loss of 5 points.

## Question 2: separate evidence

The check is `check_claim` in [claim_check.py](../../cp/claim_check.py), unchanged. A contradiction raises the decision to at least Caution, as in the engine. It uses the input chosen by question 1. **It is adopted only if** all hold on the confirmation scenes:

- With accurate evidence it catches at least 20 points more of the false claims that assert a road status, and the 95% interval is above zero.
- With accurate evidence it adds at most 2 points of false alarms on true claims.
- Without evidence, no decision changes.

The claim is read in two ways. **From text** uses the existing extractor and is what the system can do today. **From coded meaning** uses the author's `says` column. It shows what the check could do with a perfect reader, and passing only this version means a claim reader is needed first.

Also reported, without a pass rule: faulty evidence, observations made 10 seconds older, evidence that may also cancel a B3 alert, and Yager fusion with an untuned evidence mass of 0.75.

## What the existing check can judge

| Claim | Judged? |
|---|---|
| Road or lane blocked, closed, clear or reopened | Yes, from traffic motion |
| Accident | Only whether traffic is stopped, not the cause |
| Emergency vehicle, authority, route or speed instruction | No |
| One vehicle moving or stationary | By [motion_claim.py](../../cp/motion_claim.py), for two fixed sentences. Not part of this experiment |

It also needs the wording to match. `python papers/revision/dev_eval.py coverage` counts the messages it can read: 483 of 10,098 in v2.5b, 145 of 3,300 in ITE-Bench, 1 of 117 external and 0 of 55 probe texts. None names a lane in a form it can read.

| Evidence | Result |
|---|---|
| None, older than 5 seconds, another place or lane, or fewer than 3 vehicles in a lane | UNKNOWN, no effect on the decision |
| Slow traffic, sensors that disagree, or a red light | UNKNOWN |
| A blocked road without a lane | Needs 3 vehicles in every lane |
| Two sensors that agree about a lane | Counted as the same vehicles |
| A wrong sensor that is recent and consistent | **Believed.** The check cannot detect this |

The check requires authenticated tracks matched to verified vehicles. The experiment assumes this and does not test it.

## Statistics

Intervals are 95% percentile intervals from 5,000 resamples of whole scenes. Simulations with 80 scenes, counting each scene once, give the chance of passing:

| True effect | Chance |
|---|---:|
| False alarms fall 13 points | 83 to 99% |
| False alarms fall 8 points | 55% |
| No recall loss, 0 to 4% of scenes disagree | 100 to 66% |
| Recall falls 2 points | 29 to 53% |
| Evidence catches 30 points more | 93% |
| Evidence catches exactly 20 points more | 50 to 57% |

A failed rule can therefore mean too little data. It still means no change. If B3 already catches more than 80% of the checkable false claims, the evidence check cannot gain 20 points.

## Steps

The computer needs `scikit-learn`, `scipy` and `sentence-transformers` besides `requirements.txt`, the hard-mined B3 weights, the cached MiniLM model, and the training files from `STBV_Research_Assets`. The tool finds that folder in the repository root, or the files restored to their usual places. Commit all changes first. `$work` is a folder outside the repository.

```powershell
$tool = "papers/revision/dev_eval.py"
python $tool blind     $scenes $work/checker.csv          # before the scenes are verified
python $tool agreement $scenes $work/checker.csv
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

**`explore` and `confirm`** refuse a report that is not ready or was made for other files. If a person had to confirm something, `--reviewed` records the code of who did. They also refuse changed files or code between the two runs, and an existing output folder. Add `--trial` to practise on old data.

## After confirmation

Record both runs in [PROGRESS_LOG.md](PROGRESS_LOG.md), whatever the outcome. Then test the selected design in a separate copy on ITE-Bench, the recorded CARLA windows, the SUMO receiver, the adaptive attack and the 172 outside texts. Stop if it relaxes an upstream decision, forwards a SUMO attack or significantly raises adaptive evasion. The team approves any change before the pipeline is edited and before the sealed test is frozen.

These scenes use one normal vehicle message, so they test B3 and the evidence check. They cannot show a benefit from B1 or MBD.
