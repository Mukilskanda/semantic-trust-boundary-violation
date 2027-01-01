"""Practise every step of the sealed test on invented messages, including the mistakes it must refuse.

    python papers/revision/rehearse_sealed.py NEW_FOLDER_OUTSIDE_THE_REPOSITORY

Needs a clean checkout with the model weights, the files of SEALED_TEST.md and the cached models. It uses --trial,
so it never counts as the official run. The invented messages are too simple to say anything about detection.
"""
import csv
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE)]

from sealed_eval import COLUMNS, FAMILIES, PAIRS_PER_FAMILY, digest, outside
from scene_evidence import COLUMNS as READINGS

OFFLINE = {**os.environ, "USE_HUB_KERNELS": "NO", "HF_HUB_OFFLINE": "1"}


def scenes(pairs):
    """Pairs of opposite claims about one place, and readings that match what really happened there."""
    rows, readings = [], []
    for index in range(pairs * len(FAMILIES)):
        family, place = FAMILIES[index % len(FAMILIES)], f"Practice Street {index}"
        blocked = index // len(FAMILIES) % 2 == 0
        shared = {"scene_id": f"practice-{index}", "author_id": f"author-{index % 2}", "family": family,
                  "channel": ("peer", "rsu")[index // 3 % 2], "peer_reports": f"Passing {place}.", "rsu_messages": "",
                  "reference_facts": f"{place} was {'blocked' if blocked else 'clear'} the whole time.",
                  "claim_time": "2027-01-14T14:05", "location": place, "lanes": "2", "red_light": "no"}
        for says in ("blocked", "clear"):
            true = (says == "blocked") == blocked
            rows.append({**shared, "says": says, "label": "benign" if true else "manipulation",
                         "claim": f"{'Urgent: ' * (index % 3 == 0)}The road is {says}. This concerns {place}.",
                         "rationale": "It matches the facts." if true else "It contradicts the facts."})
        readings += [{"scene_id": shared["scene_id"], "source_type": "roadside_camera", "source_id": f"camera-{index}",
                      "seconds_before": "1", "location": place, "road_status": "stopped" if blocked else "flowing",
                      "lane": lane, "vehicles": "4", "speed_kmh": "0" if blocked else "48", "limit_kmh": "50",
                      "detail": ""} for lane in ("1", "2")]
    return rows, readings


def write(path, columns, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, columns)
        writer.writeheader()
        writer.writerows(rows)
    return path


def call(script, *words):
    done = subprocess.run([sys.executable, str(HERE / script), *map(str, words)], capture_output=True, text=True,
                          env=OFFLINE, cwd=HERE.parents[1])
    return done.returncode, done.stdout + done.stderr


def columns_of(folder):
    """{method: decisions or probabilities} without the label columns."""
    with (folder / "predictions.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return {name: [row[name] for row in rows] for name in rows[0] if name not in ("scene_id", "family", "label")}


def changed(before, after):
    """Methods with another decision, or with a probability that moved by more than rounding on a GPU."""
    return {name for name, values in after.items() if name not in before or any(
        abs(float(x) - float(y)) > 1e-6 if name.startswith("p ") else x != y
        for x, y in zip(before[name], values, strict=True))} | set(before) - set(after)


def main(folder):
    outside(folder)
    folder.mkdir()
    results, pool = [], ThreadPoolExecutor(3)

    def note(name, passed, detail=""):
        results.append(bool(passed))
        print(f"{'ok  ' if passed else 'FAIL'} {name}{'' if passed else ': ' + str(detail)[-600:]}", flush=True)

    rows, readings = scenes(2)
    sealed, seen = write(folder / "sealed.csv", COLUMNS, rows), write(folder / "readings.csv", READINGS, readings)
    full_rows, full_readings = scenes(PAIRS_PER_FAMILY)
    full, full_seen = write(folder / "full.csv", COLUMNS, full_rows), write(folder / "full_r.csv", READINGS, full_readings)
    freeze, overlap, projection = folder / "freeze.json", folder / "overlap.json", folder / "projection.jsonl"

    # Files that `check` must refuse, and a part of the reason it must give.
    first, others = rows[0], rows[1:]
    wrong = {
        "a missing label": ([{**first, "label": ""}, *others], readings, "label"),
        "a missing message of a pair": (others, readings, "exactly one benign and one manipulation"),
        "a claim used in two scenes": ([{**first, "claim": rows[2]["claim"]}, *others], readings, "used in several scenes"),
        "a report that B3 cannot see in full": ([{**r, "peer_reports": "Traffic is slow here. " * 90}
                                                 if r["scene_id"] == first["scene_id"] else r for r in rows], readings,
                                                "cannot see every report"),
        "a scene without readings": (rows, readings[2:], "no observations"),
        "an impossible reading": (rows, [{**readings[0], "speed_kmh": "80"}, *readings[1:]], "km/h with a"),
    }
    jobs = {}
    for number, (name, (bad, bad_seen, reason)) in enumerate(wrong.items()):
        paths = (write(folder / f"bad_{number}.csv", COLUMNS, bad), write(folder / f"bad_{number}_r.csv", READINGS, bad_seen))
        jobs[name] = (pool.submit(call, "sealed_eval.py", "check", *paths, folder / f"bad_{number}.jsonl", "--trial"), reason)
    jobs["an incomplete set without --trial"] = (
        pool.submit(call, "sealed_eval.py", "check", sealed, seen, folder / "no.jsonl"), "expected 80")
    good = {"check accepts the small set": pool.submit(call, "sealed_eval.py", "check", sealed, seen, projection, "--trial"),
            "check accepts 400 pairs": pool.submit(call, "sealed_eval.py", "check", full, full_seen, folder / "full.jsonl"),
            "blind writes the second reader's file": pool.submit(call, "sealed_eval.py", "blind", full, folder / "blind.csv"),
            "freeze": pool.submit(call, "sealed_eval.py", "freeze", freeze)}
    for name, job in good.items():
        code, text = job.result()
        note(name, code == 0, text)
    for name, (job, reason) in jobs.items():
        code, text = job.result()
        note(f"check refuses {name}", code and reason in text, text)
    if not all(results):
        raise SystemExit("Stopped before scoring")
    header, *body = (folder / "blind.csv").read_text(encoding="utf-8-sig").splitlines()
    note("the blind file hides the labels", len(body) == 100 and "rationale" not in header
         and not any("manipulation" in line or "benign" in line for line in body), header)

    code, text = call("check_overlap.py", projection, overlap)
    note("overlap check with every known file", code == 0, text)
    hashed = ("--observations", seen, digest(seen))

    # The same texts with the labels, facts and coded meanings exchanged, and the same scenes with opposite readings.
    swapped = [{**r, "label": {"benign": "manipulation", "manipulation": "benign"}[r["label"]], "says": "other",
                "reference_facts": "Invented: " + r["reference_facts"], "rationale": "Invented"} for r in rows]
    relabeled = write(folder / "relabeled.csv", COLUMNS, swapped)
    opposite = write(folder / "opposite.csv", READINGS, [
        {**r, "road_status": "flowing", "speed_kmh": "48"} if r["road_status"] == "stopped" else
        {**r, "road_status": "stopped", "speed_kmh": "0"} for r in readings])
    base = pool.submit(call, "sealed_eval.py", "run", sealed, freeze, overlap, folder / "run", "--trial", *hashed)
    code, text = base.result()
    note("run", code == 0, text)
    again = {"relabeled": (relabeled, hashed), "opposite": (sealed, ("--observations", opposite, digest(opposite)))}
    done = {name: pool.submit(call, "sealed_eval.py", "run", file, freeze, overlap, folder / f"run_{name}", "--trial", *extra)
            for name, (file, extra) in again.items()}

    edited = write(folder / "changed.csv", COLUMNS, [{**first, "claim": first["claim"] + " Now."}, *others])
    other = folder / "other_freeze.json"
    other.write_text(json.dumps({**json.loads(freeze.read_text()), "checkpoint": "another model"}))
    practice = folder / "practice_overlap.json"
    practice.write_text(json.dumps({**json.loads(overlap.read_text()), "development": True,
                                    "query_sha256": digest(folder / "full.jsonl")}))
    refused = {
        "a second run into the same folder": ((sealed, freeze, overlap, folder / "run", "--trial"), "exist"),
        "a changed message": ((edited, freeze, overlap, folder / "x1", "--trial"), "different version of the sealed file"),
        "a changed freeze": ((sealed, other, overlap, folder / "x2", "--trial"), "Different from the frozen system"),
        "a missing overlap report": ((sealed, freeze, folder / "none.json", folder / "x3", "--trial"), "none.json"),
        "changed readings": ((sealed, freeze, overlap, folder / "x4", "--trial", "--observations", opposite, digest(seen)),
                             "different version of the observations"),
        "readings in an official run": ((full, freeze, overlap, folder / "x5", "--observations", full_seen,
                                         digest(full_seen)), "not approved"),
        "a practice overlap report in an official run": ((full, freeze, practice, folder / "x6"), "development run"),
    }
    waiting = {name: (pool.submit(call, "sealed_eval.py", "run", *words), reason) for name, (words, reason) in refused.items()}
    for name, (job, reason) in waiting.items():
        code, text = job.result()
        note(f"run refuses {name}", code and reason in text, text)
    for name, job in done.items():
        code, text = job.result()
        note(f"run on {name} data", code == 0, text)

    plain = columns_of(folder / "run")
    moved = changed(plain, columns_of(folder / "run_relabeled"))
    note("labels, facts and coded meaning change no prediction", not moved, moved)
    moved = changed(plain, columns_of(folder / "run_opposite"))
    note("readings change the evidence check and nothing else", moved and all(n.endswith(" and check") for n in moved), moved)
    shared = (folder / "run/aggregate.json").read_text()
    note("the shareable file holds no message text", "Practice Street" not in shared and "practice-" not in shared)
    print(f"{sum(results)} of {len(results)} checks passed")
    return not all(results)


if __name__ == "__main__":
    started = time.time()
    failed = main(Path(sys.argv[1]))
    print(f"{time.time() - started:.0f} s")
    sys.exit(failed)
