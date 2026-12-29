"""Replay raw infrastructure frames without reading the vehicle-side reference."""
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path
import zipfile

from b3_eval.v25_finetune.field_data import DATA, ROOT
from cp.motion_claim import MotionObservation
from cp.track_continuity import TrackFrame, positive_motion
from deployment_eval.validate_motion import OUTPUT, dispatch
from pipeline.motion_receiver import TrackHistory, VerifiedTrack


def records(split):
    rows = [json.loads(line) for line in (DATA / f"{split}.jsonl").open(encoding="utf8")]
    return [r for r in rows if r["source"] == "V2X-Seq"]


def observations(rows):
    path = ROOT / "scratch/v2x_seq_example.zip"
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != "3c391b2514ad6ba32592454ce5309aaf93ebcdc3ba9351b61ae70da370549b91":
        raise ValueError("Unexpected archive")
    with zipfile.ZipFile(path) as archive:
        files = {Path(n).stem: n for n in archive.namelist()
                 if "/infrastructure-trajectories/" in n and n.endswith(".csv")}
        cache = {}
        for row in rows:
            if row["pair"] in cache:
                continue
            scene = row["pair"].split(":")[1]
            name = files[scene]
            track = csv.DictReader(io.StringIO(archive.read(name).decode()))
            frames = []
            for sample in track:
                if sample["id"] != row["road_id"] or sample["intersect_id"] != row["site"]:
                    continue
                offset = round((float(sample["timestamp"]) - row["time"]) * 1000)
                if 0 <= offset <= 1000:
                    frames.append(TrackFrame(4000 + offset, (float(sample["x"]), float(sample["y"]))))
            frames.sort(key=lambda f: f.timestamp_ms)
            interval = MotionObservation(4000, 5000, tuple(row["start"]), tuple(row["end"]))
            if not frames or frames[0].position != interval.start or frames[-1].position != interval.end:
                raise ValueError(f"Endpoint mismatch in {scene}")
            subject = f"{scene}:{row['road_id']}"
            first = VerifiedTrack("roadside", subject, interval)
            history = TrackHistory(first.sensor, first.vehicle, tuple(frames))
            cache[row["pair"]] = first, history
        return cache


def replay(split, *, suffix=""):
    rows = records(split)
    tracks = observations(rows)
    decisions = []
    for row in rows:
        primary, history = tracks[row["pair"]]
        outcome = dispatch(row["claim"], primary, history, allow_positive_motion=True)
        decisions.append(dict(pair=row["pair"], claim=row["claim"], outcome=outcome,
                              frames=len(history.frames), evidence=positive_motion(primary.observation, history.frames)))
    for decision, row in zip(decisions, rows, strict=True):
        decision["label"] = row["label"]
    totals = Counter((d["label"], d["outcome"]) for d in decisions)
    report = dict(split=split, rows=decisions, totals={f"{k} {v}": n for (k, v), n in totals.items()})
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with (OUTPUT / f"history_{split}{suffix}.json").open("x", encoding="utf8") as stream:
        json.dump(report, stream, indent=2)
    print(report["totals"], flush=True)
    if totals[1, "FORWARD_TO_LLM"]:
        raise AssertionError("False claim forwarded")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--unit-corrected", action="store_true")
    options = parser.parse_args()
    for split in ("validation", "test"):
        replay(split, suffix="_units" if options.unit_corrected else "")
