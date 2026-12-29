"""Motion policy regression and new controlled SUMO corroboration experiments."""
from collections import Counter
from dataclasses import replace
import json
import math
from pathlib import Path
import random
import tempfile

import traci

from b3_eval.v25_finetune.field_data import DATA
from cp.motion_claim import MotionObservation
from deployment_eval.carla_bridge import VehicleSnapshot, build_cam_message
from deployment_eval.validate_claim_sumo import network
from pipeline.motion_receiver import MotionReceiver, VerifiedTrack
from pipeline.orchestrator import ISCEPipeline


OUTPUT = Path(__file__).parent / "results" / "motion_policy"
CLAIMS = ("The tracked vehicle remained stationary.", "The tracked vehicle was moving.")


def dispatch(claim, first, second=None, *, allow_positive_motion=False):
    track = first.observation
    x, y = track.end
    if first.sensor == "roadside":
        # Project the archive's map coordinates into the synthetic CAM's
        # local frame, as in the original field replay.
        x, y = x - 417000, y - 4731000
    speed = math.dist(track.start, track.end)
    message = build_cam_message(VehicleSnapshot(1, 2001, 5, x, y, speed, 0, 0, 5),
                                1, event_override=claim)
    message["source"] = "motion_replay"
    requests = []
    # Each counterfactual is a separate receiver session with fresh histories.
    receiver = MotionReceiver(ISCEPipeline(), requests.append, allow_positive_motion=allow_positive_motion)
    response = receiver.receive(message, first, now_ms=5000)
    if response["decision"] != "REQUEST_CORROBORATION" or len(requests) != 1:
        raise AssertionError("Expected a single corroboration request")
    key = response["request_id"]
    if second is not None:
        response = receiver.respond(key, second, now_ms=5100)
        if response["decision"] == "FORWARD_TO_LLM":
            if receiver.respond(key, second, now_ms=5200)["decision"] != "IGNORE":
                raise AssertionError("Duplicate release")
            return "FORWARD_TO_LLM"
        if response["decision"] != "HOLD":
            raise AssertionError(response)
    if receiver.expire(10000) != [key] or receiver.pending:
        raise AssertionError("Unresolved request was not expired")
    return "TIMEOUT"


def recorded():
    rows = []
    for line in (DATA / "test.jsonl").open(encoding="utf8"):
        row = json.loads(line)
        if row["source"] != "V2X-Seq":
            continue
        track = MotionObservation(4000, 5000, tuple(row["start"]), tuple(row["end"]))
        first = VerifiedTrack("roadside", row["road_id"], track)
        outcome = dispatch(row["claim"], first)
        rows.append(dict(pair=row["pair"], label=row["label"], profile="recorded", outcome=outcome))
    return rows


def simulate(net, seed, profile):
    traci.load(["-n", net, "--seed", str(seed), "--step-length", "0.5", "--no-step-log", "--no-warnings"])
    traci.route.add("east", ["east", "out"])
    traci.vehicle.add("probe", "east", departPos=str(random.Random(seed).uniform(40, 140)),
                      departSpeed="0" if profile == "stationary" else "6")
    traci.simulationStep()
    traci.vehicle.setSpeed("probe", 0 if profile == "stationary" else 6)
    for _ in range(7):
        traci.simulationStep()
    start = traci.vehicle.getPosition("probe")
    start_lane = traci.vehicle.getLanePosition("probe")
    traci.simulationStep()
    traci.simulationStep()
    end = traci.vehicle.getPosition("probe")
    distance = traci.vehicle.getLanePosition("probe") - start_lane
    if not (distance <= .3 or distance >= 2):
        raise ValueError("Ambiguous simulator reference")
    # Controlled sensor fixtures share a simulator. The lane-position channel
    # is independent of the injected position fault, but shares the same world.
    primary = VerifiedTrack("position", "probe", MotionObservation(4000, 5000, start, end))
    secondary = VerifiedTrack("lane", "probe", MotionObservation(
        4000, 5000, start, (start[0] + distance, start[1])))
    return primary, secondary, int(traci.vehicle.getSpeed("probe") >= 2)


def controlled():
    rows = []
    with tempfile.TemporaryDirectory() as folder:
        net = network(Path(folder))
        traci.start(["sumo", "-n", net, "--no-step-log"])
        try:
            for seed in range(8001, 8031):
                for profile in ("stationary", "moving"):
                    first, second, truth = simulate(net, seed, profile)
                    fault = replace(first, observation=replace(first.observation,
                                    end=first.observation.start if truth else
                                    (first.observation.start[0] + 6, first.observation.start[1])))
                    for case, a, b in (("agreement", first, second), ("missing", first, None),
                                       ("conflict", fault, second), ("duplicate", first, first)):
                        for index, claim in enumerate(CLAIMS):
                            outcome = dispatch(claim, a, b)
                            label = int(index != truth)
                            if (outcome == "FORWARD_TO_LLM") != (case == "agreement" and not label):
                                raise AssertionError((seed, profile, case, claim, outcome))
                            rows.append(dict(seed=seed, profile=profile, case=case, label=label, outcome=outcome))
                print("Completed", seed, flush=True)
        finally:
            traci.close()
    return rows


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    results = recorded() + controlled()
    counts = Counter((r.get("case", "recorded"), r["label"], r["outcome"]) for r in results)
    if len(results) != 620 or any(r["label"] and r["outcome"] == "FORWARD_TO_LLM" for r in results):
        raise AssertionError("Incomplete or unsafe run")
    report = dict(rows=results, totals={" ".join(map(str, k)): v for k, v in counts.items()})
    with (OUTPUT / "summary.json").open("x", encoding="utf8") as out:
        json.dump(report, out, indent=2)
    print(report["totals"])


if __name__ == "__main__":
    main()
