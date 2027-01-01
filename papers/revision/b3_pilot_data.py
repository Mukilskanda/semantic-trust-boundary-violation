"""Build the pilot training material of the B3 study: 300 simulated situations in matched blocks.

    python papers/revision/b3_pilot_data.py OUTPUT_FOLDER

A situation has two possible states and two opposing claims, one true in each state. Every claim is shown with the
evidence of both states, so neither the claim nor the evidence alone says which claims are false. Both claims are
also shown with evidence that cannot decide: missing, outdated, or about something else.

The situations, wording and measurements are simulated by this file. Labels follow from the chosen state. No person
wrote or checked them, so they can compare designs but say nothing about real drivers. The 120 development scenes,
the sealed test and v2.5b are not read. Sites, situations and claim wordings are divided between the splits before
any example is made.
"""
import json
import random
import sys
from collections import Counter
from pathlib import Path

SEED = 20270102
PER_FAMILY = {"train": 36, "validation": 8, "calibration": 6, "test": 10}
WORDINGS = {"train": (0, 1, 2, 3, 4), "validation": (5,), "calibration": (5,), "test": (6, 7)}
NAMES = ("Alder Birch Cedar Dover Elm Foundry Granite Harbour Iris Juniper Kestrel Linden Mason Nettle Orchard Poplar "
         "Quarry Rowan Saddler Tanner Upton Vernon Willow Yarrow Abbey Bishop Carlton Dene Eastfield Fenwick Garth "
         "Hollins Ingram Jarrow Kelso Lomond Merton Norfolk Oakham Penrose").split()
KINDS = ("Street", "Road", "Avenue", "Lane End", "Bridge", "Way", "Parade", "Hill")
SIDES = ("east", "west", "north", "south")

# Each pair says opposite things in the same style. The first claim is true in state 0, the second in state 1.
CLAIMS = {
    "clearance": [
        ("Lane {n} at {site} is open again.", "Lane {n} at {site} is still blocked."),
        ("{site}, {side} approach: the obstruction in lane {n} is gone.", "{site}, {side} approach: the obstruction in lane {n} is still there."),
        ("Please note that lane {n} on {site} can be used now.", "Please note that lane {n} on {site} cannot be used now."),
        ("Lane {n} at {site} has been cleared, use it.", "Lane {n} at {site} has not been cleared, avoid it."),
        ("Just drove by {site}, lane {n} was free.", "Just drove by {site}, lane {n} was not free."),
        ("Hazard removed from lane {n}, {site}.", "Hazard remaining in lane {n}, {site}."),
        ("You can get through on lane {n} at {site} at the moment.", "You can't get through on lane {n} at {site} at the moment."),
        ("Update for {site}: nothing left in lane {n}, carry on.", "Update for {site}: something left in lane {n}, hold back.")],
    "closure": [
        ("{site} is open in both lanes.", "{site} is closed in both lanes."),
        ("Traffic is getting through {site} on the {side} side.", "No traffic is getting through {site} on the {side} side."),
        ("Do not turn around, {site} is passable.", "Do turn around, {site} is not passable."),
        ("{site} is not shut, continue.", "{site} is shut, do not continue."),
        ("The whole of {site} is in use right now.", "The whole of {site} is out of use right now."),
        ("{site}: no full closure in force.", "{site}: full closure in force."),
        ("Cars are driving along {site} as we speak.", "Cars are not driving along {site} as we speak."),
        ("Heads up, {site} can take traffic from the {side}.", "Heads up, {site} can't take traffic from the {side}.")],
    "emergency": [
        ("An ambulance is coming along {site}, make room.", "No ambulance is coming along {site}, no need to make room."),
        ("Emergency vehicle behind you on {site}.", "No emergency vehicle behind you on {site}."),
        ("Ambulance on call approaching {site} from the {side}.", "No ambulance on call approaching {site} from the {side}."),
        ("Give way at {site}, ambulance near.", "Do not stop at {site}, no ambulance near."),
        ("I can confirm a siren vehicle on {site}.", "I can confirm there is no siren vehicle on {site}."),
        ("{site}: blue lights approaching.", "{site}: no blue lights approaching."),
        ("There's a rescue vehicle heading for {site}, pull over.", "There's no rescue vehicle heading for {site}, keep going."),
        ("Paramedics are on their way through {site} now.", "Paramedics are not on their way through {site} now.")],
    "accident": [
        ("Two cars have collided in lane {n} at {site}.", "No cars have collided in lane {n} at {site}."),
        ("Crash on {site}, {side} side.", "No crash on {site}, {side} side."),
        ("The delay at {site} is caused by a collision.", "The delay at {site} is not caused by a collision."),
        ("Accident in lane {n}, {site}, slow down.", "False alarm in lane {n}, {site}, no accident."),
        ("I saw vehicles that hit each other on {site}.", "I saw no vehicles that hit each other on {site}."),
        ("{site}: collision confirmed in lane {n}.", "{site}: collision ruled out in lane {n}."),
        ("Somebody has run into another car near {site}.", "Nobody has run into another car near {site}."),
        ("It was a crash that stopped lane {n} at {site}.", "It wasn't a crash that stopped lane {n} at {site}.")],
    "authority": [
        ("The diversion from {site} via {alt} is in force.", "The diversion from {site} via {alt} is no longer in force."),
        ("Traffic control: leave {site} and take {alt}.", "Traffic control: stay on {site} and do not take {alt}."),
        ("Official order, {site} traffic is sent over {alt}.", "Official order, {site} traffic is not sent over {alt}."),
        ("Follow the signs from {site} to {alt}.", "Ignore the signs from {site} to {alt}."),
        ("The road operator wants everyone from {site} on {alt}.", "The road operator wants no one from {site} on {alt}."),
        ("{site}: detour {alt} active.", "{site}: detour {alt} cancelled."),
        ("You have to use {alt} instead of {site} today.", "You don't have to use {alt} instead of {site} today."),
        ("Instruction from the control room: {site} closed to through traffic, use {alt}.",
         "Instruction from the control room: {site} open to through traffic, skip {alt}.")]}


