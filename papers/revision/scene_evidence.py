"""Structured scene observations, and the existing road-status check applied to them."""
import csv
import json
import re
from collections import Counter, defaultdict
from dataclasses import fields
from datetime import datetime
from pathlib import Path

from cp.claim_check import (Location, PeerState, RoadsideObservation, check_claim, extract_claim,
                            roadside_context)

SCENE, OBSERVATION = (json.loads(Path(__file__).with_name("dev_schema.json").read_text(encoding="utf-8"))
                      ["$defs"][table]["properties"] for table in ("scene", "observation"))
COLUMNS = [c for c in OBSERVATION if c != "evidence"]
SITE_M, NOW_MS = 100.0, 1_000_000.0


def read_csv(path, columns):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    extra = [str(index) for index, row in enumerate(rows, 2) if None in row]
    if extra:
        raise SystemExit(f"{path}: too many cells in row {', '.join(extra)}. Put text that contains commas in quotes.")
    rows = [{k: (v or "").strip() for k, v in row.items()} for row in rows]
    if not rows or set(rows[0]) != set(columns):
        raise SystemExit(f"{path}: the columns must be {', '.join(columns)}")
    return rows


def rule_problems(row, rules, where):
    """Cells that break their column's rule in dev_schema.json."""
    return [f"{where}: {column} is {'empty' if not row[column] else repr(row[column]) + ', which is not valid'}. "
            f"{rule['description']}" for column, rule in rules.items()
            if row[column] not in rule.get("enum", [row[column]]) or len(row[column]) < rule.get("minLength", 0)
            or not re.search(rule.get("pattern", ""), row[column])]


def motion(speed, limit):
    """The same speed bands as cp/claim_check.py."""
    return "stopped" if speed < 5 else "flowing" if speed > 0.7 * limit else "slow"


def observation_problems(rows):
    problems = []
    for index, row in enumerate(rows, 2):
        where = f"observations row {index}"
        broken = rule_problems(row, {c: OBSERVATION[c] for c in row}, where)
        traffic = [row[c] for c in ("lane", "vehicles", "speed_kmh", "limit_kmh")]
        if row["road_status"] == "other":
            if not row["detail"]:
                broken.append(f"{where}: detail is empty. Say what was observed.")
            if any(traffic):
                broken.append(f"{where}: lane, vehicles, speed_kmh and limit_kmh must be empty for other")
        elif not all(traffic):
            broken.append(f"{where}: lane, vehicles, speed_kmh and limit_kmh are needed for traffic")
        elif not broken:
            speed, limit = float(row["speed_kmh"]), float(row["limit_kmh"])
            if row["road_status"] != motion(speed, limit):
                broken.append(f"{where}: {speed:g} km/h with a {limit:g} limit is '{motion(speed, limit)}', "
                              f"not '{row['road_status']}'")
        problems += broken
    return problems


def reading_problems(scene, rows, where):
    """Readings of one scene that contradict each other or the scene, and unusual ones that a person must confirm.

    It never says whether the readings support a claim. Selecting scenes by that would favour the evidence check.
    """
    problems, review = [], []
    sources, moments, motions = defaultdict(set), Counter(), defaultdict(set)
    for row in rows:
        sources[row["source_id"]].add(row["source_type"])
        if row["location"].casefold() != scene["location"].casefold():
            review.append(f"{where}: {row['source_id']} measured {row['location']!r}, but the scene is at "
                          f"{scene['location']!r}. Is that intended?")
        if float(row["seconds_before"]) > 60:
            review.append(f"{where}: {row['source_id']} measured {row['seconds_before']} seconds before the claim. "
                          "Is the unit right?")
        if row["road_status"] == "other":
            continue
        moments[row["source_id"], float(row["seconds_before"]), row["location"].casefold(), row["lane"]] += 1
        motions[row["location"].casefold(), row["lane"]].add(row["road_status"])
        if scene["lanes"].isdecimal() and int(row["lane"]) > int(scene["lanes"]):
            problems.append(f"{where}: {row['source_id']} measured lane {row['lane']}, but the road has {scene['lanes']}")
        if float(row["speed_kmh"]) > 250:
            review.append(f"{where}: {row['source_id']} measured {row['speed_kmh']} km/h. Is that right?")
    problems += [f"{where}: {name} has more than one source_type" for name, kinds in sources.items() if len(kinds) > 1]
    problems += [f"{where}: {name} measured lane {lane} more than once at the same moment"
                 for (name, _, _, lane), count in moments.items() if count > 1]
    review += [f"{where}: the readings of lane {lane} show both stopped and flowing traffic. Is that intended?"
               for (_, lane), seen in motions.items() if {"stopped", "flowing"} <= seen]
    return problems, review


