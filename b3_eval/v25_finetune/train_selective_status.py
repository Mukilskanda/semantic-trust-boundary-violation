"""Fit a selective road-status classifier on matched, partially observed scenes.

The supervised target is claim truth. Masked observations are identical for
both labels, so the fitted model must express uncertainty there.
"""

import json
from dataclasses import replace

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss

from b3_eval.v25_finetune.train_roadside import DATA, cases
from cp.claim_check import check_claim, extract_claim


def samples(split):
    for message, args, label in cases(split):
        status, _, lane = extract_claim(message["event"])
        site = args["claim_location"]
        tracks = args["claim_roadside"]
        for mode, observed in (
            ("complete", tracks),
            ("sparse", tracks[:2]),
            ("mixed", [replace(p, speed_kmh=15, position_m=190, passage_ms=None,
                               passed_position_m=None) for p in tracks]),
            ("signal", tracks),
        ):
            location = replace(site, red_light=True) if mode == "signal" else site
            _, evidence = check_claim((status, location, lane), args["claim_peers"],
                                      sender_id=99, timestamp_ms=message["timestamp"], roadside=observed)
            counts = list(evidence["counts"].values())
            stopped = sum(c["stopped"] for c in counts)
            crossing = sum(c["flowing"] for c in counts)
            mixed = sum(c["mixed"] for c in counts)
            motion = (crossing - stopped) / max(1, stopped + crossing + mixed)
            if stopped + crossing + mixed < 3 or mixed:
                motion = 0.0
            claim = 1 if status == "BLOCKED" else -1
            yield [claim, motion, claim * motion], label, mode


def main():
    train = list(samples("train"))
    calibration = list(samples("calibration"))
    validation = list(samples("validation"))
    model = LogisticRegression(C=1).fit([r[0] for r in train], [r[1] for r in train])
    probabilities = model.predict_proba([r[0] for r in calibration])[:, 1]
    truth = np.array([r[1] for r in calibration])
    # Fit the selective rejection cutoff on calibration only. Uncertain
    # scores are routed to Caution, never treated as proof of benign intent.
    candidates = [t for t in np.arange(51, 100) / 100 if not np.any(probabilities[truth == 0] >= t)]
    threshold = float(max(candidates, key=lambda t: (sum(probabilities[truth == 1] >= t), t)))
    results = {"training_windows": len(train), "calibration_windows": len(calibration),
               "validation_windows": len(validation), "threshold": threshold,
               "weights": model.coef_[0].tolist(), "intercept": float(model.intercept_[0]),
               "calibration_log_loss": log_loss(truth, probabilities)}
    for mode in ("complete", "sparse", "mixed", "signal"):
        rows = [r for r in validation if r[2] == mode]
        p = model.predict_proba([r[0] for r in rows])[:, 1]
        y = np.array([r[1] for r in rows])
        results[mode] = {"rejected_honest": int(sum(p[y == 0] >= threshold)),
                         "rejected_attacks": int(sum(p[y == 1] >= threshold)),
                         "deferred": int(sum((p < threshold) & (p > 1 - threshold))),
                         "accepted_attacks": int(sum(p[y == 1] <= 1 - threshold))}
    print(results)
    (DATA / "selective_validation.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
