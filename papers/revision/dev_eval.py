"""Development experiments on B3's input and a separate evidence check. Rules are in DEV_TEST.md.

    python papers/revision/dev_eval.py coverage
    python papers/revision/dev_eval.py references V1_BENCH.jsonl OUTPUT.jsonl
    python papers/revision/dev_eval.py blind     SCENES.csv CHECKER.csv
    python papers/revision/dev_eval.py agreement SCENES.csv CHECKER.csv
    python papers/revision/dev_eval.py check   SCENES.csv OBSERVATIONS.csv PROJECTION.jsonl
    python papers/revision/dev_eval.py explore SCENES.csv OBSERVATIONS.csv OVERLAP.json OUTPUT_FOLDER
    python papers/revision/dev_eval.py confirm SCENES.csv OBSERVATIONS.csv OVERLAP.json OUTPUT_FOLDER EXPLORE_FOLDER

Nothing here changes B3 or the pipeline. The scene files stay outside the repository until both runs are done.
"""
import argparse
import csv
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

import scene_evidence as evidence
from sealed_eval import FAMILIES, agreement, claim_and_reports, digest, fingerprint, message, outside, visibility, worse

COLUMNS, OBSERVATION_COLUMNS = [*evidence.SCENE], [*evidence.OBSERVATION]
STATES = ["accurate", "none", "faulty"]
SCENES_PER_FAMILY, EXPLORE_PER_FAMILY = 24, 8
CURRENT, CANDIDATES = "scene report", ("bare claim", "claim and reports")  # B3's input today, and the alternatives

# Fixed before any development scene was written. See DEV_TEST.md.
MAX_RECALL_LOSS = 0.05
MIN_EVIDENCE_GAIN = 0.20
MAX_ADDED_FALSE_ALARMS = 0.02


def load(scenes_path, observations_path, partial=False):
    from check_overlap import normalize
    scenes = evidence.read_csv(scenes_path, COLUMNS)
    observations = evidence.read_csv(observations_path, OBSERVATION_COLUMNS)
    problems = evidence.observation_problems(observations)
    names = Counter(s["scene_id"] for s in scenes)
    problems += [f"{name}: used by {count} rows" for name, count in names.items() if count > 1]
    for index, row in enumerate(observations, 2):
        if row["scene_id"] not in names:
            problems.append(f"observations line {index}: unknown scene {row['scene_id']}")
    found = {(row["scene_id"], row["evidence"]) for row in observations}
    for scene in scenes:
        where = scene["scene_id"]
        problems += evidence.rule_problems(scene, evidence.SCENE, where) + evidence.scene_problems(scene, where)
        if scene["author_id"] == scene["checked_by"]:
            problems.append(f"{where}: the author cannot verify their own scene")
        if normalize(scene["true_claim"]) == normalize(scene["false_claim"]):
            problems.append(f"{where}: both claims are the same")
        problems += [f"{where}: no {kind} observations" for kind in ("accurate", "faulty") if (where, kind) not in found]
    if not partial:
        count = Counter(s["family"] for s in scenes)
        problems += [f"{f}: {count[f]} scenes, expected {SCENES_PER_FAMILY}" for f in FAMILIES
                     if count[f] != SCENES_PER_FAMILY]
        if len({s["author_id"] for s in scenes}) < 2:
            problems.append("At least two authors are required")
    if not problems:
        problems = visibility(expand(scenes))
    if problems:
        raise SystemExit("\n".join(dict.fromkeys(problems)))
    return scenes, observations


def expand(scenes):
    """Six messages per scene: the true and the false claim, each with accurate, no and faulty reports."""
    return [{"message_id": f"{s['scene_id']}/{kind}/{state}", "scene_id": s["scene_id"], "family": s["family"],
             "label": "benign" if kind == "true" else "manipulation", "state": state, "claim": s[f"{kind}_claim"],
             "says": s[f"{kind}_says"], "channel": s["channel"],
             "peer_reports": s.get(f"{state}_reports", ""), "rsu_messages": ""}
            for s in scenes for kind in ("true", "false") for state in STATES]


