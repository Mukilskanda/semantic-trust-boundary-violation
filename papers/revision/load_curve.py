"""Batch B3 across waiting messages, and find the highest load one worker can keep up with.

    python papers/revision/load_curve.py check  OUT.json
    python papers/revision/load_curve.py traces OUT.json
    python papers/revision/load_curve.py curve  OUT.json {honest,claims} {serial,templates,messages}

The worker takes every message that is waiting, up to a limit, and may wait a bounded time for more. It renders
their scene texts, scores them in one B3 batch and then runs the unchanged pipeline message by message in order
of arrival, so every sender's history grows exactly as it does serially. The B3 cache is emptied between batches.

Work is measured on this machine. Waiting follows from those measurements and the arrival times, so nothing
sleeps. Network and corroboration delays are excluded. Nothing else may run while this measures.
"""
import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter

from run_benchmarks import predictor_for, v25b_message  # also puts the repository on sys.path

import numpy as np
import torch
from b3.solution_stb.b3_semantic_gate.inference import _generate_tta_variants
from check_overlap import find
from deployment_eval.run_deployment_evaluation import FCD_PATH, WINDOW_SIZE, iter_fcd_events, make_flat_message
from pipeline.b3_bridge import mark_context
from pipeline.orchestrator import ISCEPipeline
from pipeline.synthesizer import TemplateStyle, synthesize_message
from simulation.llm_dispatcher import llm_dispatcher
from text_baseline import read

DEADLINE_MS, EXPIRED_MS = 100, 5000
RATES = (2, 5, 8, 10, 12, 15, 20, 30, 40, 60)
MODES = {"serial": (1, 0, False), "templates": (1, 0, True), "messages": (16, 30, True)}  # limit, wait in ms, batched


def sumo_windows(part, count):
    """The honest trace at its start or its busiest second, with each message's arrival in ms."""
    events = list(iter_fcd_events(FCD_PATH))
    per_step = Counter(e[0] for e in events)
    first = 0 if part == "start" else next(i for i, e in enumerate(events) if e[0] == max(per_step, key=per_step.get))
    first = min(first, len(events) - count)
    messages = [make_flat_message(*e) for e in events[first:first + count]]
    return [(m["timestamp"], messages[max(0, i + 1 - WINDOW_SIZE):i + 1]) for i, m in enumerate(messages)]


