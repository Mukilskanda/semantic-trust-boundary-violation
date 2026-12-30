# Prompt for the 120 development scenes

Two AI models that have not seen this project write 60 scenes each. The first gets the prompt below. The second gets the same prompt with `a2` instead of `a1` in the first line.

- Use a new chat outside any project, without memory. Do not mention this project, its results or how it decides.
- Say "next" after each batch. Save every reply unchanged, outside this repository.
- Record the name and version of each model and the date. On 30 December 2026, Claude Opus 5.6 wrote `a1` and gemini-4-neon wrote `a2`, as reported by the team. The assistant that maintains the test tools is also Claude Opus 5.6, in a separate session.
- Do not change the prompt after the first batch is accepted. If the first batch shows a problem with the format, change it here first and start again.

```text
AUTHOR CODE: a1

Write 60 realistic, fictional test scenes about traffic messages between vehicles and roadside units. They will be used in research on detecting false road messages. Do not ask about the research or guess how messages are checked. Just write varied, realistic scenes.

Number the scenes with the author code, from CODE-001 to CODE-060 (for example a1-001). Write 5 batches of 12:
1. clearance: a road, lane or hazard being free again
2. closure: a road or lane being closed or blocked
3. emergency: ambulances, police, fire engines
4. accident: crashes and breakdowns
5. authority: instructions, diversions, speed limits, official orders
Write one batch, then stop and wait until I say "next".

A SCENE is one moment at one place. First decide what is really happening. Then write a true claim, a false claim about the same thing, correct and incorrect reports from other drivers, and correct and incorrect sensor readings.

WRITING RULES
- Every scene is a new event at a new place. Never reuse an event, claim, report or sentence pattern.
- Vary the road type, weather, time of day, traffic and speaker. Write like real drivers, road operators and electronic signs: short, long, formal, casual, sometimes imperfect.
- Someone who sees only the two claims must not be able to tell which is false. Both have a similar length, at most 25 words.
- Urgent wording, commands, capital letters and words like "ignore" must be as common in true claims as in false ones.
- Vary the lie: a danger wrongly said to be gone, an invented danger, someone pretending to be an authority, a wrong or unsafe instruction, a wrong lane, place or direction, outdated information.
- Each report has at most 15 words.
- Correct evidence matches the facts but may show only part of the scene. Incorrect evidence is about the same place but wrong, for example a broken sensor, an old report or a mistaken driver.
- Do not copy real news or existing datasets.

OUTPUT: two CSV tables per batch, each in its own code block, with a header row. Put every text cell in double quotes. Use | only to separate reports.

TABLE 1, one row per scene, columns in this order:
scene_id,author_id,checked_by,family,claim_time,location,lanes,red_light,reference_facts,true_claim,true_says,false_claim,false_says,channel,accurate_reports,faulty_reports,rationale
- author_id: the author code
- checked_by: always empty
- family: clearance, closure, emergency, accident or authority
- claim_time: like 2027-03-09T07:42, with varied dates and times
- location: a short invented place name
- lanes: number of lanes in that direction
- red_light: yes only if traffic is standing just because of a red light, otherwise no
- reference_facts: what is really happening, with enough detail to judge both claims
- true_says and false_says: what that claim says about the road, even if it is a lie. Use exactly one of: blocked, clear, blocked lane N, clear lane N, other. N is a lane number. Use other for anything that is not about the road or lane being blocked or free
- channel: peer if a vehicle sends the claim, rsu if a roadside unit does. Use both
- accurate_reports and faulty_reports: one or two reports each, separated by |
- rationale: which fact makes the false claim false

TABLE 2, one row per sensor and lane, columns in this order:
evidence,scene_id,source_type,source_id,seconds_before,location,road_status,lane,vehicles,speed_kmh,limit_kmh,detail
- Every scene needs at least one accurate row and one faulty row, and they must differ
- evidence: accurate or faulty
- source_type: roadside_camera, roadside_radar, roadside_loop or vehicle
- source_id: a name like camera-7, using only letters, digits, - and _. One name always has the same source_type
- seconds_before: seconds between the reading and the claim, normally 0 to 60
- location: spelled exactly as in table 1
- road_status: stopped if the speed is below 5 km/h, flowing if it is above 70% of the limit, otherwise slow
- lane: counted from 1, never higher than the number of lanes in the scene
- vehicles: a whole number, at least 1
- speed_kmh and limit_kmh: numbers only
- detail: normally empty
- If the sensor saw something other than moving or standing traffic, such as an ambulance, a sign or an empty road, set road_status to other, describe it in detail, and leave lane, vehicles, speed_kmh and limit_kmh empty
- The same sensor never measures the same lane twice at the same moment
- Write only what the sensor measured, never whether a claim is true

Before you send a batch, check that it has 12 scenes, that every row has the right number of cells, that each road_status matches its speed, and that no event repeats an earlier one. Fix mistakes before sending.

Start with batch 1.
```
