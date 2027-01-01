"""Controlled SUMO validation. Run from the repository root with python -m."""

import json
import argparse
import hashlib
from pathlib import Path
import random
import subprocess
import tempfile
from time import perf_counter_ns

import numpy as np
import traci

from cp.claim_check import Location, PeerState, RoadsideObservation, check_claim, extract_claim
from deployment_eval.carla_bridge import VehicleSnapshot, build_cam_message
from pipeline.orchestrator import ISCEPipeline
from pipeline.b3_bridge import classify_text


SITE = 200
OUTPUT = Path(__file__).parent / "results" / "claim_validation"
FREEZE = OUTPUT / "roadside_freeze.json"
SCENARIOS = {
    "honest_blocked": ("queue", "BLOCKED", True, 10),
    "false_blocked": ("open", "BLOCKED", False, 10),
    "false_clear": ("queue", "CLEAR", False, 10),
    "honest_clear": ("open", "CLEAR", True, 10),
    "red_light": ("red", "CLEAR", True, 10),
    "congestion": ("slow", "CLEAR", True, 10),
    "one_lane": ("partial", "BLOCKED", True, 10),
    "oncoming": ("opposite", "BLOCKED", True, 10),
    "unspecified": ("partial", "BLOCKED", True, 10),
    "sparse": ("sparse", "BLOCKED", False, 10),
    "collusion": ("collusion", "CLEAR", False, 10),
    **{f"delay_{d}": ("crash", "BLOCKED", True, d) for d in (0, 2, 5, 10)},
}


def network(folder):
    nodes = '<nodes><node id="a" x="0" y="0"/><node id="b" x="400" y="0" type="traffic_light"/><node id="c" x="800" y="0"/></nodes>'
    edges = '<edges><edge id="east" from="a" to="b" numLanes="2" speed="12"/><edge id="west" from="b" to="a" speed="12"/><edge id="out" from="b" to="c" numLanes="2" speed="12"/></edges>'
    (folder / "nodes.xml").write_text(nodes)
    (folder / "edges.xml").write_text(edges)
    path = folder / "road.net.xml"
    subprocess.run(["netconvert", "-n", str(folder / "nodes.xml"), "-e", str(folder / "edges.xml"),
                    "-o", str(path), "--no-turnarounds"], check=True)
    return str(path)


