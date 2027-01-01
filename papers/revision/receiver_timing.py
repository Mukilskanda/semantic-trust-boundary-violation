"""Compare how often the SUMO receiver looks for evidence, on the same traffic.

    python papers/revision/receiver_timing.py run OUT.jsonl --seeds 9001 9030 [--step 0.1]
    python papers/revision/receiver_timing.py summary OUT.json ROWS.jsonl [ROWS.jsonl ...]

Needs sumo and netconvert on PATH. Every arm gets the same message, first decision and traffic, so the arms
are paired. The five-second deadline does not change. Each row also records the first time at which the
receiver's own check would have released the report, looking at every simulation step up to 15.5 s. That
separates evidence that was sampled too late from evidence that never became sufficient.

The archived studies use 0.5 s steps. With --step 0.1 SUMO refuses some crash stops, because the first car can no
longer brake in time. Those seeds are written as refused and counted in the summary.
"""
import argparse
import json
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from run_benchmarks import predictor_for  # also puts the repository on sys.path

import numpy as np
import traci
from deployment_eval import validate_claim_sumo as claims
from deployment_eval.carla_bridge import VehicleSnapshot, build_cam_message  # message format only
from deployment_eval.validate_receiver import observe_signal
from pipeline.orchestrator import ISCEPipeline
from pipeline.roadside_receiver import RoadsideReceiver

# The archived 15 scenarios and one with a vehicle standing just behind the red light.
SCENARIOS = {**claims.SCENARIOS, "blocked_exit": ("blocked_exit", "CLEAR", False, 10)}
WAIT_MS = 5000


def arms(step):
    """Name: (sampling period in ms, replies are sent twice, observations stop at the request)."""
    periods = [1000, 500] + ([100] if step == 0.1 else [])
    fastest = periods[-1]
    return {**{f"{p} ms": (p, False, False) for p in periods},
            "duplicate": (fastest, True, False), "stale": (fastest, False, True)}


def wording(name, status, seed):
    if name == "blocked_exit":
        return "road is clear"  # the only wording that the signal survey may release
    phrases = ("road closure", "accident", "road blocked") if status == "BLOCKED" else (
        "road reopened", "hazard cleared", "road is clear")
    return phrases[seed % 3] + (" lane 0" if status == "BLOCKED" and name != "unspecified" else "")


def run_profile(net, seed, profile, step):
    rows, waiting = [], []
    cases = [(name, case) for name, case in SCENARIOS.items() if case[0] == profile]

    def sample(second, snapshot):
        now, location, peers, tracks = snapshot
        ms = float(round(now * 1000))
        if profile == "blocked_exit" and second == 0:
            traci.route.add("exit", ["out"])
            traci.vehicle.add("200", "exit", departPos="8", departSpeed="0", departLane="0")
        if profile == "blocked_exit" and second == step:
            traci.vehicle.setStop("200", "out", pos=12, laneIndex=0, duration=60)
        survey = observe_signal(location, ms) if location.red_light and waiting else None
        for case in list(waiting):
            row, receivers = case
            waited = round(ms - row["requested_ms"])
            for arm, (receiver, key) in receivers.items():
                period, twice, frozen = arms(step)[arm] if arm != "oracle" else (1, False, False)
                if arm in row["outcome"] or waited % period:
                    continue
                seen = [p for p in peers if not frozen or p.timestamp_ms <= row["requested_ms"]]
                own = [t for t in tracks if not frozen or t.timestamp_ms <= row["requested_ms"]]
                view = None if frozen else survey
                replies = [receiver.respond(key, location, seen, own, now_ms=ms, survey=view)
                           for _ in range(1 + twice)]
                forwards = sum(r["decision"] == "FORWARD_TO_LLM" for r in replies)
                if forwards:
                    row["outcome"][arm] = ["RELEASED", waited, forwards]
                elif replies[0]["decision"] not in ("HOLD", "IGNORE"):
                    raise RuntimeError(f"Unexpected reply {replies[0]}")
                elif replies[0].get("reason") == "EXPIRED" or receiver.expire(ms):
                    row["outcome"][arm] = ["TIMEOUT", waited, 0]
        for name, (_, status, honest, delay) in cases:
            if second != delay:
                continue
            text = wording(name, status, seed)
            message = build_cam_message(VehicleSnapshot(99, 99, 5, location.position_m, 0, 0, 0, 0, now),
                                        1, event_override=text)
            result = ISCEPipeline().run([message.copy()], claim_peers=peers, claim_location=location,
                                        claim_roadside=tracks)
            if not result["b3"]["available"]:
                raise RuntimeError("B3 unavailable")
            row = dict(seed=seed, scenario=name, honest=honest, event=text, trust=result["decision"],
                       upstream=result["fusion"]["details"].get("upstream_level"), requested_ms=ms, outcome={})
            rows.append(row)
            receivers = {}
            for arm in [*arms(step), "oracle"]:
                receiver = RoadsideReceiver(lambda request: None,
                                            timeout_ms=60000 if arm == "oracle" else WAIT_MS)
                reply = receiver.receive(message, result, location, now_ms=ms)
                if "request_id" in reply:
                    receivers[arm] = receiver, reply["request_id"]
            if receivers:
                waiting.append((row, receivers))

    claims.simulate(net, seed, "red" if profile == "blocked_exit" else profile, on_sample=sample,
                    step=step, sample_s=step)
    for row, receivers in waiting:
        assert all(arm in row["outcome"] for arm in receivers if arm != "oracle"), row
    return rows


