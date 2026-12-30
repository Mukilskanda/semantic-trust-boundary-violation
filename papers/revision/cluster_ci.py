"""95% intervals on v2.5b that resample whole templates, for the full pipeline and TF-IDF.

    python papers/revision/cluster_ci.py papers/revision/results/v25b_hardmined.csv out.json

Needs the three corpora listed in text_baseline.py.
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np


def rates(counts):
    """counts[..., :] holds tp, fn, fp, tn."""
    tp, fn, fp, tn = np.moveaxis(counts, -1, 0)
    return {"f1": 2 * tp / (2 * tp + fp + fn), "recall": tp / (tp + fn), "fpr": fp / (fp + tn)}


def intervals(templates, truth, methods, samples=5000, seed=42, rates=rates):
    """{method: {metric: (value, low, high)}}, plus the paired difference of the first two methods."""
    _, index = np.unique(templates, return_inverse=True)
    truth = np.asarray(truth, bool)
    # Benign and attack templates are drawn separately, so every resample has both classes.
    is_attack = np.bincount(index, truth) > 0
    rng, weights = np.random.default_rng(seed), np.zeros((samples, len(is_attack)))
    # Scenes that hold both classes all count as attack clusters, which leaves the other group empty.
    for group in filter(len, (np.flatnonzero(is_attack), np.flatnonzero(~is_attack))):
        weights[:, group] = rng.multinomial(len(group), np.full(len(group), 1 / len(group)), samples)
    values, draws = {}, {}
    for name, flagged in methods.items():
        flagged = np.asarray(flagged, bool)
        cells = np.stack([np.bincount(index, cell, len(is_attack)) for cell in
                          (truth & flagged, truth & ~flagged, ~truth & flagged, ~truth & ~flagged)], axis=1)
        values[name], draws[name] = rates(cells.sum(axis=0)), rates(weights @ cells)
    if len(methods) > 1:
        a, b = list(methods)[:2]
        values[f"{a} - {b}"] = {m: values[a][m] - values[b][m] for m in values[a]}
        draws[f"{a} - {b}"] = {m: draws[a][m] - draws[b][m] for m in draws[a]}
    return {name: {m: tuple(round(float(x), 4) for x in (v, *np.percentile(draws[name][m], [2.5, 97.5])))
                   for m, v in metrics.items()} for name, metrics in values.items()}


def main(decisions, output):
    from text_baseline import scores
    test, truth, probability = scores()
    with open(decisions, encoding="utf-8", newline="") as handle:
        full = {row["sample_id"]: row["full"] != "ACCEPT" for row in csv.DictReader(handle)}
    templates = [row["template_id"] for row in test]
    result = {"templates": len(set(templates)), "messages": len(test),
              **intervals(templates, truth, {"Full STBV": [full[row["sample_id"]] for row in test],
                                             "TF-IDF": probability >= 0.5})}
    Path(output).write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