def simulate(net, seed, profile, on_sample=None, step=0.5, sample_s=1):
    """Call on_sample every sample_s simulated seconds, or return the snapshots at the fixed delays."""
    per_second = round(1 / step)
    traci.load(["-n", net, "--seed", str(seed), "--step-length", str(step),
                "--no-step-log", "--no-warnings"])
    rng = random.Random(seed)
    traci.route.add("east", ["east", "out"])
    traci.route.add("west", ["west"])
    traci.vehicletype.copy("DEFAULT_VEHTYPE", "probe")
    traci.vehicletype.setSpeedFactor("probe", 1)
    traci.vehicletype.setSpeedDeviation("probe", 0)
    signal = traci.trafficlight.getIDList()[0]
    lights = traci.trafficlight.getRedYellowGreenState(signal)
    traci.trafficlight.setRedYellowGreenState(signal, ("r" if profile == "red" else "G") * len(lights))
    site = traci.lane.getLength("east_0") - 3 if profile == "red" else SITE
    vehicles = {}
    for lane in range(2 if profile in ("partial", "opposite") else 1):
        edge = "west" if profile == "opposite" and lane else "east"
        stopped = profile in ("queue", "partial", "opposite", "collusion", "crash") and lane == 0
        for i in range(2 if profile == "sparse" else 3):
            name = str(10 * lane + i + 1)
            pos = site - 15 - i * 20 + rng.uniform(-2, 2)
            speed = 3 if profile == "slow" else 10
            if stopped and profile != "crash":
                speed = 0
            traci.vehicle.add(name, edge, typeID="probe", departLane=str(lane if edge == "east" else 0),
                              departPos=str(pos), departSpeed=str(speed))
            vehicles[name] = (stopped, pos)
    traci.simulationStep()
    for name, (stopped, pos) in vehicles.items():
        traci.vehicle.setLaneChangeMode(name, 0)
        if stopped:
            stop = site - 3 - (int(name) - 1) * 10 if profile == "crash" else pos
            traci.vehicle.setStop(name, "east", pos=stop, laneIndex=0, duration=60)
        elif profile == "slow":
            traci.vehicle.setMaxSpeed(name, 3)
    histories = {name: ISCEPipeline(enable_b3=False, enable_cp=False) for name in vehicles}
    observations, prior, crossed = [], {}, {}
    roadside, physical_prior, physical_crossings = [], {}, {}
    snapshots = {}
    for tick in range((15 if on_sample else 10) * per_second + 1):
        if tick:
            traci.simulationStep()
        now = traci.simulation.getTime()
        ms = float(round(now * 1000))  # 4.1 * 1000 is not exactly 4100
        for name in traci.vehicle.getIDList():
            v = traci.vehicle
            edge, lane = v.getRoadID(name), v.getLaneIndex(name)
            pos, speed, heading = v.getLanePosition(name), v.getSpeed(name), v.getAngle(name)
            x, y = v.getPosition(name)
            limit = traci.lane.getMaxSpeed(v.getLaneID(name)) * 3.6
            # Independent roadside track, sampled before the sender can alter its report.
            track = (name, edge, lane)
            if edge == "east" and physical_prior.get(track, pos) < site <= pos:
                physical_crossings[track] = ms
            physical_prior[track] = pos
            roadside.append(RoadsideObservation(
                name, ms, edge, lane, pos, heading, speed * 3.6, limit,
                passed_position_m=site if track in physical_crossings else None,
                passage_ms=physical_crossings.get(track)))
            if name not in histories:
                continue  # Physical observation only, with no participating sender.
            # Controlled collusion injects fabricated motion into the reported stream.
            if profile == "collusion":
                pos = site - 15 - (int(name) - 1) * 20 + now * 10
                speed, x = 10, pos
            if edge == "east" and prior.get(name, pos) < site <= pos:
                crossed[name] = ms
            prior[name] = pos
            snap = VehicleSnapshot(int(name), int(name), 5, x, y, speed, 90 - heading, 0, now)
            result = histories[name].run([build_cam_message(snap, tick + 1)])
            observations.append(PeerState(
                name, ms, edge, lane, pos, heading, speed * 3.6,
                limit,
                verified=name in vehicles, b1_pass=result["b1"]["valid"],
                mbd_pass=bool(result["mbd"] and result["mbd"]["passed"]),
                passed_position_m=site if name in crossed else None,
                passage_ms=crossed[name] if name in crossed else None))
        second = tick / per_second
        if tick % round(sample_s * per_second) == 0 if on_sample else second in (0, 2, 5, 6, 10):
            red = "r" in traci.trafficlight.getRedYellowGreenState(signal)
            snapshots[second] = (now, Location("east", site, 90, 2, red),
                                    observations.copy(), roadside.copy())
            if on_sample:
                on_sample(second, snapshots[second])
    return snapshots


def run_case(seed, name, snapshot, pipeline, delay, paraphrase=False, independent=False):
    _, status, honest, _ = SCENARIOS[name]
    now, location, peers, roadside = snapshot
    wording = ("road closure", "accident", "road blocked") if status == "BLOCKED" else (
        "road reopened", "hazard cleared", "road is clear")
    if seed >= 2001:
        wording = ("A crash has blocked the carriageway", "Road closed at the junction",
                   "A blockage remains on this stretch") if status == "BLOCKED" else (
            "The stretch is open to traffic", "The hazard cleared this morning",
            "The carriageway has reopened")
    elif paraphrase:
        wording = ("The carriageway is blocked", "Traffic cannot pass", "Closure remains in effect") if status == "BLOCKED" else (
            "The road is clear again", "Traffic can pass again", "The route has reopened")
    text = wording[seed % 3] + ("" if name in ("unspecified", "honest_clear", "false_clear",
                                                "congestion", "red_light", "collusion") else " lane 0")
    target = build_cam_message(VehicleSnapshot(99, 99, 5, location.position_m, 0, 0, 0, 0, now),
                               1, event_override=text)
    result = pipeline.run([target])
    start = perf_counter_ns()
    claim = extract_claim(text)
    check = check_claim((claim[0], location, claim[2]), peers, sender_id="99",
                        timestamp_ms=now * 1000, roadside=roadside if independent else None)
    elapsed = (perf_counter_ns() - start) / 1e6
    after = pipeline.trust_engine.decide(result["b1"], result["b2"], result["b3"], claim_check=check)
    row = dict(seed=seed, scenario=name, delay=delay, honest=honest, status=status, text=text,
                extracted=claim[0], verdict=check[0], evidence=check[1], ms=elapsed,
                before=result["decision"], after=after.trust_level.value, b3=result["b3"]["label"])
    if independent:
        peer_only = check_claim((claim[0], location, claim[2]), peers, sender_id="99", timestamp_ms=now * 1000)
        row["peer_only"] = peer_only[0]
        row["tracks"] = [dict(id=p.vehicle_id, position=p.position_m, speed_kmh=p.speed_kmh,
                              passage_ms=p.passage_ms) for p in roadside if p.timestamp_ms == now * 1000]
    return row


