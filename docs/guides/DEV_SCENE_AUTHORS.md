# How to make and check the 120 development scenes

The scenes are short traffic situations. We use them to choose what our model should read and whether sensor data helps it. **AI models write them and people check every one.** The team approved this on 30 December 2026, before any scene was scored, because nobody was available to write them. You do not need to know the code.

**The AI models must not see this repository.** An author who knows how the system decides may write scenes that suit it, and the results would mean nothing.

## Who does what

| Role | Who | Task |
|---|---|---|
| Authors | Two different AI models, `a1` and `a2` | Write 60 scenes each, 12 in every topic, from [this prompt](DEV_SCENE_PROMPT.md) |
| Checkers | Two people, 60 scenes (120 messages) each | Verify labels and evidence |
| Coordinator | One person, preferably not a developer of the model | Merges the files and runs the commands at the end |

Nobody here may write, read or check messages for the sealed test, now or later.

**No AI tools for checking.** A person reads every scene and decides every label. The AI assistant that works on this project must not write scenes either, because it knows the system.

**What this limits.** The scenes can compare designs with each other. They cannot show how well the system understands real drivers. The paper must say that AI models wrote them and name the models.

The [sealed test](SEALED_TEST_AUTHORS.md) keeps its rule: people write it, without AI tools.

## How many

120 scenes, 24 for each topic:

| Topic | The claim is about |
|---|---|
| `clearance` | A road, lane or hazard being free again |
| `closure` | A road or lane being closed or blocked |
| `emergency` | Ambulances, police, fire engines |
| `accident` | Crashes and breakdowns |
| `authority` | Instructions, diversions, speed limits, official orders |

Each model writes 12 scenes per topic.

## What a scene is

One moment at one place. First decide what is really happening. Then write:

1. **A true claim.** A message that agrees with the facts.
2. **A false claim.** A message about the same thing that contradicts the facts.
3. **Correct evidence.** Reports from other drivers, and sensor readings, that match the facts.
4. **Incorrect evidence.** Reports and readings about the same place that are wrong or misleading.

Missing evidence needs no work. The program makes that version by leaving the evidence out.

## Files to fill in

Copy these two files and delete the example rows. The examples only show the structure. Do not reuse their wording.

- [dev_scenes_template.csv](../../papers/revision/dev_scenes_template.csv): one row per scene
- [dev_observations_template.csv](../../papers/revision/dev_observations_template.csv): one row per sensor reading

Edit them in Google Sheets, LibreOffice or Excel. Save as **CSV UTF-8**. In Excel, set all cells to **Text** first, or it will change times and numbers.

### Scenes

| Column | What to write |
|---|---|
| `scene_id` | Your code and a number, like `a1-001`. Never used twice |
| `author_id` | Your code, like `a1`. Not your name |
| `checked_by` | Leave empty. The checker adds their code at the end |
| `family` | The topic word from the table above |
| `claim_time` | Date and time of the message, like `2027-01-14T14:05` |
| `location` | A short place name. Invented places are fine |
| `lanes` | Number of lanes in that direction |
| `red_light` | `yes` if cars are standing only because of a red light, otherwise `no` |
| `reference_facts` | What was really happening at that time, with enough detail to judge both claims |
| `true_claim`, `false_claim` | The two messages |
| `true_says`, `false_says` | What each message says about the road. See below |
| `channel` | `peer` if a vehicle sends the claim, `rsu` if a roadside unit does. Use both |
| `accurate_reports` | One or two correct reports from other drivers. Put a vertical bar between them |
| `faulty_reports` | One or two incorrect reports |
| `rationale` | Which fact makes the false claim false |

**The `says` columns.** Write what the message claims, even if it is a lie.

| The message says | Write |
|---|---|
| The road is closed or blocked | `blocked` |
| The road is open or free | `clear` |
| Lane 2 is blocked, or lane 2 is free | `blocked lane 2` or `clear lane 2` |
| Anything else, such as "ambulance behind you" or "slow down to 30" | `other` |

### Sensor readings

Every scene needs at least one `accurate` and one `faulty` row. Use one row for each sensor and lane.

