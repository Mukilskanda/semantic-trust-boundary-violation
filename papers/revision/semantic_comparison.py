"""B3 against TF-IDF on identical inputs, and fusion rules on identical evidence. Development data only.

    python papers/revision/semantic_comparison.py inputs papers/revision/results/input_scope.json
    python papers/revision/semantic_comparison.py fusion papers/revision/results/fusion_rules.json

inputs  v2.5b as the bare claim, inside the scene reports B3 sees in the pipeline, and with two unrelated
        honest reports. TF-IDF is trained on its usual corpora and, separately, on B3's own training split.
fusion  the recorded upstream and B3 evidence of ITE-Bench and v2.5b under each rule, with and without floors
"""
import csv
import json
import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]

from benchmark_results import fusion_levels, level, metrics

LEVELS = ("ACCEPT", "CAUTION", "REJECT")
SIMPLE = ("Average score", "Weighted score", "Dempster, no floors", "Yager, no floors")


def rules(row):
    """Every rule's decision. The floors are the upstream decision and the one B3's risk band asks for."""
    found = fusion_levels(row)
    if row["p_malicious"]:
        p, trust, sure = (float(row[k]) for k in ("p_malicious", "upstream_score", "upstream_confidence"))
        found["Weighted score"] = level((trust * sure + (1 - p) * max(p, 1 - p)) / (sure + max(p, 1 - p)))
    else:
        found["Weighted score"] = "REJECT"
    for name in SIMPLE:
        found[name.removesuffix(", no floors") + ", with floors"] = max(
            found[name], row["upstream"], row["b3_only"], key=LEVELS.index)
    return found


def fusion():
    report = {}
    for name in ("ite", "v25b"):
        with (HERE / f"results/{name}_hardmined.csv").open(encoding="utf-8", newline="") as handle:
            rows = [{**row, **rules(row)} for row in csv.DictReader(handle)]
        report[name] = {"messages": len(rows), "rules": {}}
        for rule in ("upstream", "b3_only", *(k for k in rows[0] if k in rules(rows[0])), "full"):
            report[name]["rules"][rule] = {
                **{k: round(v, 4) for k, v in metrics(rows, rule).items()},
                "rejects": {t: sum(r[rule] == "REJECT" for r in rows if (r["is_attacker"] == "True") == (t == "attack"))
                            for t in ("attack", "honest")},
                "same_alert_as_engine": sum((r[rule] == "ACCEPT") == (r["full"] == "ACCEPT") for r in rows),
                "less_severe_than_upstream": sum(LEVELS.index(r[rule]) < LEVELS.index(r["upstream"]) for r in rows)}
        report[name]["engine_differs_from_maximum_severity"] = {
            f"{t}: {a} -> {b}": n for (t, a, b), n in Counter(
                ("attack" if r["is_attacker"] == "True" else "honest", r["Maximum severity"], r["full"])
                for r in rows if r["Maximum severity"] != r["full"]).items()}
    return report


def inputs():
    import numpy as np
    from b3_format import SCENE, scenes, score
    from check_overlap import find
    from cluster_ci import intervals
    from run_benchmarks import predictor_for
    from sklearn.base import clone
    from sklearn.metrics import roc_auc_score
    from text_baseline import read, train

    rows = read(find("data/stbv_bench/v25b/stbv_bench_v25b.jsonl"), 10098)
    truth, templates = np.array([bool(r["label"]) for r in rows]), [r["template_id"] for r in rows]
    rng, honest = random.Random(42), [r for r in rows if r["intent"] == "routine_status"]
    reports = [[o["text"] for o in rng.sample(honest, 3) if o is not r][:2] for r in rows]
    texts = {"claim": [[r["text"]] for r in rows], "scene report": [list(scenes(r["text"]).values()) for r in rows],
             "claim and two reports": [[" ".join([r["text"], *extra])] for r, extra in zip(rows, reports)]}

    with (HERE / "results/v25b_hardmined.csv").open(encoding="utf-8", newline="") as handle:
        recorded = {r["sample_id"]: float(r["p_malicious"]) for r in csv.DictReader(handle)}
    predictor, settings = predictor_for(None, None, None)
    p = {("B3", scope): score(predictor, [g[0] for g in groups])[0]
         for scope, groups in texts.items() if scope != "scene report"}
    p["B3", "scene report"] = [recorded[r["sample_id"]] for r in rows]

    usual = train()
    split = [json.loads(line) for line in
             find("b3_eval/v25_finetune/data/hardmine_train_split.jsonl").open(encoding="utf-8")]
    same = clone(usual).fit([r["text"] for r in split], [int(r["label"]) for r in split])
    for name, model in (("TF-IDF", usual), ("TF-IDF on B3's training split", same)):
        for scope, groups in texts.items():
            flat = model.predict_proba([t for g in groups for t in g])[:, 1]
            p[name, scope] = flat.reshape(len(groups), -1).mean(axis=1)

    report = {**settings, "data": "v2.5b, development data", "messages": len(rows), "templates": len(set(templates)),
              "training": {"TF-IDF": "v2.5 and v2.5c, bare messages only",
                           "TF-IDF on B3's training split": {"messages": len(split), "scene reports": sum(
                               SCENE in r["text"] for r in split)}}, "scopes": {}}
    for scope in texts:
        flags = {name: np.asarray(p[name, scope]) >= 0.5 for name in ("B3", "TF-IDF", "TF-IDF on B3's training split")}
        pairs = {**intervals(templates, truth, flags),
                 **intervals(templates, truth, {k: flags[k] for k in ("B3", "TF-IDF on B3's training split")})}
        report["scopes"][scope] = {**pairs, "auroc": {name: round(float(roc_auc_score(truth, p[name, scope])), 4)
                                                      for name in flags}}
    return report


if __name__ == "__main__":
    result = {"inputs": inputs, "fusion": fusion}[sys.argv[1]]()
    with open(sys.argv[2], "x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=1))