def scene_problems(row, where):
    """Problems in the columns that development and sealed scenes share."""
    problems = rule_problems(row, {c: SCENE[c] for c in ("claim_time", "location", "lanes", "red_light")}, where)
    if re.search(SCENE["claim_time"]["pattern"], row["claim_time"]):
        try:
            datetime.fromisoformat(row["claim_time"])
        except ValueError:
            problems.append(f"{where}: claim_time {row['claim_time']} does not exist")
    for column in ("says", "true_says", "false_says"):
        if column in row:
            problems += rule_problems(row, {column: SCENE["true_says"]}, where)
            lane = meaning(row[column])[1] if re.search(SCENE["true_says"]["pattern"], row[column]) else None
            if lane and row["lanes"].isdecimal() and lane > int(row["lanes"]):
                problems.append(f"{where}: {column} names lane {lane}, but the road has {row['lanes']}")
    return problems


def meaning(says):
    """What the claim asserts, as coded by its author. Never whether it is true."""
    if says == "other":
        return "NONE", None
    status, _, lane = says.partition(" lane ")
    return status.upper(), int(lane) if lane else None


def judge(claim, scene, observations, extra_age_s=0.0):
    """CONSISTENT, CONTRADICTED or UNKNOWN from cp/claim_check.py, and its details.

    claim is (status, lane) with lanes counted from 1. The check counts from 0. Each row becomes that many
    tracks. Sources that agree about a lane are taken to see the same vehicles, so they do not add up.
    The check needs authenticated, matched tracks. We assume that here and do not test it.
    """
    states = []
    for row in observations:
        if row["road_status"] == "other":
            continue
        speed, stopped = float(row["speed_kmh"]), row["road_status"] == "stopped"
        at = NOW_MS - 1000 * (float(row["seconds_before"]) + extra_age_s)
        for index in range(int(row["vehicles"])):
            states.append((row["source_type"], PeerState(
                f"{row['lane']}/{row['road_status']}/{index}", at, row["location"].casefold(), int(row["lane"]) - 1,
                SITE_M + (-10 if stopped else 10), 0.0, speed, float(row["limit_kmh"]), True, True, True,
                passed_position_m=None if stopped else SITE_M, passage_ms=None if stopped else at)))
    names = [f.name for f in fields(RoadsideObservation)]
    roadside = [RoadsideObservation(**{n: getattr(s, n) for n in names}) for t, s in states if t != "vehicle"]
    place = Location(scene["location"].casefold(), SITE_M, 0.0, int(scene["lanes"]), scene["red_light"] == "yes")
    status, lane = claim
    return check_claim((status, place, None if lane is None else lane - 1), [s for _, s in states],
                       sender_id="claimant", timestamp_ms=NOW_MS, roadside=roadside or None)


def verdict(claim, scene, observations, extra_age_s=0.0):
    result, details = judge(claim, scene, observations, extra_age_s)
    return result, details["reason"]


def readings_text(claim, scene, observations):
    """What the check counted, in the sentence the pipeline can already give to B3. Empty if it counted nothing."""
    return roadside_context({**judge(claim, scene, observations)[1], "source": "roadside"})


def read_text(claim):
    """What the existing extractor understands from the claim's words."""
    status, _, lane = extract_claim(claim)
    return status, lane


def by_scene(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["scene_id"]].append(row)
    return groups
