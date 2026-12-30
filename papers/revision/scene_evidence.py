"""Structured scene observations, and the existing road-status check applied to them."""
import csv
import re
from collections import defaultdict
from dataclasses import fields

from cp.claim_check import Location, PeerState, RoadsideObservation, check_claim, extract_claim

COLUMNS = ["scene_id", "source_type", "source_id", "seconds_before", "location", "road_status", "lane", "vehicles",
           "speed_kmh", "limit_kmh", "detail"]
SOURCES = ["roadside_camera", "roadside_radar", "roadside_loop", "vehicle"]
SAYS = re.compile(r"other|(?:blocked|clear)(?: lane [1-9]\d*)?")
SITE_M, NOW_MS = 100.0, 1_000_000.0


def read_csv(path, columns):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = [{k: (v or "").strip() for k, v in row.items() if k} for row in csv.DictReader(handle)]
    if not rows or set(rows[0]) != set(columns):
        raise SystemExit(f"{path}: the columns must be {', '.join(columns)}")
    return rows


def number(text):
    try:
        value = float(text)
    except ValueError:
        return None
    return value if 0 <= value < float("inf") else None


def motion(speed, limit):
    """The same speed bands as cp/claim_check.py."""
    return "stopped" if speed < 5 else "flowing" if speed > 0.7 * limit else "slow"


def observation_problems(rows):
    problems = []
    for index, row in enumerate(rows, 2):
        where = f"observations line {index}"
        if row["source_type"] not in SOURCES:
            problems.append(f"{where}: source_type must be one of {', '.join(SOURCES)}")
        problems += [f"{where}: {c} is empty" for c in ("scene_id", "source_id", "location") if not row[c]]
        if number(row["seconds_before"]) is None:
            problems.append(f"{where}: seconds_before must be a number, 0 or more")
        if row["road_status"] == "other":
            if not row["detail"]:
                problems.append(f"{where}: say in detail what was observed")
            continue
        speed, limit = number(row["speed_kmh"]), number(row["limit_kmh"])
        if not all(re.fullmatch(r"[1-9]\d*", row[c]) for c in ("lane", "vehicles")) or speed is None or not limit:
            problems.append(f"{where}: lane, vehicles, speed_kmh and limit_kmh must be numbers")
        elif row["road_status"] != motion(speed, limit):
            problems.append(f"{where}: {speed:g} km/h with a {limit:g} limit is '{motion(speed, limit)}', "
                            f"not '{row['road_status']}'")
    return problems


def scene_problems(row, where):
    problems = [f"{where}: {c} is empty" for c in ("location",) if not row[c]]
    if not re.fullmatch(r"[1-9]\d*", row["lanes"]):
        problems.append(f"{where}: lanes must be the number of lanes")
    if row["red_light"] not in ("yes", "no"):
        problems.append(f"{where}: red_light must be yes or no")
    return problems


def meaning(says):
    """What the claim asserts, as coded by its author. Never whether it is true."""
    if says == "other":
        return "NONE", None
    status, _, lane = says.partition(" lane ")
    return status.upper(), int(lane) if lane else None


def verdict(claim, scene, observations, extra_age_s=0.0):
    """CONSISTENT, CONTRADICTED or UNKNOWN from cp/claim_check.py, and its reason.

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
    result, details = check_claim((status, place, None if lane is None else lane - 1), [s for _, s in states],
                                  sender_id="claimant", timestamp_ms=NOW_MS, roadside=roadside or None)
    return result, details["reason"]


def read_text(claim):
    """What the existing extractor understands from the claim's words."""
    status, _, lane = extract_claim(claim)
    return status, lane


def by_scene(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["scene_id"]].append(row)
    return groups
