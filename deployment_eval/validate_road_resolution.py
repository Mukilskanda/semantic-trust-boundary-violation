"""Paired pipeline validation with fresh SUMO observations and isolated sender histories."""

from collections import Counter
import argparse
import json
from pathlib import Path
import tempfile

import traci

from deployment_eval.carla_bridge import VehicleSnapshot, build_cam_message
from deployment_eval.validate_claim_sumo import OUTPUT, SCENARIOS, network, simulate
from pipeline.orchestrator import ISCEPipeline


def evaluate(seed, name, snapshot, fresh, contextual=False, defer=False):
    _, status, honest, delay = SCENARIOS[name]
    now, location, peers, roadside = snapshot
    if fresh:
        phrases = ("Road is blocked", "The street is closed", "Traffic cannot pass") if status == "BLOCKED" else (
            "Road is open to traffic", "The route has reopened", "Traffic can pass again")
    else:
        phrases = ("road closure", "accident", "road blocked") if status == "BLOCKED" else (
            "road reopened", "hazard cleared", "road is clear")
    text = phrases[seed % 3]
    if name not in ("unspecified", "honest_clear", "false_clear", "congestion", "red_light", "collusion"):
        text += " lane 0"
    target = build_cam_message(VehicleSnapshot(99, 99, 5, location.position_m, 0, 0, 0, 0, now),
                               1, event_override=text)
    def run(resolve):
        return ISCEPipeline().run([target.copy()], context=None, claim_peers=peers,
                                  claim_location=location, claim_roadside=roadside,
                                  resolve_road_status=resolve and not contextual,
                                  contextual_b3=contextual and (defer or resolve),
                                  defer_unverified_status=defer and resolve)
    baseline, candidate = run(False), run(True)
    if not baseline["b3"]["available"] or not candidate["b3"]["available"] or (
            not contextual and baseline["b3"] != candidate["b3"]):
        raise RuntimeError("The paired comparison requires identical, available B3 evidence")
    original, revised = baseline["fusion"]["details"], candidate["fusion"]["details"]
    if original["upstream_level"] != revised["upstream_level"] or original["claim_check"] != revised["claim_check"]:
        raise RuntimeError("Upstream evidence changed")
    return dict(seed=seed, scenario=name, delay=delay, honest=honest, text=text,
                before=baseline["decision"], after=candidate["decision"],
                b3=baseline["b3"], upstream=original["upstream_level"],
                fused=original["fused_level"], claim=original["claim_check"],
                candidate_b3=candidate["b3"], deferred=revised.get("road_status_deferred", False),
                resolved="raw_b3" in candidate["b3"] if contextual else "road_status_resolution" in revised)


def summarize(rows, start):
    pairs = {(r["seed"], r["scenario"]) for r in rows}
    if len(rows) != 450 or pairs != {(s, name) for s in range(start, start + 30) for name in SCENARIOS}:
        raise ValueError("Incomplete or duplicate scenarios")
    honest = [r for r in rows if r["honest"]]
    attacks = [r for r in rows if not r["honest"]]
    rejected = [r for r in honest if r["before"] == "REJECT"]
    return {
        "cases": len(rows),
        "honest": {k: dict(Counter(r[k] for r in honest)) for k in ("before", "after")},
        "attacks": {k: dict(Counter(r[k] for r in attacks)) for k in ("before", "after")},
        "lost_attacks": sum(r["before"] != "ACCEPT" and r["after"] == "ACCEPT" for r in attacks),
        "changed_attacks": sum(r["before"] != r["after"] for r in attacks),
        "lost_b3_attacks": sum(r["b3"]["label"] == "MALICIOUS" and r["candidate_b3"]["label"] == "BENIGN"
                               for r in attacks),
        "benign_b3_alerts": {key: sum(r[key]["label"] == "MALICIOUS" for r in honest)
                             for key in ("b3", "candidate_b3")},
        "rejection_stages": dict(Counter("/".join((r["upstream"], r["fused"], r["b3"]["risk_level"]))
                                         for r in rejected)),
        "remaining_rejections": dict(Counter(r["scenario"] for r in honest if r["after"] == "REJECT")),
        "resolved": sum(r["resolved"] for r in rows),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fresh", action="store_true")
    parser.add_argument("--contextual", action="store_true")
    parser.add_argument("--defer", action="store_true")
    parser.add_argument("--follow-up", action="store_true")
    args = parser.parse_args()
    start = 3001 if args.fresh else 1001
    filename = "resolution_fresh" if args.fresh else "resolution_validation"
    if args.contextual:
        from pipeline import roadside_b3
        from b3_eval.v25_finetune.train_roadside import DATA
        roadside_b3.MODEL = DATA / "head.json"
        filename = "contextual_fresh" if args.fresh else "contextual_validation"
    if args.defer:
        filename = "defer_fresh" if args.fresh else "defer_validation"
    if args.follow_up:
        if not args.defer:
            parser.error("--follow-up requires --defer")
        filename = "defer_followup"
        start = 4001
    path = OUTPUT / (filename + ".jsonl")
    rows = []
    with tempfile.TemporaryDirectory() as folder, path.open("x") as stream:
        net = network(Path(folder))
        traci.start(["sumo", "-n", net, "--no-step-log"])
        try:
            for seed in range(start, start + 30):
                profiles = {profile: simulate(net, seed, profile)
                            for profile in sorted({case[0] for case in SCENARIOS.values()})}
                for name, (profile, _, _, delay) in SCENARIOS.items():
                    row = evaluate(seed, name, profiles[profile][delay], args.fresh,
                                   args.contextual or args.defer, args.defer)
                    rows.append(row)
                    stream.write(json.dumps(row) + "\n")
                stream.flush()
                print("Completed", seed, flush=True)
        finally:
            traci.close()
    report = summarize(rows, start)
    (OUTPUT / (filename + "_summary.json")).write_text(json.dumps(report, indent=2))
    print(report)


if __name__ == "__main__":
    main()