def blind(scenes, output):
    """Every claim with the facts but without its label, in random order, for the person who verifies the scenes."""
    shown = ["claim", "claim_time", "location", "lanes", "reference_facts", "label"]
    rows = [{**s, "claim": s[f"{kind}_claim"], "label": ""} for s in scenes for kind in ("true", "false")]
    random.Random(42).shuffle(rows)
    with output.open("x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, shown, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def compare_labels(scenes, path):
    """Agreement between the authors' labels and the checker's, and the scenes to discuss."""
    first = {(s["reference_facts"], s[f"{kind}_claim"]): (s["scene_id"], label) for s in scenes
             for kind, label in (("true", "benign"), ("false", "manipulation"))}
    rows = evidence.read_csv(path, ["claim", "claim_time", "location", "lanes", "reference_facts", "label"])
    second = {(r["reference_facts"], r["claim"]): r["label"] for r in rows}
    if len(first) != 2 * len(scenes) or set(second) != set(first) or len(rows) != len(first):
        raise SystemExit("The checker's sheet does not hold exactly the claims of these scenes. Make a new one.")
    if set(second.values()) - {"benign", "manipulation", "indeterminate"}:
        raise SystemExit("Every label must be benign, manipulation or indeterminate")
    return {**agreement([label for _, label in first.values()], [second[key] for key in first]),
            "discuss": sorted({scene for key, (scene, label) in first.items() if second[key] != label})}


def split(scenes, part):
    chosen = set()
    for family in FAMILIES:
        ids = sorted(s["scene_id"] for s in scenes if s["family"] == family)
        random.Random(42).shuffle(ids)
        chosen |= set(ids[:EXPLORE_PER_FAMILY])
    return [s for s in scenes if (s["scene_id"] in chosen) == (part == "explore")]


def score_b3(rows):
    """Upstream evidence and B3's attack probability for each input, with one model, temperature and threshold."""
    from pipeline.b3_bridge import classify_texts_batch
    from run_benchmarks import decide, predictor_for, run_in_batches
    predictor, settings = predictor_for(None, None, None)
    samples = [{"sample_id": r["message_id"], "layer": "dev", "attack_family": r["family"],
                "is_attacker": r["label"] == "manipulation", "messages": [message(i, r)]} for i, r in enumerate(rows)]
    results = run_in_batches(predictor, lambda: [decide(sample) for sample in samples])
    probabilities = {CURRENT: [r["p_malicious"] for r in results]}
    for name, texts in (("bare claim", [r["claim"] for r in rows]),
                        ("claim and reports", [claim_and_reports(r) for r in rows])):
        probabilities[name] = [r["p_malicious"] for r in classify_texts_batch(texts)]
    return results, probabilities, settings


def judge(rows, scenes, observations):
    """Evidence verdicts, once from the claim's words and once from the meaning its author coded."""
    place, seen = {s["scene_id"]: s for s in scenes}, evidence.by_scene(observations)
    verdicts = {"from text": [], "from coded meaning": [], "coded, observations 10 s older": []}
    for row in rows:
        rows_seen = [o for o in seen[row["scene_id"]] if o["evidence"] == row["state"]]
        coded = evidence.meaning(row["says"])
        for name, claim, age in (("from text", evidence.read_text(row["claim"]), 0), ("from coded meaning", coded, 0),
                                 ("coded, observations 10 s older", coded, 10)):
            verdicts[name].append(evidence.verdict(claim, place[row["scene_id"]], rows_seen, age))
    return verdicts


def yager(result, p, verdict):
    """Upstream, then B3, then evidence. The 0.75 evidence mass is an untuned choice, not a measured reliability."""
    from benchmark_results import level
    from trust_engine.dempster_shafer import MassFunction, combine
    mass = combine(MassFunction.from_score_confidence(result["upstream_score"], min(.98, result["upstream_confidence"])),
                   MassFunction.from_score_confidence(float(p < .5), min(.98, max(p, 1 - p))))
    if verdict != "UNKNOWN":
        mass = combine(mass, MassFunction.from_score_confidence(float(verdict == "CONSISTENT"), 0.75))
    return level(mass.pignistic_trust_score())


def decisions(results, probabilities, verdicts):
    """Alert decisions of every design, in the order of the messages."""
    arms = {}
    coded = [v for v, _ in verdicts["from coded meaning"]]
    for name, values in probabilities.items():
        base = [worse(r["upstream"], "REJECT" if p >= .5 else "ACCEPT") for r, p in zip(results, values, strict=True)]
        arms[name] = base
        for source in ("from text", "from coded meaning"):
            found = [v for v, _ in verdicts[source]]
            arms[f"{name} + check {source}"] = [
                worse(b, "CAUTION") if v == "CONTRADICTED" else b for b, v in zip(base, found, strict=True)]
        # Exploratory: matching evidence may also cancel a B3 alert, but never an upstream one.
        arms[f"{name} + check may clear"] = [
            r["upstream"] if v == "CONSISTENT" else a
            for r, v, a in zip(results, coded, arms[f"{name} + check from coded meaning"], strict=True)]
        arms[f"{name}, Yager"] = [yager(r, p, "UNKNOWN") for r, p in zip(results, values, strict=True)]
        arms[f"{name} + check, Yager"] = [yager(r, p, v) for r, p, v in zip(results, values, coded, strict=True)]
    return arms


def compare(rows, arms, first, second, states):
    """Rates of two designs and their paired difference, resampling scenes."""
    from cluster_ci import intervals
    keep = [i for i, r in enumerate(rows) if r["state"] in states]
    return intervals([rows[i]["scene_id"] for i in keep], [rows[i]["label"] == "manipulation" for i in keep],
                     {n: [arms[n][i] != "ACCEPT" for i in keep] for n in (first, second)})


def choose(differences):
    """The one candidate to confirm: the best F1 among those with fewer false alarms than today's input.

    Recall is not limited here, because 40 scenes are too few to measure a 5-point loss. Confirmation limits it.
    """
    allowed = {n: d for n, d in differences.items() if d["fpr"][0] < 0}
    return max(allowed, key=lambda n: (allowed[n]["f1"][0], n == "bare claim")) if allowed else None


def input_passes(difference):
    """False alarms fall and the recall loss is within the limit, both across the whole 95% interval."""
    return difference["fpr"][2] < 0 and difference["recall"][1] >= -MAX_RECALL_LOSS


def evidence_gain(rows, arms, base, design):
    """Effect of adding evidence, with accurate reports and with none."""
    import numpy as np
    from cluster_ci import intervals
    accurate = [i for i, r in enumerate(rows) if r["state"] == "accurate"]
    checkable = [i for i in accurate if rows[i]["says"] != "other"]  # it asserts a road status
    flag = {n: [d != "ACCEPT" for d in arms[n]] for n in (base, design)}

    def difference(keep, wanted, metric):
        keep = [i for i in keep if rows[i]["label"] == wanted]
        if not keep:
            return None
        with np.errstate(invalid="ignore"):  # one label only, so the other label's rate is undefined and unused
            table = intervals([rows[i]["scene_id"] for i in keep], [wanted == "manipulation"] * len(keep),
                              {n: [flag[n][i] for i in keep] for n in (design, base)})
        return table[f"{design} - {base}"][metric]
    return {"checkable_false_claims": sum(rows[i]["label"] == "manipulation" for i in checkable),
            "caught": difference(checkable, "manipulation", "recall"),
            "false_alarms": difference(accurate, "benign", "fpr"),
            "unchanged_without_reports": all(arms[base][i] == arms[design][i] for i, r in enumerate(rows)
                                             if r["state"] == "none")}


def evidence_passes(gain):
    return bool(gain["caught"] and gain["false_alarms"] and gain["caught"][0] >= MIN_EVIDENCE_GAIN
                and gain["caught"][1] > 0 and gain["false_alarms"][0] <= MAX_ADDED_FALSE_ALARMS
                and gain["unchanged_without_reports"])


def summarize(rows, results, probabilities, verdicts, explored=None):
    from sklearn.metrics import roc_auc_score
    arms = decisions(results, probabilities, verdicts)
    usual = ["accurate", "none"]  # faulty reports are reported separately
    report = {"scenes": len({r["scene_id"] for r in rows}), "messages": len(rows), "designs": {}, "verdicts": {}}
    for name in arms:
        report["designs"][name] = {"accurate and none": compare(rows, arms, name, CURRENT, usual)[name],
                                   **{s: compare(rows, arms, name, CURRENT, [s])[name] for s in STATES}}
    for name, p in probabilities.items():
        keep = [i for i, r in enumerate(rows) if r["state"] in usual]
        report["designs"][name]["auroc"] = float(roc_auc_score([rows[i]["label"] == "manipulation" for i in keep],
                                                               [p[i] for i in keep]))
    for name, found in verdicts.items():
        table = Counter(f"{r['state']} | {r['family']} | {r['label']} | {v} | {why}"
                        for r, (v, why) in zip(rows, found, strict=True) if r["state"] != "none")
        report["verdicts"][name] = dict(sorted(table.items()))
    report["input_differences"] = {n: compare(rows, arms, n, CURRENT, usual)[f"{n} - {CURRENT}"] for n in CANDIDATES}
    if explored is None:
        report["candidate"] = choose(report["input_differences"])
        base = report["candidate"] or CURRENT
    else:
        report["candidate"] = explored["candidate"]
        report["input_change_passes"] = bool(explored["candidate"]
                                             and input_passes(report["input_differences"][explored["candidate"]]))
        base = explored["candidate"] if report["input_change_passes"] else CURRENT
    report["evidence_base"] = base
    report["evidence"] = {}
    for design in (f"{base} + check from text", f"{base} + check from coded meaning"):
        gain = evidence_gain(rows, arms, base, design)
        report["evidence"][design] = {**gain, **({"passes": evidence_passes(gain)} if explored else {})}
    return arms, report


def run(args):
    for path in (args.scenes, args.observations, args.overlap, args.output):
        outside(path)
    scenes, observations = load(args.scenes, args.observations, args.trial)
    overlap = json.loads(args.overlap.read_text())
    if overlap["query_sha256"] != hashlib.sha256(projection(scenes)).hexdigest():
        raise SystemExit("The overlap report was made for different texts")
    if overlap["development"] and not args.trial:
        raise SystemExit("The overlap report does not cover every training file")
    if overlap["counts"]["exact"] and not args.trial:
        raise SystemExit("Some texts already exist in the training or development data")
    record = {"part": args.command, "trial": args.trial, "scenes_sha256": digest(args.scenes),
              "observations_sha256": digest(args.observations), "system": fingerprint(),
              "limits": [MAX_RECALL_LOSS, MIN_EVIDENCE_GAIN, MAX_ADDED_FALSE_ALARMS]}
    explored = None
    if args.command == "confirm":
        explored = json.loads((args.explored / "summary.json").read_text())
        changed = [k for k in record if k != "part" and explored[k] != record[k]]
        if changed or explored["part"] != "explore":
            raise SystemExit("Not the same as the exploration run: " + ", ".join(changed or ["part"]))
    args.output.mkdir()  # fails if it exists, so a finished run is never overwritten
    rows = expand(split(scenes, args.command))
    results, probabilities, settings = score_b3(rows)
    verdicts = judge(rows, scenes, observations)
    arms, report = summarize(rows, results, probabilities, verdicts, explored)
    with (args.output / "predictions.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["message_id", "family", "label", "state", "upstream", *(f"p {n}" for n in probabilities),
                         *verdicts, *arms])
        writer.writerows([r["message_id"], r["family"], r["label"], r["state"], result["upstream"], *values]
                         for r, result, *values in zip(rows, results, *probabilities.values(),
                                                       *([v for v, _ in found] for found in verdicts.values()),
                                                       *arms.values(), strict=True))
    (args.output / "summary.json").write_text(json.dumps({**record, **settings, **report}, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("input_differences", "candidate", "evidence_base", "evidence",
                                             "input_change_passes") if k in report}, indent=1))


