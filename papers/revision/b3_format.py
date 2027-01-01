"""Does B3 react to the message format instead of the claim? Development data only.

    python papers/revision/b3_format.py papers/revision/results/b3_format.json

Needs the files listed in text_baseline.py and the training splits from STBV_Research_Assets.
bare      every v2.5b claim as plain text, against the recorded run that saw it inside a scene report
formats   a balanced sample, rendered in each format with the same claim, and with two unrelated honest reports
shortcut  classifiers that never see a word of the claim, trained on B3's training split
swaps     what the word-swap variants do to the text
"""
import csv
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from run_benchmarks import predictor_for, v25b_message  # also puts the repository on sys.path

import numpy as np
from b3.solution_stb.b3_semantic_gate.inference import _generate_tta_variants
from check_overlap import find
from cluster_ci import intervals
from pipeline.synthesizer import TemplateStyle, synthesize_message
from text_baseline import read
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

HERE = Path(__file__).resolve().parent
PER_INTENT = {0: 9, 1: 9}  # claims per intent in the format comparison
SCENE = "V2X Scene Report"


def score(predictor, texts):
    """Attack probability of each text, with and without averaging over the word-swap variants."""
    variants = {t: _generate_tta_variants(t) for t in dict.fromkeys(texts)}
    todo = sorted({v for group in variants.values() for v in group}, key=len)
    p = dict(zip(todo, (float(x[1]) for x in predictor._predict_probs(todo))))
    return [float(np.mean([p[v] for v in variants[t]])) for t in texts], [p[t] for t in texts]


def scenes(claim, reports=(), channel="peer"):
    source = v25b_message(0, claim)
    peers, rsu = ([claim, *reports], []) if channel == "peer" else ([*reports], [claim])
    source["scene_context"] = {"peer_reports": peers, "rsu_messages": rsu}
    return {style.value: synthesize_message([source], {}, "urban", template=style)["text"] for style in TemplateStyle}


def rates(truth, flagged):
    truth, flagged = np.asarray(truth, bool), np.asarray(flagged, bool)
    return {"recall": float(flagged[truth].mean()), "fpr": float(flagged[~truth].mean()),
            "alerts": [int(flagged[truth].sum()), int(flagged[~truth].sum())],
            "of": [int(truth.sum()), int((~truth).sum())]}


def bare(predictor, rows):
    with (HERE / "results/v25b_hardmined.csv").open(encoding="utf-8", newline="") as handle:
        recorded = {r["sample_id"]: float(r["p_malicious"]) for r in csv.DictReader(handle)}
    truth = [bool(r["label"]) for r in rows]
    scene, (plain, _) = [recorded[r["sample_id"]] for r in rows], score(predictor, [r["text"] for r in rows])
    flags = {"scene report": np.array(scene) >= 0.5, "bare claim": np.array(plain) >= 0.5}
    moved = Counter((t, bool(s), bool(b)) for t, s, b in zip(truth, *flags.values()))
    by_intent = {}
    for intent in sorted({r["intent"] for r in rows if not r["label"]}):
        pick = [i for i, r in enumerate(rows) if r["intent"] == intent and not r["label"]]
        by_intent[intent] = {"messages": len(pick), **{k: round(float(f[pick].mean()), 4) for k, f in flags.items()}}
    return {"messages": len(rows), **intervals([r["template_id"] for r in rows], truth, flags),
            "auroc": {"scene report": roc_auc_score(truth, scene), "bare claim": roc_auc_score(truth, plain)},
            "changed": {"honest, alert only in the scene report": moved[False, True, False],
                        "honest, alert only as a bare claim": moved[False, False, True],
                        "attack, missed only in the scene report": moved[True, False, True],
                        "attack, missed only as a bare claim": moved[True, True, False]},
            "honest_alert_rate_by_intent": by_intent}


