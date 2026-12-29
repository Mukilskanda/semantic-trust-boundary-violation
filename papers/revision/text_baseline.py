"""TF-IDF and logistic regression trained on B3's own template corpora, then tested on v2.5b.

The paper's perfect lexical baseline was trained on part of v2.5b. This one sees no v2.5b text.
Create the inputs first (deterministic, not in Git):
    python benchmark/stbv_bench_v25.py
    python benchmark/stbv_bench_v25b.py --benign 5000 --malicious 6200
    python benchmark/stbv_bench_v25c.py
B3 trained on splits of these two corpora, 7,229 v1 messages and 80 hard-mined ones. The last
two sources are not included here.
"""
import json
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, f1_score, roc_auc_score
from sklearn.pipeline import make_pipeline

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "data/stbv_bench"


def read(path, expected):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if len(rows) != expected:
        raise SystemExit(f"{path} has {len(rows)} rows, expected {expected}")
    return rows


def corpus():
    return (read(BENCH / "v25/stbv_bench_v25.jsonl", 12244)
            + read(BENCH / "v25c/stbv_bench_v25c.jsonl", 6097))


def train():
    rows = corpus()
    model = make_pipeline(TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True),
                          LogisticRegression(max_iter=3000, class_weight="balanced"))
    return model.fit([row["text"] for row in rows], [int(row["label"]) for row in rows])


def scores():
    """The v2.5b rows, their labels and the attack probability of each."""
    test = read(BENCH / "v25b/stbv_bench_v25b.jsonl", 10098)
    texts = [row["text"] for row in test]
    if set(texts) & {row["text"] for row in corpus()}:
        raise SystemExit("training and test texts overlap")
    truth = np.array([int(row["label"]) for row in test])
    return test, truth, train().predict_proba(texts)[:, 1]


def main():
    test, truth, probability = scores()
    flagged = probability >= 0.5
    tn, fp, fn, tp = confusion_matrix(truth, flagged).ravel().tolist()
    print(json.dumps({"test": len(test), "accuracy": (tp + tn) / len(test),
                      "precision": tp / (tp + fp), "recall": tp / (tp + fn), "f1": f1_score(truth, flagged),
                      "fpr": fp / (fp + tn), "auc": roc_auc_score(truth, probability)}, indent=2))


if __name__ == "__main__":
    main()
