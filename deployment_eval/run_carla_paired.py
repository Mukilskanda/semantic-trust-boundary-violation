"""Paired live CARLA evaluation on the same messages and physical trajectories."""

import argparse
from collections import Counter
import json
from pathlib import Path
import time

import numpy as np

from deployment_eval.carla_bridge import CarlaSession
from deployment_eval.carla_scenarios import SCENARIOS
from deployment_eval.carla_trace import evaluate_window, evaluation_config
from pipeline.b3_bridge import classify_text
from pipeline.orchestrator import ISCEPipeline
from simulation import llm_dispatcher


SEEDS = tuple(range(101, 1011, 101))
OUTPUT = Path(__file__).with_name("results") / "carla_paired"


def paired_window(baseline, candidate, window):
    original, elapsed, trace = evaluate_window(baseline, window)
    revised, revised_ms, _ = evaluate_window(candidate, window, defer_unverified_denm=True)
    if original["b3"] != revised["b3"] or original["b1"] != revised["b1"]:
        raise RuntimeError("Mismatched paired evidence")
    before, after = original["fusion"]["details"], revised["fusion"]["details"]
    if before.get("upstream_level") != after.get("upstream_level"):
        raise RuntimeError("Upstream decisions differ")
    action = llm_dispatcher(revised["final_trust_decision"], {"event": window[-1].get("event")})
    return {"before": original["decision"], "after": revised["decision"],
            "before_ms": elapsed, "after_ms": revised_ms, "trace": trace,
            "candidate_fusion": revised["fusion"], "receiver_action": action["decision"]}


def run_seed(seed, output, session):
    rows = []
    session.sim_time_s = 0.0
    session.tm.set_random_device_seed(seed)
    vehicles = session.spawn_traffic(8, seed=seed)
    if len(vehicles) != 8:
        raise RuntimeError("Expected eight vehicles")
    for _ in range(50):
        session.tick()
    baseline, candidate = ISCEPipeline(), ISCEPipeline()
    counters = {}
    for scenario in SCENARIOS:
        state = {}
        for tick in range(40):
            now = session.tick()
            window, truth = scenario["fn"](session, vehicles, now, 2000, counters, state)
            row = paired_window(baseline, candidate, window)
            row.update(seed=seed, scenario=scenario["name"], tick=tick, ground_truth=truth,
                       sim_time_s=now)
            rows.append(row)
    manifest = {"seed": seed, "map": session.world.get_map().name,
                "server": session.client.get_server_version(), "client": session.client.get_client_version(),
                "vehicles": [v.type_id for v in vehicles], "b3_config": evaluation_config()}
    path = output / f"seed_{seed}.json"
    path.write_text(json.dumps({"manifest": manifest, "rows": rows}, default=str), encoding="utf8")
    print("Saved", seed, flush=True)
    return rows


def summarize(rows):
    honest = [r for r in rows if r["ground_truth"] == "benign"]
    attacks = [r for r in rows if r["ground_truth"] != "benign"]
    def counts(group):
        return {k: dict(Counter(r[k] for r in group)) for k in ("before", "after")}
    seeds = sorted({r["seed"] for r in rows})
    per_seed = []
    for seed in seeds:
        benign = [r for r in honest if r["seed"] == seed]
        malicious = [r for r in attacks if r["seed"] == seed]
        per_seed.append({"seed": seed, "honest": counts(benign), "attacks": counts(malicious),
                         "rejection_delta": sum(r["after"] == "REJECT" for r in benign) / len(benign)
                         - sum(r["before"] == "REJECT" for r in benign) / len(benign)})
    deltas = np.array([r["rejection_delta"] for r in per_seed])
    samples = np.random.default_rng(42).choice(deltas, (10000, len(seeds)), replace=True)
    return {
        "seeds": seeds, "cases": len(rows), "per_seed": per_seed,
        "paired_rejection_delta_ci95": np.percentile(samples.mean(axis=1), [2.5, 97.5]).tolist(),
        "honest": counts(honest), "attacks": counts(attacks),
        "lost_attacks": sum(r["before"] != "ACCEPT" and r["after"] == "ACCEPT" for r in attacks),
        "rejections_to_caution": sum(r["before"] == "REJECT" and r["after"] == "CAUTION" for r in attacks),
        "attacks_forwarded": sum(r["receiver_action"] == "FORWARD_TO_LLM" for r in attacks),
        "honest_rejections_by_stage": dict(Counter(
            (r["trace"]["stages"]["fusion"]["details"].get("upstream_level", "fatal") + "/"
             + str(r["trace"]["stages"]["b3"]["risk_level"]))
            for r in honest if r["before"] == "REJECT")),
        "scenarios": {name: counts([r for r in rows if r["scenario"] == name])
                      for name in sorted({r["scenario"] for r in rows})},
        "p95_p99_ms": {key: np.percentile([r[key] for r in rows], [95, 99]).tolist()
                       for key in ("before_ms", "after_ms")},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", nargs="+", type=int, default=SEEDS)
    parser.add_argument("--port", type=int, default=2000)
    parser.add_argument("--tm-port", type=int, default=8000)
    args = parser.parse_args()
    evaluation_config()
    if not classify_text("V2X diagnostic")["available"]:
        raise RuntimeError("B3 unavailable")
    output = OUTPUT / str(time.time_ns())
    output.mkdir(parents=True)
    print(output, flush=True)
    rows = []
    import carla
    session = CarlaSession(town="Town01", fixed_delta_seconds=0.1, port=args.port, tm_port=args.tm_port)
    session.connect()
    if session.client.get_server_version() != "0.9.16":
        raise RuntimeError("Expected CARLA 0.9.16")
    for seed in args.seeds:
        batch = run_seed(seed, output, session)
        if len(batch) != 400:
            raise RuntimeError("Incomplete seed")
        rows.extend(batch)
        summary = summarize(rows)
        (output / "summary.json").write_text(json.dumps(summary, indent=2))
        print(seed, summary["honest"], summary["attacks"], summary["lost_attacks"], flush=True)
        replies = session.client.apply_batch_sync(
            [carla.command.DestroyActor(a.id) for a in session.actors], True)
        if any(reply.error for reply in replies):
            raise RuntimeError("Failed to remove seed actors")
        session.actors.clear()
    print("Completed", len(rows), "live windows")
    session.world.apply_settings(session._orig_settings)


if __name__ == "__main__":
    main()
