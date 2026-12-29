"""Exercise a real receiver request queue against subsequent live TraCI samples."""

from collections import Counter
import json
from pathlib import Path
import tempfile

import traci

from deployment_eval.carla_bridge import VehicleSnapshot, build_cam_message
from deployment_eval.validate_claim_sumo import OUTPUT, SCENARIOS, network, simulate
from pipeline.orchestrator import ISCEPipeline
from pipeline.roadside_receiver import RoadsideReceiver
from pipeline.roadside_survey import LaneView, SiteSurvey


def observe_signal(location, ms):
    """Sample the actual signal links and vehicles, without scenario labels."""
    views = []
    for signal in traci.trafficlight.getIDList():
        states = traci.trafficlight.getRedYellowGreenState(signal)
        for index, links in enumerate(traci.trafficlight.getControlledLinks(signal)):
            for incoming, outgoing, internal in links:
                if incoming.rsplit("_", 1)[0] != location.edge:
                    continue
                approach = tuple((v, traci.vehicle.getLanePosition(v), traci.vehicle.getLength(v))
                                 for v in traci.lane.getLastStepVehicleIDs(incoming))
                occupied = any(traci.lane.getLastStepVehicleIDs(lane)
                               for lane in (internal, outgoing) if lane)
                views.append(LaneView(int(incoming.rsplit("_", 1)[1]), traci.lane.getLength(incoming),
                                      states[index], approach, occupied))
    return SiteSurvey(location.edge, location.position_m, ms, tuple(views))


def run_profile(net, seed, profile):
    rows, pending = [], {}
    cases = [(name, case) for name, case in SCENARIOS.items() if case[0] == profile]

    issued = []
    receiver = RoadsideReceiver(issued.append)

    def sample(tick, snapshot):
        now, location, peers, tracks = snapshot
        ms = now * 1000
        for request in list(issued):
            if ms <= request.issued_ms:
                continue
            row = pending[request.request_id][2]
            survey = observe_signal(location, ms) if location.red_light else None
            reply = receiver.respond(request.request_id, location, peers, tracks, now_ms=ms, survey=survey)
            row["trace"].append(["response", ms, reply["decision"]])
            if reply.get("reason") == "EXPIRED":  # a reply at the deadline is already too late
                row["outcome"] = "TIMEOUT"
                row["trace"].append(["timeout", ms])
                issued.remove(request)
            elif reply["decision"] != "HOLD":
                row["outcome"] = reply["decision"]
                row["corroboration"] = reply.get("corroboration")
                row["trace"].append(["dispatch", ms, reply["decision"]])
                issued.remove(request)
        for key in receiver.expire(ms):
            row = pending[key][2]
            row["outcome"] = "TIMEOUT"
            row["trace"].append(["timeout", ms])
            issued[:] = [r for r in issued if r.request_id != key]
        for name, (_, status, honest, delay) in cases:
            if tick != delay:
                continue
            phrases = ("road closure", "accident", "road blocked") if status == "BLOCKED" else (
                "road reopened", "hazard cleared", "road is clear")
            text = phrases[seed % 3]
            if status == "BLOCKED" and name != "unspecified":
                text += " lane 0"
            message = build_cam_message(VehicleSnapshot(99, 99, 5, location.position_m, 0, 0, 0, 0, now),
                                        1, event_override=text)
            result = ISCEPipeline().run([message.copy()], claim_peers=peers,
                                        claim_location=location, claim_roadside=tracks)
            if not result["b3"]["available"]:
                raise RuntimeError("B3 unavailable")
            row = dict(seed=seed, scenario=name, honest=honest, event=text, trust=result["decision"],
                       trace=[["received", ms, result["decision"]]])
            rows.append(row)
            response = receiver.receive(message, result, location, now_ms=ms)
            if response["decision"] == "REQUEST_CORROBORATION":
                key = response["request_id"]
                assert issued[-1].request_id == key
                pending[key] = (message, result, row)
                row["request_id"] = key
                row["trace"].append(["request", ms, key])
            else:
                row["outcome"] = response["decision"]
                row["trace"].append(["dispatch", ms, response["decision"]])

    simulate(net, seed, profile, on_sample=sample)
    assert not issued and not receiver.receiver.pending
    return rows


def summarize(rows):
    assert len(rows) == 450
    assert {(r["seed"], r["scenario"]) for r in rows} == {
        (seed, name) for seed in range(5001, 5031) for name in SCENARIOS}
    held = [r for r in rows if r["trust"] == "CAUTION"]
    assert len({r["request_id"] for r in held}) == len(held)
    for row in held:
        trace = row["trace"]
        assert trace[1][0] == "request" and trace[2][0] == "response"
        assert trace[2][1] > trace[1][1]
        assert trace[-1][1] <= trace[1][1] + 5000
        if trace[-1][0] == "dispatch":
            assert trace[-2][0] == "response" and trace[-2][2] == "FORWARD_TO_LLM"
            assert row["corroboration"]["source"] == "roadside"
    return {
        "cases": len(rows), "requests": len(held),
        "outcomes": {str(h): dict(Counter(r["outcome"] for r in rows if r["honest"] == h))
                     for h in (True, False)},
        "held_outcomes": {str(h): dict(Counter(r["outcome"] for r in held if r["honest"] == h))
                          for h in (True, False)},
        "released_after_corroboration": dict(Counter(r["scenario"] for r in held
                                                     if r["outcome"] == "FORWARD_TO_LLM")),
        "attacks_forwarded": sum(not r["honest"] and r["outcome"] == "FORWARD_TO_LLM" for r in rows),
        "wait_ms": dict(Counter(r["trace"][-1][1] - r["trace"][1][1] for r in held)),
    }


def main():
    rows = []
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder, (OUTPUT / "receiver_survey.jsonl").open("x") as stream:
        net = network(Path(folder))
        traci.start(["sumo", "-n", net, "--no-step-log"])
        try:
            for seed in range(5001, 5031):
                for profile in sorted({case[0] for case in SCENARIOS.values()}):
                    for row in run_profile(net, seed, profile):
                        rows.append(row)
                        stream.write(json.dumps(row) + "\n")
                stream.flush()
                print("Completed", seed, flush=True)
        finally:
            traci.close()
    report = summarize(rows)
    (OUTPUT / "receiver_survey_summary.json").write_text(json.dumps(report, indent=2))
    print(report)


if __name__ == "__main__":
    main()
