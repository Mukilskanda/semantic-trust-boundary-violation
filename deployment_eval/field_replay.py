"""Replay V2X-Seq motion claims through the actual trust engine and dispatcher."""
from collections import Counter
import json
from pathlib import Path

from b3_eval.v25_finetune.field_data import DATA
from cp.motion_claim import MotionObservation
from deployment_eval.carla_bridge import VehicleSnapshot, build_cam_message
from pipeline.orchestrator import ISCEPipeline
from simulation.llm_dispatcher import llm_dispatcher


def replay(split):
    rows = [json.loads(l) for l in (DATA / f"{split}.jsonl").open(encoding="utf8")]
    rows = [r for r in rows if r["source"] == "V2X-Seq"]
    results = []
    for r in rows:
        # Transport envelope is synthetic. The speed, position and claim
        # evidence are drawn from the roadside view, never the reference view.
        x, y = r["end"]
        snapshot = VehicleSnapshot(1, 2001, 5, x - 417000, y - 4731000, r["roadside_m"], 0, 0, 5)
        msg = build_cam_message(snapshot, 1, event_override=r["claim"])
        msg["source"] = "v2x_seq_replay"
        track = MotionObservation(4000, 5000, tuple(r["start"]), tuple(r["end"]))
        trace = []
        result = ISCEPipeline().run([msg], motion_observation=track, semantic_trace=trace)
        if not result["b1"]["valid"] or not result["b3"]["available"]:
            raise RuntimeError("Incomplete replay")
        if not trace or not all(t["input"]["text"].startswith(r["text"]) for t in trace):
            raise RuntimeError("B3 did not receive the observation")
        action = llm_dispatcher(result["final_trust_decision"], {"event": r["claim"]})
        results.append(dict(pair=r["pair"], label=r["label"], decision=result["decision"],
                            action=action["decision"], check=result["fusion"]["details"]["claim_check"][0],
                            probability=result["b3"]["p_malicious"]))
    totals = {str(label): dict(Counter(r["action"] for r in results if r["label"] == label))
              for label in (0, 1)}
    summary = dict(windows=len(results), outcomes=totals, rows=results)
    # Keep the original field results immutable when replaying a later policy.
    with (DATA / f"{split}_replay.json").open("x", encoding="utf8") as output:
        json.dump(summary, output, indent=2)
    print(totals)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["validation", "test"])
    replay(parser.parse_args().split)
