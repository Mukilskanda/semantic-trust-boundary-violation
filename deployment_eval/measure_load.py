"""Single-worker, fixed-rate replay of real CARLA windows with queue delay."""
from copy import deepcopy
import json
from pathlib import Path
from time import perf_counter, sleep

import numpy as np

from pipeline import b3_bridge
from pipeline.orchestrator import ISCEPipeline
from simulation import llm_dispatcher


def measure(rows, rate, batch_templates=False):
    pipeline = ISCEPipeline()
    predictor = b3_bridge._CLASSIFIER_INSTANCE.predictor
    predictor.cache_clear()
    inputs = [deepcopy(row["trace"]["window"]) for row in rows]
    service, end_to_end = [], []
    start = perf_counter()
    for index, window in enumerate(inputs):
        arrival = start + index / rate
        wait = arrival - perf_counter()
        if wait > 0:
            sleep(wait)
        begin = perf_counter()
        r = pipeline.run(window, context="urban", defer_unverified_denm=True, batch_templates=batch_templates)
        action = llm_dispatcher(r["final_trust_decision"], {"event": window[-1].get("event")})
        finish = perf_counter()
        if (not r["b3"]["available"] or action["decision"] != rows[index]["receiver_action"]
                or r["decision"] != rows[index]["after"]):
            raise ValueError("Replay differs from the archived paired run")
        service.append((finish - begin) * 1000)
        end_to_end.append((finish - arrival) * 1000)
    return dict(offered_per_s=rate, completed=len(rows), achieved_per_s=len(rows) / (finish - start),
                service_ms=np.percentile(service, [50, 95, 99]).tolist(),
                arrival_to_decision_ms=np.percentile(end_to_end, [50, 95, 99]).tolist(),
                over_100ms=sum(t > 100 for t in end_to_end), service_samples=service,
                arrival_to_decision_samples=end_to_end)


def main(output, batch_templates=False):
    folder = Path(__file__).parent / "results/carla_paired/1798482113312408000"
    rows = json.loads((folder / "seed_101.json").read_text())["rows"]
    reports = []
    for rate in (5, 10, 20, 100, 460):
        result = measure(rows, rate, batch_templates)
        reports.append(result)
        print({k: v for k, v in result.items() if not k.endswith("samples")}, flush=True)
    predictor = b3_bridge._CLASSIFIER_INSTANCE.predictor
    hardware = str(predictor.device)
    if predictor.device.type == "cuda":
        import torch
        hardware = torch.cuda.get_device_name(predictor.device)
    with output.open("x", encoding="utf8") as stream:
        json.dump({"checkpoint": Path(predictor.model_path).name, "hardware": hardware, "reports": reports},
                  stream, indent=2)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--batch-templates", action="store_true")
    args = parser.parse_args()
    main(args.output, args.batch_templates)
