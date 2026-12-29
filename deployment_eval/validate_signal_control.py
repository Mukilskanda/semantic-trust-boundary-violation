"""Negative control: a red signal with a physically occupied downstream lane."""

import json
from pathlib import Path
import tempfile

import traci

from deployment_eval.carla_bridge import VehicleSnapshot, build_cam_message
from deployment_eval.validate_claim_sumo import OUTPUT, network, simulate
from deployment_eval.validate_receiver import observe_signal
from pipeline.orchestrator import ISCEPipeline
from pipeline.roadside_receiver import RoadsideReceiver


def run(net, seed):
    issued = []
    receiver = RoadsideReceiver(issued.append)
    trace = []

    def sample(tick, snapshot):
        now, site, peers, tracks = snapshot
        ms = now * 1000
        if tick == 0:
            traci.route.add("exit", ["out"])
            traci.vehicle.add("200", "exit", departPos="8", departSpeed="0", departLane="0")
        if tick == 1:
            traci.vehicle.setStop("200", "out", pos=12, laneIndex=0, duration=60)
        if tick == 10:
            target = build_cam_message(VehicleSnapshot(99, 99, 5, site.position_m, 0, 0, 0, 0, now),
                                       1, event_override="road is clear")
            result = ISCEPipeline().run([target.copy()], claim_peers=peers,
                                        claim_location=site, claim_roadside=tracks)
            response = receiver.receive(target, result, site, now_ms=ms)
            trace.append([ms, response["decision"]])
        if tick > 10 and issued:
            survey = observe_signal(site, ms)
            if not any(view.exit_occupied for view in survey.lanes):
                raise RuntimeError("Downstream obstruction missing from survey")
            answer = receiver.respond(issued[0].request_id, site, peers, tracks, now_ms=ms, survey=survey)
            trace.append([ms, answer["decision"]])
            if receiver.expire(ms):
                trace.append([ms, "TIMEOUT"])

    simulate(net, seed, "red", on_sample=sample)
    return {"seed": seed, "trace": trace}


def main():
    rows = []
    with tempfile.TemporaryDirectory() as folder:
        net = network(Path(folder))
        traci.start(["sumo", "-n", net, "--no-step-log"])
        try:
            for seed in range(5001, 5031):
                rows.append(run(net, seed))
        finally:
            traci.close()
    (OUTPUT / "signal_obstruction.json").write_text(json.dumps(rows, indent=2))
    assert all(r["trace"][0][1] == "REQUEST_CORROBORATION" and r["trace"][-1][1] == "TIMEOUT"
               and all(x[1] == "HOLD" for x in r["trace"][1:-1]) for r in rows)
    print(len(rows), "blocked exits held through expiry")


if __name__ == "__main__":
    main()
