"""Prepare geographically separated 511NY and V2X-Seq claim pairs."""
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile
from collections import Counter, defaultdict
import math
import random
from cp.motion_claim import MotionObservation, motion_context

import requests

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(__file__).with_name("data") / "field"
URL = "https://data.ny.gov/resource/ah74-pg4w.json"
REGIONS = {
    "train": ("NYSDOT", ("Albany", "Monroe"), 2010, 2013),
    "validation": ("NYSDOT - Region 10", ("Nassau",), 2013, 2015),
    "test": ("New York State Department of Transportation (Region 11)", ("Queens",), 2015, 2021),
}
SITES = {"4": "train", "12": "train", "19": "validation", "20": "test"}


def fetch():
    DATA.mkdir(parents=True, exist_ok=True)
    for split, (office, counties, start, end) in REGIONS.items():
        path = DATA / f"ny_{split}_{counties[0]}.json"
        if path.exists():
            continue
        where = (f"state='NY' AND organization_name='{office}' AND county in {str(counties).replace(',)', ')')} "
                 f"AND create_time >= '{start}-01-01T00:00:00' AND create_time < '{end}-01-01T00:00:00' "
                 "AND (lower(event_description) like '%left lane closed%' OR "
                 "lower(event_description) like '%right lane closed%')")
        params = {"$where": where, "$order": "create_time,:id", "$limit": 5000,
                  "$select": ":id as source_id,event_description,organization_name,county,create_time,facility_name,direction,event_type"}
        response = requests.get(URL, params=params, timeout=100)
        response.raise_for_status()
        rows = response.json()
        if not rows:
            raise ValueError(f"No records for {split}")
        path.write_bytes(response.content)
        print(split, len(rows), flush=True)


def ny_pairs(split):
    office, counties, start, end = REGIONS[split]
    path = DATA / f"ny_{split}_{counties[0]}.json"
    raw = json.loads(path.read_bytes())
    random.Random(42).shuffle(raw)
    seen = set()
    groups = defaultdict(list)
    for r in raw:
        if r["organization_name"] != office or r["county"] not in counties or not start <= int(r["create_time"][:4]) < end:
            raise ValueError("Source partition mismatch")
        original = r["event_description"]
        m = list(re.finditer(r"\b(left|right) lane closed\b", original, re.I))
        if len(m) != 1 or len(original) > 320 or re.search(r"\b(?:no|not|reopened|re-opened|cleared|cancelled)\b", original, re.I):
            continue
        side = m[0][1].lower()
        other = "right" if side == "left" else "left"
        a, b = m[0].span(1)
        edited = original[:a] + (other.upper() if original[a:b].isupper() else other.capitalize() if original[a:b].istitle() else other) + original[b:]
        family = re.sub(r"\d+", "#", (original[:a] + "*" + original[b:]).casefold())
        if family in seen:
            continue
        seen.add(family)
        context = f"Agency record: {r.get('facility_name', 'roadway')}, {r.get('direction', 'direction unspecified')}. Affected lane: {side}."
        pair = f"ny:{r['source_id']}"
        groups[side].append([dict(source="511NY", group=pair, pair=pair, label=label, claim=claim,
                                  evidence=context, text=f"Reported event: {claim} {context}",
                                  site=r["county"], time=r["create_time"], family=family)
                             for label, claim in enumerate((original, edited))])
    n = min(len(groups["left"]), len(groups["right"]), {"train": 240, "validation": 80, "test": 200}[split])
    return [row for side in ("left", "right") for pair in groups[side][:n] for row in pair]


def tracks(z, name):
    records = defaultdict(dict)
    for r in csv.DictReader(io.StringIO(z.read(name).decode())):
        if r["type"] == "VEHICLE":
            records[r["id"]][round(float(r["timestamp"]), 1)] = (float(r["x"]), float(r["y"]))
    return records


def seq_pairs():
    archive = ROOT / "scratch/v2x_seq_example.zip"
    if hashlib.file_digest(archive.open("rb"), "sha256").hexdigest() != "3c391b2514ad6ba32592454ce5309aaf93ebcdc3ba9351b61ae70da370549b91":
        raise ValueError("Unexpected V2X-Seq archive")
    result = defaultdict(list)
    with zipfile.ZipFile(archive) as z:
        for name in sorted(z.namelist()):
            if "/cooperative-trajectories/" not in name or not name.endswith(".csv"):
                continue
            rows = list(csv.DictReader(io.StringIO(z.read(name).decode())))
            site = rows[0]["intersect_id"]
            split = SITES[site.split("#")[1].split("-")[0]]
            camera = tracks(z, name.replace("cooperative-trajectories", "vehicle-trajectories"))
            roadside = tracks(z, name.replace("cooperative-trajectories", "infrastructure-trajectories"))
            links = defaultdict(set)
            for r in rows:
                if r["type"] == "VEHICLE" and r["car_side_id"] in camera and r["road_side_id"] in roadside:
                    links[r["car_side_id"]].add(r["road_side_id"])
            scene = Path(name).stem
            for vehicle, ids in sorted(links.items()):
                if len(ids) != 1:
                    continue
                road_id = next(iter(ids))
                a, b = camera[vehicle], roadside[road_id]
                times = sorted(a.keys() & b.keys())
                if len(times) < 11:
                    continue
                t = times[0]
                u = round(t + 1, 1)
                if u not in a or u not in b or math.dist(a[t], b[t]) > 3 or math.dist(a[u], b[u]) > 3:
                    continue
                truth, measured = math.dist(a[t], a[u]), math.dist(b[t], b[u])
                if truth > 0.3 and truth < 2:
                    continue
                state = int(truth >= 2)
                pair = f"seq:{scene}:{vehicle}"
                observation = MotionObservation(0, 1000, b[t], b[u])
                for index, claim in enumerate(("The tracked vehicle remained stationary.", "The tracked vehicle was moving.")):
                    _, text = motion_context(claim, observation, 1000)
                    result[split].append(dict(source="V2X-Seq", group=f"seq:{scene}", pair=pair,
                                              label=int(index != state), claim=claim, evidence=text.split("Roadside observations: ")[1],
                                              text=text, site=site, time=t, start=b[t], end=b[u],
                                              camera_m=truth, roadside_m=measured, road_id=road_id))
    return result


def prepare():
    fetch()
    seq = seq_pairs()
    partitions = {}
    for split in REGIONS:
        rows = list({r["text"]: r for r in ny_pairs(split) + seq[split]}.values())
        random.Random(42).shuffle(rows)
        partitions[split] = rows
        print(split, Counter(r["source"] for r in rows), Counter(r["label"] for r in rows), flush=True)
    for key in ("site", "group", "pair", "family", "text"):
        sets = [{r[key] for r in rows if key in r} for rows in partitions.values()]
        if len(set.union(*sets)) != sum(map(len, sets)):
            raise ValueError(f"Overlap in {key}")
    for split, rows in partitions.items():
        path = DATA / f"{split}.jsonl"
        if path.exists() and [r["text"] for r in rows] != [json.loads(l)["text"] for l in path.open(encoding="utf8")]:
            raise ValueError("Previously prepared model inputs changed")
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf8")


if __name__ == "__main__":
    prepare()