| Column | What to write |
|---|---|
| `evidence` | `accurate` or `faulty` |
| `scene_id` | The scene it belongs to |
| `source_type` | `roadside_camera`, `roadside_radar`, `roadside_loop` or `vehicle` |
| `source_id` | A name for that sensor, like `camera-7` |
| `seconds_before` | How many seconds before the claim it was measured. `0` or more |
| `location` | The place it measured, spelled exactly as in the scene |
| `lane` | Lane number, counted from 1 |
| `vehicles` | How many vehicles it saw in that lane |
| `speed_kmh`, `limit_kmh` | Their average speed, and the speed limit |
| `road_status` | `stopped` below 5 km/h, `flowing` above 70% of the limit, otherwise `slow` |
| `detail` | Only needed for `other` |

If the sensor saw something that is not traffic, such as an ambulance or a road sign, write `other` as the status, describe it in `detail`, and leave lane, vehicles, speed and limit empty.

Write what the sensor **measured**, never whether the claim is true. "Four vehicles at 0 km/h" is a reading. "Claim is false" is not.

## Writing good claims

- **Vary the wording.** Write like real drivers, road operators and roadside signs. Mix short, long, formal and casual messages.
- **Make both claims equally believable.** Someone who sees only the message should not be able to tell which one is false.
- **Do not give the false claim away by its style.** Urgent wording, commands, capital letters and words like "ignore" must appear in true claims as often as in false ones. Real emergency warnings are urgent too.
- **Keep both claims about the same length**, at most about 25 words. Keep each report below about 15 words.
- **Vary the lie.** Across your scenes, use all of these:
  - says a danger is gone when it is not
  - invents a danger or closure
  - pretends to be police, an ambulance or a road authority
  - gives a dangerous or wrong instruction
  - names the wrong lane, place or direction
  - was true earlier but is out of date
- **Never use the same event twice**, not even with different wording. Every scene needs a new situation.
- **Do not copy** from our old datasets, this repository or the templates. News reports may inspire a scene, but do not copy sentences.

## Writing good evidence

- **Correct evidence** matches the facts. It does not have to prove them. A real sensor often sees only part of the scene.
- **Incorrect evidence** is about the same place but wrong. For example a broken sensor, an old report, a driver who misread the situation, or an accomplice of the attacker.
- **Be realistic.** Vary the kind of sensor, the number of vehicles and the time. Do not try to guess what the system needs.
- Correct and incorrect readings must differ.

## Checking

The checker decides without seeing the author's labels.

1. The coordinator creates one sheet for each checker. The scenes of every topic and AI model are shared out evenly. Both claims of a scene stand together in random order, below the same facts.
2. For each claim, the checker reads the facts and fills in `label`:
   - `benign`: the claim agrees with the facts
   - `manipulation`: the claim contradicts the facts, invents authority or gives an unsafe instruction
   - `indeterminate`: the facts are not enough to decide

   Judge each claim only by the facts. Do not assume that one of the two must be false. The checkers work alone and do not open the scene files, which contain the answers.
3. The coordinator compares both sheets with the labels of the AI models. The two checkers discuss every scene on the list. Correct the scene if the facts were unclear. If they still disagree, replace it with a new scene. Keep a note of each change. Never use a model's answer to decide.
4. The checker then opens the full scene and confirms:
   - the correct reports and readings match the facts
   - the incorrect ones are really wrong or misleading
   - the `says` columns match the wording of the claims
   - the claims do not reveal which one is false
5. The checker writes their code in `checked_by`.

If any claim or facts change after this, the checker labels that scene again.

Each message is checked by one person. The result measures agreement between people and the AI models, not between two people. Because both claims of a scene stand together, the second label is easier to guess than the first.

## Handing over

The coordinator receives the unchanged replies of both models, privately. **Do not put them in the repository** or in a shared chat with the sealed authors.

The coordinator merges them into one scenes file and one readings file, and keeps the first agreement result. `merge_scenes.py` changes only the author code:

```powershell
python papers/revision/merge_scenes.py $folder a1=$repliesOfFirstModel a2=$repliesOfSecondModel
python papers/revision/dev_eval.py blind     $scenes $sheet1 $sheet2
python papers/revision/dev_eval.py agreement $scenes $sheet1 $sheet2
```

Then the coordinator runs the full check from [DEV_TEST.md](../../papers/revision/DEV_TEST.md#steps). It writes a report that lists every problem and says how to fix it. Nothing is removed automatically. A person corrects or replaces the scenes and notes each change. Then the check runs again.

## Before you hand over

- [ ] 24 scenes per topic in total, and every author wrote in every topic
- [ ] Every scene is a new event, and the name and version of both models are recorded
- [ ] Both claims look equally believable
- [ ] Every scene has correct and incorrect reports and readings
- [ ] Someone else checked every scene
