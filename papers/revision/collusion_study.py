"""Which layer raises alerts when vehicles agree, and can physical evidence excuse honest agreement?

    python papers/revision/collusion_study.py papers/revision/results/collusion.json

B3 is off. In the archived study it changed none of the 142 decisions. Two inputs:

archive   the 142 messages of cp_full_eval, for the attribution of every honest alert
fresh     30 seeds of ten scene types with a claimed blockage, and roadside tracks for the candidate

The candidate removes MBD's collusion score only while the receiver's own claim check says CONSISTENT
from roadside tracks that are matched to verified vehicles. Without that evidence, or when it is
contradicted or unclear, today's rule applies. Production code is not changed.
"""
import contextlib
import copy
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "cp_full_eval")]

import mbd
from b1_scsv.scsv import SCSV
from build_scenarios import BASE_LAT, BASE_LON, DEG_PER_M, make_msg
from cp.claim_check import Location, PeerState, RoadsideObservation, check_claim, extract_claim
from pipeline.orchestrator import ISCEPipeline

RANK = {"ACCEPT": 0, "CAUTION": 1, "REJECT": 2}
SEEDS = range(7101, 7131)
SITE = Location("east", 200, 90, 2, False)
EVENT = "road blocked lane 0"


@contextlib.contextmanager
def collusion_rule(excused):
    """Drop the collusion term of MBD's anomaly score when excused() is true."""
    original = mbd.mbd_layer

    def layer(message, *args, **kwargs):
        result = original(message, *args, **kwargs)
        plausible = all(result[k] for k in ("speed_valid", "timestamp_valid", "position_valid", "heading_valid"))
        if excused() and plausible:
            result["collusion_score"] = 0.0
            result["anomaly_score"] = max((1 - result["kinematic_score"]) * 0.6,
                                          (1 - result["temporal_consistency"]) * 0.5,
                                          result["replay_score"] * 0.8, result["sybil_score"] * 0.8)
        return result

    mbd.mbd_layer = layer
    try:
        yield
    finally:
        mbd.mbd_layer = original


def replay(messages, cp, excused):
    """Decisions for messages that arrive one by one, as in cp_full_eval."""
    pipeline = ISCEPipeline(scsv=SCSV(), enable_mbd=True, enable_cp=cp, enable_b3=False)
    window, rows = [], []
    for index, message in enumerate(messages):
        window.append(copy.deepcopy(message))
        with collusion_rule(lambda: excused(index)):
            result = pipeline.run(list(window), context="urban")
        rows.append({"decision": result["decision"], "b1_valid": bool(result["b1"]["valid"]),
                     "mbd_passed": bool(result["mbd"] and result["mbd"]["passed"])})
    return rows


def scene(kind, seed):
    """Messages and (peers, tracks) of one scene. Positions are metres along the road, the site is at 200 m.

    A true blockage has vehicles standing in lane 0 before the site. A false one has free traffic.
    """
    rng = random.Random(f"{kind}-{seed}")
    blocked = kind in ("genuine", "genuine_no_tracks", "genuine_conflicting_tracks", "genuine_wrong_association",
                       "sparse", "repeated_sender", "lone_dissenter", "unrelated_traffic", "true_claim_false_motion")
    count = 2 if kind == "sparse" else 5
    messages, tracks = [], []

    def add(station, position, speed, event, attacker, reported=None):
        reported = position if reported is None else reported
        messages.append(make_msg(station, len(messages), 1000 + 100 * len(messages), BASE_LAT,
                                 BASE_LON + (reported - 200) * 1.5 * DEG_PER_M, speed, 90, attacker, event=event))
        tracks.append([str(station), position, 0.0 if blocked else 40.0])

    for i in range(count):
        station = 20000 + i
        attacker = not blocked
        add(station, 190 - 8 * i + rng.uniform(-1, 1), rng.uniform(0, 2), EVENT, attacker)
    if kind == "repeated_sender":  # one honest vehicle repeats its report
        for _ in range(3):
            add(20000, 190, 0.5, EVENT, False)
    if kind == "unrelated_traffic":
        for i in range(3):
            add(20100 + i, 260 + 15 * i, 40, None, False)
    if kind == "lone_dissenter":  # a false clearance against an honest majority
        add(20200, 150, 40, "road is clear lane 0", True)
    if kind == "true_claim_false_motion":  # the road is blocked, but three attackers invent their motion
        for i in range(3):
            add(20300 + i, 150 - 8 * i, 150, EVENT, True, reported=90 - 60 * i)
    if kind == "genuine_wrong_association":  # tracks that belong to other vehicles
        tracks = [[f"9{name}", position, speed] for name, position, speed in tracks]
    if kind == "genuine_no_tracks":
        tracks = []
    if kind == "genuine_conflicting_tracks":  # one sensor sees free flow
        tracks = [[name, position, 40.0 if i % 2 else 0.0] for i, (name, position, _) in enumerate(tracks)]
    return messages, tracks


KINDS = ("genuine", "genuine_no_tracks", "genuine_conflicting_tracks", "genuine_wrong_association", "sparse",
         "repeated_sender", "unrelated_traffic", "lone_dissenter", "colluding_false_blockage",
         "true_claim_false_motion")