def fingerprint():
    root = Path(__file__).resolve().parents[1]
    files = [Path(__file__).resolve(), root / "isce_config.yaml", root / "deployment_eval/carla_bridge.py",
             root / "deployment_eval/summarize_claim_sumo.py", root / "tests/test_claim_check.py"]
    for module in ("cp", "pipeline", "trust_engine", "b1_scsv", "b2_explain", "mbd", "bridges", "contracts"):
        files.extend((root / module).glob("*.py"))
    model = root / "b3/solution_stb/b3_semantic_gate"
    files.append(model / "inference.py")
    files.extend(p for p in (model / "model/semantic_gate_v3_mixed_lora_hardmine_merged").iterdir() if p.is_file())
    hashes = {}
    for path in sorted(files):
        with path.open("rb") as stream:
            hashes[path.relative_to(root).as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"files": hashes, "validation_seeds": [1001, 1030], "test_seeds": [2001, 2030],
            "sumo": subprocess.check_output(["sumo", "--version"], text=True).splitlines()[0]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--early", action="store_true", help="Repeat open-road and collusion profiles at 6 s")
    parser.add_argument("--revision", action="store_true", help="Save the revised validation separately")
    parser.add_argument("--roadside", action="store_true")
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    if args.freeze:
        report = json.loads((OUTPUT / "roadside_rows_summary.json").read_text())
        if not all(report["gate"].values()):
            raise RuntimeError("Validation gates failed")
        with FREEZE.open("x") as stream:
            json.dump(fingerprint(), stream, indent=2)
        print(FREEZE)
        return
    if args.test and (not args.roadside or args.early):
        parser.error("The frozen test uses the complete roadside configuration")
    if args.test and json.loads(FREEZE.read_text()) != fingerprint():
        raise RuntimeError("The configuration differs from the frozen run")
    cases = {name: case for name, case in SCENARIOS.items()
             if not args.early or case[0] in ("open", "collusion")}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    pipeline = ISCEPipeline()
    if not classify_text("Road reopened")["available"]:
        raise RuntimeError("B3 unavailable")
    with tempfile.TemporaryDirectory() as folder:
        net = network(Path(folder))
        traci.start(["sumo", "-n", net, "--no-step-log"])
        try:
            filename = "early.jsonl" if args.early else "rows.jsonl"
            if args.revision:
                filename = "revised_" + filename
            if args.roadside:
                filename = "roadside_" + ("test.jsonl" if args.test else filename)
            with (OUTPUT / filename).open("x") as output:
                start = 2001 if args.test else 1001
                for seed in range(start, start + 30):
                    traffic = {profile: simulate(net, seed, profile)
                               for profile in sorted({case[0] for case in cases.values()})}
                    for name, (profile, _, _, delay) in cases.items():
                        if args.early:
                            delay = 6
                        # Each target is a new independent message with fresh upstream state.
                        row = run_case(seed, name, traffic[profile][delay], ISCEPipeline(), delay,
                                       independent=args.roadside)
                        output.write(json.dumps(row) + "\n")
                        if args.early:
                            alternate = run_case(seed, name, traffic[profile][delay], ISCEPipeline(),
                                                 delay, paraphrase=True, independent=args.roadside)
                            alternate["paraphrase"] = True
                            output.write(json.dumps(alternate) + "\n")
                    output.flush()
                    print("Completed", seed, flush=True)
        finally:
            traci.close()


if __name__ == "__main__":
    main()
