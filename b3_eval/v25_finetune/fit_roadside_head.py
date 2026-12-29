"""Train the contextual output layer on matched windows and calibrate separately."""

import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from scipy.special import expit

from b3_eval.v25_finetune.validate_roadside import inputs
from b3_eval.v25_finetune.train_roadside import DATA
from pipeline import b3_bridge
from pipeline.roadside_b3 import features


def collect(split):
    rows = inputs(split)
    predictor = b3_bridge._CLASSIFIER_INSTANCE.predictor
    scores = []
    for i in range(0, len(rows), 8):
        texts = [text for row in rows[i:i+8] for text in row[2]]
        predictions = predictor.predict(texts, batch_size=8)
        p = [r.confidence if r.label_id == 1 else 1 - r.confidence for r in predictions]
        scores.extend(np.array(p).reshape(-1, 3).mean(axis=1))
    x = [features(p, row[3]["fusion"]["details"]["claim_check"][1]) for row, p in zip(rows, scores)]
    return np.array(x), np.array([r[0] for r in rows])


def main():
    b3_bridge.preload_classifier()
    x, labels = collect("train")
    head = LogisticRegression(C=1.0).fit(x, labels)
    cal, truth = collect("calibration")
    logits = head.decision_function(cal)
    # Mild regularization avoids driving temperature to zero on separable data.
    def loss(t):
        return log_loss(truth, expit(logits / t))

    fit = minimize_scalar(lambda t: loss(t) + 0.02 * np.log(t)**2,
                          bounds=(0.1, 20), method="bounded")
    checkpoint = Path(b3_bridge.load_b3_config()["model_path"]).name
    model = {"b3_checkpoint": checkpoint, "weights": head.coef_[0].tolist(), "intercept": float(head.intercept_[0]),
             "temperature": float(fit.x), "calibration_nll": loss(fit.x),
             "unscaled_nll": loss(1), "train_windows": len(x), "calibration_windows": len(cal)}
    (DATA / "head.json").write_text(json.dumps(model, indent=2))
    print(model)


if __name__ == "__main__":
    main()