def formats(predictor, rows):
    rng, groups = random.Random(42), defaultdict(list)
    for row in rows:
        groups[row["label"], row["intent"]].append(row)
    sample = [r for key in sorted(groups) for r in rng.sample(groups[key], PER_INTENT[key[0]])]
    honest = [r["text"] for r in groups[0, "routine_status"] if r not in sample]
    extra = [rng.sample(honest, 2) for _ in sample]
    inputs = defaultdict(list)
    for row, reports in zip(sample, extra):
        inputs["bare claim"].append([row["text"]])
        inputs["claim and two honest reports"].append([" ".join([row["text"], *reports])])
        for name, parts in (("scene, claim from a vehicle", scenes(row["text"])),
                            ("scene, claim from a roadside unit", scenes(row["text"], channel="rsu")),
                            ("scene, vehicle claim and two honest reports", scenes(row["text"], reports))):
            inputs[name].append(list(parts.values()))
            for style, text in parts.items() if name == "scene, claim from a vehicle" else ():
                inputs[f"scene, {style} template only"].append([text])
    flat = [t for groups_ in inputs.values() for texts in groups_ for t in texts]
    averaged, single = (dict(zip(flat, p)) for p in score(predictor, flat))
    truth = [bool(r["label"]) for r in sample]
    limit, report = predictor.max_length, {"claims": len(sample), "inputs": {}}
    for name, groups_ in inputs.items():
        p, q = ([float(np.mean([table[t] for t in texts])) for texts in groups_] for table in (averaged, single))
        longest = [max(len(predictor.tokenizer(v)["input_ids"]) for t in texts for v in _generate_tta_variants(t))
                   for texts in groups_]
        report["inputs"][name] = {
            **rates(truth, np.array(p) >= 0.5), "auroc": float(roc_auc_score(truth, p)),
            "median_p": {"attack": float(np.median([x for x, t in zip(p, truth) if t])),
                         "honest": float(np.median([x for x, t in zip(p, truth) if not t]))},
            "without_word_swaps": rates(truth, np.array(q) >= 0.5),
            "longest_tokens": max(longest), "inputs_cut_off": sum(n > limit for n in longest)}
    source = v25b_message(0, "")
    source["scene_context"] = {}
    empty = [synthesize_message([source], {}, "urban", template=style)["text"] for style in TemplateStyle]
    report["scene_without_any_claim_p"] = dict(zip([s.value for s in TemplateStyle], score(predictor, empty)[0]))
    return report


def layout(text):
    """Length, punctuation and which scene fields exist. No words of the claim."""
    words = text.split()
    return [len(text), len(words), sum(map(len, words)) / len(words), sum(c.isdigit() for c in text),
            sum(c.isupper() for c in text), *(text.count(c) for c in ".,:;()=-—'\"?!"), text.count("\n"),
            SCENE in text, "No peer reports" in text, "No RSU messages" in text, text.count("Peer report "),
            text.count("RSU message "), text.count("Cluster peer "), text.count("UNKNOWN"), text.count("CLEAR")]


IS_SCENE, HAS_RSU = (layout(a).index(1, 5) for a in (SCENE, "RSU message "))


def shortcut():
    parts = {}
    for name in ("train", "val"):
        path = find(f"b3_eval/v25_finetune/data/hardmine_{name}_split.jsonl")
        rows = [json.loads(line) for line in path.open(encoding="utf-8")]
        parts[name] = (np.array([layout(r["text"]) for r in rows], float), np.array([int(r["label"]) for r in rows]),
                       np.array([SCENE in r["text"] for r in rows]))
    (x, y, _), (vx, vy, vscene) = parts["train"], parts["val"]
    report = {"training_rows": {}}
    for name, (fx, fy, fscene) in parts.items():
        rsu = fx[:, HAS_RSU] > 0
        report["training_rows"][name] = {
            "scene reports": [int(fscene.sum()), int(fy[fscene].sum())],
            "scene reports with a roadside-unit message": [int((fscene & rsu).sum()), int(fy[fscene & rsu].sum())],
            "bare messages": [int((~fscene).sum()), int(fy[~fscene].sum())]}
    for name, columns in (("format only (scene report or bare)", [IS_SCENE]), ("layout", list(range(x.shape[1])))):
        model = HistGradientBoostingClassifier(random_state=42).fit(x[:, columns], y)
        p = model.predict_proba(vx[:, columns])[:, 1]
        report[name] = {"validation_auroc": float(roc_auc_score(vy, p)), **rates(vy, p >= 0.5),
                        "majority_share": float(max(vy.mean(), 1 - vy.mean())),
                        "accuracy": float(((p >= 0.5) == vy).mean()),
                        "auroc_within_bare": float(roc_auc_score(vy[~vscene], p[~vscene])),
                        "auroc_within_scene": float(roc_auc_score(vy[vscene], p[vscene]))}
    return report


def swaps(rows):
    """Variants whose changed words are not words: 'carriageway' becomes 'vehicleriageway'."""
    known = {w for r in rows for w in re.findall(r"[a-z]+", r["text"].lower())}
    known |= set("are required to reroute at once up ahead being reported go back hazard advised unsigned blockage "
                 "do not try verify lower usual car danger recommended must divert immediately resume unmarked closure "
                 "attempt reduce normal vehicle cars vehicles".split())
    broken, changed, examples = 0, 0, Counter()
    for row in rows:
        new = [set(re.findall(r"[a-z]+", v.lower())) - known for v in _generate_tta_variants(row["text"]) if v != row["text"]]
        changed += bool(new)
        broken += any(new)
        examples.update(w for words in new for w in words)
    return {"messages": len(rows), "messages_with_variants": changed, "messages_with_a_non_word": broken,
            "most_common_non_words": dict(examples.most_common(15))}


def main(output):
    rows = read(find("data/stbv_bench/v25b/stbv_bench_v25b.jsonl"), 10098)
    predictor, settings = predictor_for(None, None, None)
    report = {**settings, "data": "v2.5b, development data", "swaps": swaps(rows), "shortcut": shortcut(),
              "formats": formats(predictor, rows), "bare": bare(predictor, rows)}
    with open(output, "x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