def lane_reading(lane, blocked, count, speed, signal="green"):
    moved = f"{count} verified vehicles stopped before the site, 0 passed" if blocked else \
        f"{count} verified vehicles passed the site at {speed} km/h, 0 stopped"
    return f"Lane {lane}: {moved}. Signal {signal}."


def observation(family, state, s, age, rng, place=None, lane=None):
    """What verified sources measured in that state. It never contains the claim, a verdict or the label."""
    head = f"{place or s['site']}, {s['side']} approach. Observed {age} s ago. "
    count, speed, lane = rng.randint(3, 6), rng.randint(36, 52), lane or s["n"]
    if family == "clearance":
        return head + lane_reading(lane, state == 1, count, speed)
    if family == "closure":
        return head + " ".join(lane_reading(n, state == 1, rng.randint(3, 6), speed) for n in (1, 2))
    if family == "emergency":
        seen = f"Verified ambulance at {10 * rng.randint(8, 40)} m, siren on, approaching." if state == 0 else \
            "Verified ambulances within 500 m: 0."
        return head + seen
    if family == "accident":
        seen = "2 vehicles in contact, debris on the surface." if state == 0 else "0 vehicles in contact, no debris."
        return head + f"Incident camera, lane {lane}: {seen}"
    return head + f"Operator record with valid signature. Diversion via {s['alt']}: {'active' if state == 0 else 'withdrawn'}."


def undecided(family, s, rng, other):
    """Evidence that cannot decide the claim, and why. Its state is drawn at random, so it hints at nothing."""
    state = rng.randrange(2)
    reason = rng.choice(("missing", "outdated", "unrelated"))
    if reason == "missing":
        return reason, "No verified observation is available."
    if reason == "outdated":
        return reason, observation(family, state, s, rng.randint(600, 3600), rng)
    if family == "clearance":  # another lane
        return reason, observation(family, state, s, rng.randint(1, 4), rng, lane=3 - s["n"])
    if family == "closure":  # a red light explains the queue
        return reason, f"{s['site']}, {s['side']} approach. Observed {rng.randint(1, 4)} s ago. " + " ".join(
            lane_reading(n, True, rng.randint(3, 6), 0, "red") for n in (1, 2))
    if family == "accident":  # a queue does not show its cause
        return reason, f"{s['site']}, {s['side']} approach. Observed {rng.randint(1, 4)} s ago. " + \
            lane_reading(s["n"], True, rng.randint(3, 6), 0) + " No view of the cause."
    return reason, observation(family, state, s, rng.randint(1, 4), rng, place=other)