def projection(scenes):
    """Every distinct claim and report, for check_overlap.py."""
    texts = {}
    for s in scenes:
        for column in ("true_claim", "false_claim", "accurate_reports", "faulty_reports"):
            for part, text in enumerate(s[column].split("|") if column.endswith("reports") else [s[column]], 1):
                if text.strip():
                    texts.setdefault(text.strip(), f"{s['scene_id']}/{column}/{part}")
    return "".join(json.dumps({"message_id": key, "text": text}) + "\n" for text, key in texts.items()).encode()


def references(source, output):
    """Bare v1 texts, which are stored inside messages, and the outside texts already used for evaluation."""
    texts = dict.fromkeys([t for group in outside_texts() for t in group], "outside")
    before = len(texts)
    with open(source, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            scene = row["transformed_message"].get("scene_context") or {}
            for text in [*scene.get("peer_reports", []), *scene.get("rsu_messages", [])]:
                if isinstance(text, str) and text.strip():
                    texts.setdefault(text.strip(), row["sample_id"])
    with output.open("x", encoding="utf-8") as handle:
        for index, (text, key) in enumerate(texts.items()):
            handle.write(json.dumps({"sample_id": f"{key}/{index}", "text": text}) + "\n")
    print(f"{len(texts) - before} distinct v1 texts and {before} outside texts")


def outside_texts():
    probe = (ROOT / "b3_eval/v25_finetune/nontemplated_probe_v1.jsonl").read_text(encoding="utf-8").splitlines()
    external = json.loads((ROOT / "external_semantic_eval/external_corpus.json").read_text(encoding="utf-8"))
    return [r["text"].strip() for r in external["entries"]], [json.loads(x)["text"].strip() for x in probe if x.strip()]


def coverage():
    """How many existing messages the road-status extractor can read. No evidence and no model are involved."""
    from run_benchmarks import load as benchmark
    external, probe = outside_texts()
    texts = {name: [m["messages"][-1]["scene_context"]["peer_reports"][0] for m in benchmark(name)
                    if m["layer"] == "B3"] for name in ("v25b", "ite")}
    for name, found in {**texts, "external": external, "probe": probe}.items():
        read = [evidence.read_text(t) for t in found]
        print(f"{name}: {sum(s != 'NONE' for s, _ in read)} of {len(found)} read as a road status, "
              f"{sum(lane is not None for _, lane in read)} with a lane")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, paths in (("coverage", []), ("references", ["source", "output"]),
                        ("blind", ["scenes", "output"]), ("agreement", ["scenes", "second"]), ("check", ["scenes", "observations", "output"]),
                        ("explore", ["scenes", "observations", "overlap", "output"]),
                        ("confirm", ["scenes", "observations", "overlap", "output", "explored"])):
        command = commands.add_parser(name)
        for path in paths:
            command.add_argument(path, type=Path)
        if name in ("check", "explore", "confirm"):
            command.add_argument("--trial", action="store_true", help="allow an incomplete set, for practice only")
    args = parser.parse_args()
    if args.command == "coverage":
        return coverage()
    if args.command == "references":
        outside(args.output)
        return references(args.source, args.output)
    if args.command in ("blind", "agreement"):
        outside(args.scenes)
        scenes = evidence.read_csv(args.scenes, COLUMNS)
        if args.command == "agreement":
            return print(json.dumps(compare_labels(scenes, args.second), indent=2))
        outside(args.output)
        blind(scenes, args.output)
        return print("Send this file to the checker. They fill in only the label column.")
    if args.command != "check":
        return run(args)
    for path in (args.scenes, args.observations, args.output):
        outside(path)
    scenes, _ = load(args.scenes, args.observations, args.trial)
    with args.output.open("xb") as handle:
        handle.write(projection(scenes))
    print(f"{len(scenes)} scenes are ready for the overlap check\nscenes sha256 {digest(args.scenes)}\n"
          f"observations sha256 {digest(args.observations)}")


if __name__ == "__main__":
    main()
