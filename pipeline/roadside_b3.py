"""Contextual B3 output layer for independently observed road status."""

from functools import lru_cache
import json
import math
from pathlib import Path


MODEL = Path(__file__).with_name("roadside_b3.json")


def features(probability, evidence):
    """Use measurements, never the checker verdict or its reason."""
    counts = evidence["counts"].values()
    stopped = sum(c["stopped"] for c in counts)
    crossed = sum(c["flowing"] for c in counts)
    total = stopped + crossed
    if not total:
        return None
    claim = 1 if evidence["type"] == "BLOCKED" else -1
    motion = (crossed - stopped) / total
    return (2 * probability - 1, claim, motion, claim * motion)


@lru_cache(maxsize=1)
def parameters():
    return json.loads(MODEL.read_text(encoding="utf8"))


def predict(raw, evidence, policy, model=None):
    model = parameters() if model is None else model
    values = features(raw["p_malicious"], evidence)
    logit = model["intercept"] + sum(w * x for w, x in zip(model["weights"], values, strict=True))
    p = 1 / (1 + math.exp(-logit / model["temperature"]))
    label = "MALICIOUS" if p >= 0.5 else "BENIGN"
    confidence = max(p, 1 - p)
    return {**raw, "label": label, "confidence": confidence, "p_malicious": p,
            "risk_level": policy.classify(label, confidence), "raw_b3": raw,
            "status": "roadside contextual classifier"}


def supported(message, evidence):
    from cp.claim_check import standalone_road_status

    if not standalone_road_status(message) or evidence.get("source") != "roadside":
        return False
    counts = evidence["counts"]
    if not counts or any(sum(c.values()) < 3 or c["mixed"] for c in counts.values()):
        return False
    if evidence["type"] == "BLOCKED" and evidence["lane"] is None:
        if len(counts) != evidence.get("lane_count"):
            return False
    return not (any(c["stopped"] for c in counts.values()) and any(c["flowing"] for c in counts.values()))