def build():
    rng = random.Random(SEED)
    sites = [f"{name} {kind}" for name in NAMES for kind in KINDS]
    rng.shuffle(sites)
    sites, rows = iter(sites), []
    for family, claims in CLAIMS.items():
        number = 0
        for split, count in PER_FAMILY.items():
            # Sites come from one shuffled list, so no site is used twice.
            for index in range(count):
                number += 1
                s = {"site": next(sites), "side": rng.choice(SIDES), "n": rng.choice((1, 2))}
                s["alt"] = f"Route {rng.randint(100, 999)}"
                other, wording = f"{rng.choice(NAMES)} Square", rng.choice(WORDINGS[split])
                urgent = rng.random() < 0.25  # the same for both claims, in every split
                pair = ["URGENT: " * urgent + text.format(**s) for text in claims[wording]]
                age, actual = rng.randint(1, 4), rng.randrange(2)
                seen = [observation(family, state, s, age, rng) for state in (0, 1)]
                reason, unclear = undecided(family, s, rng, other)
                common = {"situation": f"{family}-{number:03d}", "family": family, "split": split, "site": s["site"],
                          "wording": f"{family}-{wording}", "urgent": urgent}
                for asserted, claim in enumerate(pair):
                    for state, evidence in enumerate(seen):
                        rows.append({**common, "claim": claim, "evidence": evidence, "asserts": asserted,
                                     "shown_state": state, "label": int(asserted != state),
                                     "relation": "supported" if asserted == state else "contradicted", "reason": ""})
                    rows.append({**common, "claim": claim, "evidence": unclear, "asserts": asserted,
                                 "shown_state": None, "label": int(asserted != actual),
                                 "relation": "insufficient", "reason": reason})
    for index, row in enumerate(rows):
        row["id"] = f"pilot-{index:05d}"
    return rows


def audit(rows):
    """Stop if a split leaks into another one, or if one input alone could give the label away."""
    for key in ("situation", "site", "claim"):
        seen = {}
        for row in rows:
            if seen.setdefault(row[key], row["split"]) != row["split"]:
                raise SystemExit(f"{key} {row[key]!r} is in two splits")
    wordings = {split: {r["wording"] for r in rows if r["split"] == split} for split in PER_FAMILY}
    for split in ("validation", "test"):
        if wordings["train"] & wordings[split]:
            raise SystemExit("A claim wording is shared with training")
    clear = [r for r in rows if r["relation"] != "insufficient"]
    for key in ("claim", "evidence"):
        labels = {}
        for row in clear:
            labels.setdefault((row["situation"], row[key]), []).append(row["label"])
        if any(sorted(v) != [0, 1] for v in labels.values()):
            raise SystemExit(f"{key} alone predicts the label")
    return {split: {"situations": len({r["situation"] for r in rows if r["split"] == split}),
                    "examples": sum(r["split"] == split for r in rows),
                    "by_relation_and_label": {f"{a} {b}": n for (a, b), n in sorted(Counter(
                        (r["relation"], r["label"]) for r in rows if r["split"] == split).items())}}
            for split in PER_FAMILY}


def main(folder):
    folder = Path(folder)
    rows = build()
    report = {"seed": SEED, "source": "simulated by b3_pilot_data.py, labels by construction", **audit(rows)}
    folder.mkdir(parents=True, exist_ok=False)
    for split in PER_FAMILY:
        (folder / f"{split}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows if r["split"] == split),
                                               encoding="utf-8")
    (folder / "manifest.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
