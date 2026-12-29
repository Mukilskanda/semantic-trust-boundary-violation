"""Time a cold start: a new process, from interpreter launch to its first decisions.

    python papers/revision/startup_time.py papers/revision/results/startup.json

Each repetition is a fresh process. The files are normally in the operating system's cache, so the
first start after a reboot takes longer than this.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WINDOWS = ROOT / "deployment_eval/results/carla_paired/1798482113312408000/seed_101.json"
MARK = "STARTUP "


def child(launched):
    marks = {"interpreter_s": time.time() - launched}
    begin = time.perf_counter()
    sys.path.insert(0, str(ROOT))
    from pipeline import b3_bridge
    from pipeline.orchestrator import ISCEPipeline
    marks["imports_s"] = time.perf_counter() - begin
    begin = time.perf_counter()
    pipeline = ISCEPipeline(enable_b3=True)
    marks["model_load_s"] = time.perf_counter() - begin
    windows = [row["trace"]["window"] for row in json.loads(WINDOWS.read_text())["rows"][:6]]
    decisions = []
    for window in windows:
        begin = time.perf_counter()
        if not pipeline.run(window, context="urban")["b3"]["available"]:
            raise SystemExit("B3 is unavailable")
        decisions.append((time.perf_counter() - begin) * 1000)
    predictor = b3_bridge._CLASSIFIER_INSTANCE.predictor
    device = str(predictor.device)
    if device.startswith("cuda"):
        import torch
        device = torch.cuda.get_device_name()
    marks["ready_s"] = sum(marks.values())
    print(MARK + json.dumps({**marks, "first_decisions_ms": decisions, "hardware": device,
                             "checkpoint": Path(predictor.model_path).name}), flush=True)


def main(output, repeats=5):
    runs = []
    for _ in range(repeats):
        done = subprocess.run([sys.executable, __file__, "--child", repr(time.time())],
                              capture_output=True, text=True, check=True, cwd=ROOT)
        runs.append(json.loads(next(l for l in done.stdout.splitlines() if l.startswith(MARK))[len(MARK):]))
        print(runs[-1], flush=True)
    Path(output).write_text(json.dumps({"runs": runs}, indent=2) + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "--child":
        child(float(sys.argv[2]))
    else:
        main(sys.argv[1])