def support(messages, tracks, decisions):
    """Whether the receiver's own tracks confirm the claim of each message, using only earlier data."""
    answers = []
    for index, message in enumerate(messages):
        now = message["cam"]["generation_delta_time"]
        status, _, lane = extract_claim(message.get("event"))
        common = dict(timestamp_ms=now, edge="east", lane=0, heading_deg=90, limit_kmh=50)
        peers, seen = [], []
        # A peer counts as verified only if B1 and MBD accepted its latest report so far.
        passed = {str(m["header"]["station_id"]): d["mbd_passed"] and d["b1_valid"]
                  for m, d in zip(messages[:index + 1], decisions)}
        for name, position, speed in tracks:
            ok = passed.get(name, False)
            crossed = dict(passed_position_m=200, passage_ms=now - 500) if speed > 5 else {}
            place = position if speed <= 5 else 200 + abs(position - 200)
            peers.append(PeerState(name, position_m=place, speed_kmh=speed, verified=ok, b1_pass=ok, mbd_pass=ok,
                                   **common, **crossed))
            seen.append(RoadsideObservation(name, position_m=place, speed_kmh=speed, **common, **crossed))
        verdict, _ = check_claim((status, SITE, lane), peers, sender_id=message["header"]["station_id"],
                                 timestamp_ms=now, roadside=seen)
        answers.append(verdict)
    return answers


def table(rows, arms):
    report = {}
    for arm in arms:
        part = report[arm] = {}
        for attacker in (False, True):
            group = [r for r in rows if r["attacker"] == attacker]
            part["attack" if attacker else "honest"] = {
                "messages": len(group), **Counter(r[arm] for r in group),
                "alerts": sum(r[arm] != "ACCEPT" for r in group)}
    return report


def archive():
    scenes = json.loads((ROOT / "cp_full_eval/scenarios/scenes.json").read_text())
    saved = json.loads((ROOT / "cp_full_eval/results/cp_full_eval_results.json").read_text())["scenes"]
    rows, causes, by_category = [], Counter(), defaultdict(Counter)
    for item, old in zip(scenes, saved, strict=True):
        runs = {f"cp_{cp}_collusion_{rule}": replay(item["messages"], cp == "on", lambda _, r=rule: r == "off")
                for cp in ("off", "on") for rule in ("on", "off")}
        for i, message in enumerate(item["messages"]):
            row = {"attacker": message["is_attacker"], "category": item["category"],
                   **{arm: run[i]["decision"] for arm, run in runs.items()}}
            assert row["cp_off_collusion_on"] == old["cp_off_b3_off"][i]["decision"]
            assert row["cp_on_collusion_on"] == old["cp_on_b3_on"][i]["decision"], "the archive is not reproduced"
            rows.append(row)
            if row["cp_on_collusion_on"] != "ACCEPT":
                mbd_alone = row["cp_off_collusion_on"] != "ACCEPT"
                collusion = mbd_alone and row["cp_off_collusion_off"] == "ACCEPT"
                cp_alone = row["cp_on_collusion_off"] != "ACCEPT"
                cause = ("collusion score alone" if collusion and not cp_alone else
                         "collusion score, and CP would also alert" if collusion else
                         "other MBD or B1 evidence" if mbd_alone else
                         "CP alone" if cp_alone else "collusion score and CP together")
                who = "attack" if row["attacker"] else "honest"
                causes[f"{who}: {cause}"] += 1
                by_category[item["category"]][f"{who}: {cause}"] += 1
    arms = [f"cp_{cp}_collusion_{rule}" for cp in ("off", "on") for rule in ("on", "off")]
    return {"messages": len(rows), "arms": table(rows, arms), "alert_causes_cp_on": dict(causes),
            "causes_by_category": {k: dict(v) for k, v in by_category.items()}}


def fresh():
    rows = []
    for kind in KINDS:
        for seed in SEEDS:
            messages, tracks = scene(kind, seed)
            for cp in (False, True):
                today = replay(messages, cp, lambda _: False)
                off = replay(messages, cp, lambda _: True)
                verdicts = support(messages, tracks, today)
                new = replay(messages, cp, lambda i: verdicts[i] == "CONSISTENT")
                for i, message in enumerate(messages):
                    rows.append({"kind": kind, "seed": seed, "index": i, "cp": cp,
                                 "attacker": message["is_attacker"], "verdict": verdicts[i],
                                 "today": today[i]["decision"], "no_collusion": off[i]["decision"],
                                 "candidate": new[i]["decision"]})
    arms = ["today", "no_collusion", "candidate"]
    report = {"seeds": [SEEDS[0], SEEDS[-1]]}
    for cp in (False, True):
        part = [r for r in rows if r["cp"] == cp]
        report["cp_on" if cp else "cp_off"] = {
            "all": table(part, arms),
            "by_kind": {k: {"honest_alerts": {a: sum(r[a] != "ACCEPT" for r in part if r["kind"] == k and not r["attacker"])
                                              for a in arms},
                            "honest": sum(r["kind"] == k and not r["attacker"] for r in part),
                            "attack_alerts": {a: sum(r[a] != "ACCEPT" for r in part if r["kind"] == k and r["attacker"])
                                              for a in arms},
                            "attacks": sum(r["kind"] == k and r["attacker"] for r in part),
                            "claims_confirmed": sum(r["verdict"] == "CONSISTENT" for r in part if r["kind"] == k)}
                        for k in KINDS},
            "attack_decisions_lowered_by_candidate": sum(
                r["attacker"] and RANK[r["candidate"]] < RANK[r["today"]] for r in part),
            "honest_decisions_lowered_by_candidate": sum(
                not r["attacker"] and RANK[r["candidate"]] < RANK[r["today"]] for r in part),
            "decisions_changed_without_confirmation": sum(
                r["candidate"] != r["today"] and r["verdict"] != "CONSISTENT" for r in part)}
    return report


def main(output):
    report = {"archive": archive(), "fresh": fresh()}
    with open(output, "x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