def summarize(rows):
    refused = {(r["seed"], r["refused"]) for r in rows if "refused" in r}
    rows = [r for r in rows if "refused" not in r]
    keys = [(r["seed"], r["scenario"]) for r in rows]
    assert len(set(keys)) == len(keys), "a case appears twice"
    seeds = {seed for seed, _ in keys}
    assert set(keys) == {(s, name) for s in seeds for name, case in SCENARIOS.items()
                         if (s, case[0]) not in refused}, "cases are missing"
    held = [r for r in rows if r["outcome"]]
    names = [a for a in held[0]["outcome"] if a != "oracle"]
    report = {"cases": len(rows), "seeds": [min(seeds), max(seeds)],
              "refused_by_sumo": sorted(refused), "arms": {}}
    for arm in names:
        part = {}
        for honest in (True, False):
            group = [r for r in rows if r["honest"] == honest]
            waits = [r["outcome"][arm][1] for r in group if r["outcome"].get(arm, [0])[0] == "RELEASED"]
            count = Counter(r["outcome"][arm][0] if r["outcome"] else
                            {"ACCEPT": "FORWARDED_AT_ONCE", "REJECT": "REJECTED"}[r["trust"]] for r in group)
            part["honest" if honest else "attack"] = {
                "reports": len(group), **count,
                "release_wait_ms_p50_max": [float(np.median(waits)), max(waits)] if waits else None}
        part["false_forwards"] = sum(part["attack"].get(k, 0) for k in ("RELEASED", "FORWARDED_AT_ONCE"))
        part["released_more_than_once"] = sum(r["outcome"][arm][2] > 1 for r in held)
        report["arms"][arm] = part
    report["by_scenario"] = {}
    groups = defaultdict(list)
    for row in held:
        groups[row["scenario"], row["event"]].append(row)
    for (scenario, event), group in sorted(groups.items()):
        ready = sorted(r["outcome"]["oracle"][1] for r in group if "oracle" in r["outcome"])
        report["by_scenario"][f"{scenario} | {event}"] = {
            "honest": group[0]["honest"], "held": len(group),
            "released": {a: sum(r["outcome"][a][0] == "RELEASED" for r in group) for a in names},
            "evidence_ever_sufficient": len(ready),
            "first_sufficient_ms_min_median_max": [ready[0], float(np.median(ready)), ready[-1]] if ready else None}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("output", type=Path)
    run.add_argument("--seeds", type=int, nargs=2, required=True, metavar=("FIRST", "LAST"))
    run.add_argument("--step", type=float, choices=(0.5, 0.1), default=0.5)
    summary = commands.add_parser("summary")
    summary.add_argument("output", type=Path)
    summary.add_argument("rows", type=Path, nargs="+")
    args = parser.parse_args()
    if args.command == "summary":
        rows = [json.loads(line) for path in args.rows for line in path.open(encoding="utf-8")]
        report = summarize(rows)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report["arms"], indent=1))
        return
    predictor_for(None, None, None)
    with tempfile.TemporaryDirectory() as folder, args.output.open("x", encoding="utf-8") as stream:
        net = claims.network(Path(folder))
        traci.start(["sumo", "-n", net, "--no-step-log"])
        try:
            for seed in range(args.seeds[0], args.seeds[1] + 1):
                for profile in sorted({case[0] for case in SCENARIOS.values()}):
                    try:
                        rows = run_profile(net, seed, profile, args.step)
                    except traci.exceptions.TraCIException as error:
                        if args.step == 0.5 or "too close to brake" not in str(error):
                            raise
                        rows = [{"seed": seed, "refused": profile}]
                    for row in rows:
                        stream.write(json.dumps(row) + "\n")
                stream.flush()
                print("Completed", seed, flush=True)
        finally:
            traci.close()


if __name__ == "__main__":
    main()