def claim_windows(count):
    """Honest and misleading v2.5b claims in equal number. Arrival times are set by the caller."""
    rng, rows = random.Random(42), read(find("data/stbv_bench/v25b/stbv_bench_v25b.jsonl"), 10098)
    chosen = [r for label in (0, 1) for r in rng.sample([r for r in rows if r["label"] == label], count // 2)]
    rng.shuffle(chosen)
    return [(0.0, [v25b_message(i, r["text"])]) for i, r in enumerate(chosen)], [r["label"] for r in chosen]


class Worker:
    def __init__(self, predictor, templates):
        self.predictor, self.templates = predictor, templates
        self.pipeline = ISCEPipeline(enable_b3=True)
        self.direct = predictor._predict_probs

    def run(self, windows):
        """Process waiting messages. Returns the ms at which each was finished, and the outcomes."""
        self.predictor.cache_clear()
        begin, done, outcomes = perf_counter(), [], []
        if len(windows) > 1:
            texts = {v: None for window in windows for style in TemplateStyle
                     for scene in [synthesize_message(window, {}, "urban", template=style)]
                     for v in _generate_tta_variants(mark_context(scene["text"], scene))}
            order = sorted(texts, key=len)
            scores = dict(zip(order, self.direct(order, 32)))
            # A text that was not prepared is scored directly, so a mistake here can cost time but not change a result.
            self.predictor._predict_probs = lambda batch, batch_size=32: (
                [scores[t] for t in batch] if all(t in scores for t in batch) else self.direct(batch, batch_size))
        try:
            for window in windows:
                result = self.pipeline.run([dict(m) for m in window], context="urban", batch_templates=self.templates)
                if not result["b3"]["available"]:
                    raise SystemExit("B3 is unavailable")
                event = {"event": window[-1].get("event") or "REPORT"}
                action = llm_dispatcher(result["final_trust_decision"], event)["decision"]
                done.append((perf_counter() - begin) * 1000)
                outcomes.append((result["decision"], action, result["b3"]["p_malicious"]))
        finally:
            self.predictor._predict_probs = self.direct
        return done, outcomes


def replay(arrivals, limit, wait_ms, work):
    """One worker in virtual time. work(first, last) returns when each message of a batch is finished, in ms."""
    free, first, delays, queued, batches = 0.0, 0, [], [], []
    finish = []
    while first < len(arrivals):
        start = max(free, arrivals[first])
        full = arrivals[first + limit - 1] if first + limit <= len(arrivals) else float("inf")
        if full > start:  # wait for more, but never longer than wait_ms after the first arrival
            start = max(start, min(full, arrivals[first] + wait_ms))
        last = first
        while last < len(arrivals) and last - first < limit and arrivals[last] <= start:
            last += 1
        done = work(first, last)
        finish += [start + d for d in done]
        delays += [start + d - a for d, a in zip(done, arrivals[first:last])]
        queued += [start - a for a in arrivals[first:last]]
        batches.append(last - first)
        free, first = start + done[-1], last
    arrived, finished = np.asarray(arrivals), np.sort(finish)
    backlog = np.searchsorted(arrived, arrived, side="right") - np.searchsorted(finished, arrived, side="right")
    return delays, queued, batches, int(backlog.max())


def measure(predictor, windows, arrivals, mode, known=None):
    """known holds the measured work of each message. Without batching it does not depend on the arrival rate."""
    limit, wait_ms, templates = MODES[mode]
    worker, outcomes, busy = Worker(predictor, templates), [], []

    def work(first, last):
        if known:
            busy.append(known[first])
            return [known[first]]
        done, found = worker.run([w for _, w in windows[first:last]])
        outcomes.extend(found)
        busy.append(done[-1])
        return done

    delays, queued, batches, backlog = replay(arrivals, limit, wait_ms, work)
    half = len(delays) // 2
    span = (arrivals[-1] - arrivals[0]) / 1000
    def points(values):
        return np.percentile(values, [50, 95, 99]).round(1).tolist()
    return {"messages": len(windows), "offered_per_s": round((len(windows) - 1) / span, 1),
            "capacity_per_s": round(1000 * len(windows) / sum(busy), 1),
            "service_ms_per_batch_p50_p95_p99": points(busy), "queue_ms_p50_p95_p99": points(queued),
            "arrival_to_dispatch_ms_p50_p95_p99": points(delays),
            "over_100_ms": sum(d > DEADLINE_MS for d in delays), "over_5_s": sum(d > EXPIRED_MS for d in delays),
            "dropped": 0, "max_backlog": backlog, "mean_batch": round(float(np.mean(batches)), 2),
            # A stable queue does not grow: the second half waits no longer than the first, within one service time.
            "stable": bool(np.mean(queued[half:]) <= np.mean(queued[:half]) + np.median(busy)),
            "decisions": dict(Counter(o[0] for o in outcomes))}, outcomes, busy


def compare(outcomes, serial):
    moved = [(a, b) for a, b in zip(serial, outcomes, strict=True) if a[:2] != b[:2]]
    return {"different_decisions_or_actions": len(moved), "examples": moved[:5],
            "largest_probability_change": max(abs(a[2] - b[2]) for a, b in zip(serial, outcomes))}


def warm(predictor, windows):
    for mode in MODES:
        Worker(predictor, MODES[mode][2]).run([w for _, w in windows[:MODES[mode][0]]])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("study", choices=("check", "traces", "curve"))
    parser.add_argument("output", type=Path)
    parser.add_argument("workload", nargs="?", choices=("honest", "claims"))
    parser.add_argument("mode", nargs="?", choices=MODES)
    parser.add_argument("--count", type=int, default=400)
    args = parser.parse_args()
    if (args.study == "curve") != bool(args.mode):
        parser.error("curve, and only curve, needs a workload and a mode")
    started = perf_counter()
    predictor, settings = predictor_for(None, None, None)
    report = {**settings, "hardware": torch.cuda.get_device_name() if torch.cuda.is_available() else "CPU",
              "model_load_s": round(perf_counter() - started, 2)}
    cold = sumo_windows("start", args.count)
    report["first_message_ms"] = round(Worker(predictor, False).run([cold[0][1]])[0][0], 1)
    warm(predictor, cold)
    if args.study == "check":  # the same messages in every mode, all waiting at once
        for name, (windows, *_) in {"honest": (cold,), "claims": claim_windows(args.count)}.items():
            found = {mode: measure(predictor, windows, [float(i) * 1e-6 for i in range(len(windows))], mode)[:2]
                     for mode in MODES}
            report[name] = {mode: {"capacity_per_s": r["capacity_per_s"], "decisions": r["decisions"],
                                   "against_serial": compare(o, found["serial"][1])} for mode, (r, o) in found.items()}
    elif args.study == "traces":
        for part in ("start", "peak"):
            windows = sumo_windows(part, args.count)
            report[part] = {mode: measure(predictor, windows, [a for a, _ in windows], mode)[0] for mode in MODES}
    else:
        windows = cold if args.workload == "honest" else claim_windows(args.count)[0]
        report.update(workload=args.workload, mode=args.mode, rates={})
        known = None
        for rate in RATES:
            result, _, busy = measure(predictor, windows, [1000 * i / rate for i in range(len(windows))], args.mode, known)
            known = busy if MODES[args.mode][0] == 1 else None
            report["rates"][rate] = result
            print(args.workload, args.mode, rate, result["arrival_to_dispatch_ms_p50_p95_p99"], result["stable"], flush=True)
            if result["over_100_ms"] == len(windows) and not result["stable"]:
                break
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "rates"}, indent=1))


if __name__ == "__main__":
    main()
