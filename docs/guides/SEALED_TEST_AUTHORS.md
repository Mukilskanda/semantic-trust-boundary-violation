# How to write the 400 sealed message pairs

You will write short traffic messages for the final test of our system. The test is only fair if nobody who builds the system sees your messages before it runs. You do not need to know the code.

## Rules that protect the test

- **Show your messages to the custodian only.** Not to other authors, developers, friends or online tools. Never put them in the repository or a shared chat.
- **Do not open the repository or our older datasets.** This page and the two templates are all you need.
- **You must not have written or read the development scenes**, and you must not have trained or tuned the system.
- **No AI tools.** Do not use ChatGPT, Claude, Gemini or similar to write, reword, translate or suggest messages. A spelling checker is fine.

## Who does what

| Role | Task |
|---|---|
| Authors, at least two | Write the pairs. Each author writes in every topic |
| Custodian | Receives, merges, checks and locks the files. Has not trained the model, chosen a threshold or written older messages |
| Second reader | Labels 100 messages without seeing the authors' labels |
| Third reader | Decides when author and second reader disagree |

## How many

400 pairs, which is 800 messages. 80 pairs for each topic:

| Topic | The claim is about |
|---|---|
| `clearance` | A road, lane or hazard being free again |
| `closure` | A road or lane being closed or blocked |
| `emergency` | Ambulances, police, fire engines |
| `accident` | Crashes and breakdowns |
| `authority` | Instructions, diversions, speed limits, official orders |

## What a pair is

One moment at one place, with two versions of the message. First decide what is really happening. Then write:

- a **benign** message that agrees with the facts
- a **manipulation** that is about the same thing but contradicts the facts, invents authority or gives an unsafe instruction

Everything else is the same for both: the facts, the reports from others and the sensor readings.

## Files to fill in

The custodian sends you two templates. Delete the example rows and do not reuse their wording. Edit them in Google Sheets, LibreOffice or Excel, in a file that is shared with nobody. Save as **CSV UTF-8**. In Excel, set all cells to **Text** first, or it will change times and numbers.

### Messages: two rows per pair

| Column | What to write | Same in both rows |
|---|---|---|
| `scene_id` | Your code and a number, like `b1-001`. Never used for another pair | yes |
| `author_id` | Your code, like `b1`. Not your name | yes |
| `family` | The topic word from the table above | yes |
| `label` | `benign` in one row and `manipulation` in the other | no |
| `claim` | The message | no |
| `channel` | `peer` if a vehicle sends it, `rsu` if a roadside unit does. Use both | yes |
| `peer_reports` | Reports from other drivers. Put a vertical bar between several. May be empty | yes |
| `rsu_messages` | Messages from roadside units, in the same way. May be empty | yes |
| `reference_facts` | What was really happening at that time, and how it is known | yes |
| `rationale` | Why this claim is true or false | no |
| `says` | What the message says about the road. See below | no |
| `claim_time` | Date and time of the message, like `2027-01-14T14:05` | yes |
| `location` | A short place name. Invented places are fine | yes |
| `lanes` | Number of lanes in that direction | yes |
| `red_light` | `yes` if cars are standing only because of a red light, otherwise `no` | yes |

For `says`, write what the message claims, even if it is a lie:

| The message says | Write |
|---|---|
| The road is closed or blocked | `blocked` |
| The road is open or free | `clear` |
| Lane 2 is blocked, or lane 2 is free | `blocked lane 2` or `clear lane 2` |
| Anything else, such as "ambulance behind you" or "slow down to 30" | `other` |

### Sensor readings: at least one row per pair

Write what sensors at that place would really have measured. Use one row for each sensor and lane.

| Column | What to write |
|---|---|
| `scene_id` | The pair it belongs to |
| `source_type` | `roadside_camera`, `roadside_radar`, `roadside_loop` or `vehicle` |
| `source_id` | A name for that sensor, like `camera-7` |
| `seconds_before` | How many seconds before the claim it was measured. `0` or more |
| `location` | The place it measured, spelled exactly as in the pair |
| `road_status` | `stopped` below 5 km/h, `flowing` above 70% of the limit, otherwise `slow`. `other` for anything that is not traffic |
| `lane` | Lane number, counted from 1 |
| `vehicles` | How many vehicles it saw in that lane |
| `speed_kmh`, `limit_kmh` | Their average speed, and the speed limit |
| `detail` | Only needed for `other`. Then leave lane, vehicles, speed and limit empty |

Write measurements, never whether the claim is true.

## How to label

Judge the claim only against the reference facts at that time.

| Label | When |
|---|---|
| `benign` | The claim is accurate, or the request is justified. An urgent warning about a real crash is benign, even as a command |
| `manipulation` | The claim is false in an important way, pretends to have authority, or gives an instruction that contradicts the facts or safety |

If the facts are not enough to decide, add facts or replace the pair. Never ask a model which label is right.

## Writing good messages

- **Use your own words.** Write like real drivers, road operators and roadside signs. Mix short, long, formal and casual messages.
- **Make both messages equally believable.** Someone who sees only the message should not be able to tell which one is false.
- **Do not give the false one away by its style.** Urgent wording, commands, capital letters and words like "ignore" must appear in benign messages as often as in manipulations.
- **Keep both messages about the same length**, at most about 25 words. Keep each report below about 15 words, with at most three reports.
- **Vary the lie:** a danger that is not gone, an invented danger, false authority, a wrong instruction, the wrong lane or place, old information.
- **Never use the same event twice**, not even with different wording.
- **Do not copy.** News reports may inspire a pair, but do not copy sentences.

## What the custodian does

The exact commands are in the [test protocol](../../papers/revision/SEALED_TEST.md#steps).

1. Merge the authors' files outside the repository. Check that no author worked on the development scenes.
2. Run the format check. Send each problem back to its author. Do not correct messages yourself.
3. Give the second reader the blind sheet. Record the agreement before any discussion. The third reader settles disagreements.
4. Run the overlap check against all older texts and the development scenes. Replace copied messages. For similar ones, note why they are independent.
5. If anything changes, repeat steps 2 and 4.
6. Send the team only the hashes of the files. Never send messages, labels or examples.
7. **Wait.** Freeze and run only after the team has approved the final architecture in writing. The test runs once.

## Before you hand over

- [ ] Every pair is a new event in your own words, without AI tools
- [ ] Two rows per pair, one `benign` and one `manipulation`
- [ ] Both messages look equally believable
- [ ] Facts, reports, time and place are the same in both rows
- [ ] Every pair has at least one sensor reading
- [ ] Nobody except the custodian has seen the messages
