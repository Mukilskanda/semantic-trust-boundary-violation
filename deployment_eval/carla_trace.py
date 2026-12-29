"""Capture replayable CARLA inputs and decision stages outside the timed call."""

from copy import deepcopy
from time import perf_counter

from pipeline.b3_bridge import load_b3_config, resolve_model_path
from pathlib import Path


def evaluation_config():
    """Reject an unmaterialized model before connecting to the simulator."""
    config = load_b3_config()
    weights = Path(resolve_model_path(config["model_path"])) / "model.safetensors"
    if weights.exists():
        with weights.open("rb") as stream:
            if stream.read(40).startswith(b"version https://git-lfs.github.com/"):
                raise RuntimeError(f"CARLA evaluation requires actual model weights: {weights}")
    return config


def evaluate_window(pipeline, window, *, defer_unverified_denm=False):
    # Replay scenarios reuse messages. Keep cached validation out of new inputs.
    inputs = [{k: v for k, v in msg.items() if k != "_validation_assessment"}
              for msg in window]
    messages = deepcopy(inputs)
    semantic_trace = []
    start = perf_counter()
    result = pipeline.run(messages, context="urban", semantic_trace=semantic_trace,
                          defer_unverified_denm=defer_unverified_denm)
    wall_ms = (perf_counter() - start) * 1000
    if semantic_trace and not result["b3"]["available"]:
        raise RuntimeError(f"CARLA evaluation requires B3: {result['b3']['status']}")
    stages = {key: result[key] for key in ("b1", "mbd", "b2", "cp", "b3", "fusion")}
    trace = {"window": inputs, "semantic_inputs": semantic_trace, "stages": stages}
    return result, wall_ms, trace
