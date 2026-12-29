"""Replay honest SUMO traffic through the final pipeline and compute queueing for one worker.

    python papers/revision/sumo_queue.py papers/revision/results/sumo_queue.json

Service time is measured message by message. Waiting time follows from those measurements and the
trace's own timestamps (first come, first served), so no real-time sleeping is needed. Network and
corroboration delays are excluded.
"""
import json
import sys
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

DEADLINE_MS = 100


def queue(arrivals, service):
    """Arrival-to-decision delay per message and the largest number in the system."""
    finish, free, backlog = [], 0.0, 0
    for arrival, work in zip(arrivals, service):
        free = max(free, arrival) + work
        finish.append(free)
        backlog = max(backlog, sum(done > arrival for done in finish))
    return [done - arrival for done, arrival in zip(finish, arrivals)], backlog


def measure(events, batch_templates):
    from deployment_eval.run_deployment_evaluation import WINDOW_SIZE, make_flat_message
    from pipeline import b3_bridge
    from pipeline.orchestrator import ISCEPipeline
    pipeline = ISCEPipeline(enable_b3=True)
    predictor = b3_bridge._CLASSIFIER_INSTANCE.predictor
    warmup = [make_flat_message(*event) for event in events[:WINDOW_SIZE]]
    ISCEPipeline(enable_b3=True).run(warmup, context="urban", batch_templates=batch_templates)
    predictor.cache_clear()
    window, service, decisions = [], [], Counter()
    for event in events:
        window = (window + [make_flat_message(*event)])[-WINDOW_SIZE:]
        begin = perf_counter()
        result = pipeline.run(list(window), context="urban", batch_templates=batch_templates)
        service.append((perf_counter() - begin) * 1000)
        if not result["b3"]["available"]:
            raise SystemExit("B3 is unavailable")
        decisions[result["decision"]] += 1
    delays, backlog = queue([event[0] * 1000 for event in events], service)
    span = events[-1][0] - events[0][0]
    return {"messages": len(events), "offered_per_s": round(len(events) / span, 1),
            "capacity_per_s": round(1000 * len(events) / sum(service), 1),
            "service_ms_p50_p95_p99": np.percentile(service, [50, 95, 99]).round(1).tolist(),
            "delay_ms_p50_p95_p99": np.percentile(delays, [50, 95, 99]).round(1).tolist(),
            "missed_100ms": sum(delay > DEADLINE_MS for delay in delays), "max_backlog": backlog,
            "decisions": dict(decisions)}, str(predictor.device), Path(predictor.model_path).name


def main(output, count=1000):
    import torch
    from deployment_eval.run_deployment_evaluation import FCD_PATH, iter_fcd_events
    events = list(iter_fcd_events(FCD_PATH))
    per_step = Counter(event[0] for event in events)
    peak_time = max(per_step, key=per_step.get)
    peak = next(i for i, event in enumerate(events) if event[0] == peak_time)
    peak = min(peak, len(events) - count)
    report = {}
    for name, part in (("start", events[:count]), ("peak", events[peak:peak + count])):
        for mode in ("serial", "batched"):
            result, device, checkpoint = measure(part, mode == "batched")
            report[f"{name}_{mode}"] = result
            print(name, mode, result, flush=True)
    accelerator = torch.accelerator.current_accelerator() if torch.accelerator.is_available() else None
    hardware = torch.cuda.get_device_name() if accelerator and accelerator.type == "cuda" else device
    Path(output).write_text(json.dumps({"checkpoint": checkpoint, "hardware": hardware, **report}, indent=2) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
