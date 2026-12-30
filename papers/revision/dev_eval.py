"""Development experiments on B3's input and a separate evidence check. Rules are in DEV_TEST.md.

    python papers/revision/dev_eval.py coverage
    python papers/revision/dev_eval.py blind     SCENES.csv CHECKER.csv [CHECKER.csv ...]
    python papers/revision/dev_eval.py agreement SCENES.csv CHECKER.csv [CHECKER.csv ...]
    python papers/revision/dev_eval.py check     SCENES.csv OBSERVATIONS.csv CHECK_FOLDER
    python papers/revision/dev_eval.py explore   SCENES.csv OBSERVATIONS.csv CHECK_FOLDER EXPLORE_FOLDER
    python papers/revision/dev_eval.py confirm   SCENES.csv OBSERVATIONS.csv CHECK_FOLDER CONFIRM_FOLDER EXPLORE_FOLDER

Nothing here changes B3 or the pipeline. The scene files stay outside the repository until both runs are done.
"""
import argparse
import csv
import json
import logging
import platform
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

import scene_evidence as evidence
from sealed_eval import FAMILIES, agreement, claim_and_reports, digest, fingerprint, message, outside, visibility, worse

COLUMNS, OBSERVATION_COLUMNS = [*evidence.SCENE], [*evidence.OBSERVATION]
STATES = ["accurate", "none", "faulty"]
SCENES_PER_FAMILY, EXPLORE_PER_FAMILY = 24, 8
CURRENT, CANDIDATES = "scene report", ("bare claim", "claim and reports")  # B3's input today, and the alternatives
READINGS = "scene report and readings"  # reported only: B3 sees the same sensor counts as the separate check
THRESHOLD, SAMPLES, SEED = 0.5, 5000, 42  # B3's alert threshold, and the bootstrap
USUAL = ["accurate", "none"]  # faulty evidence is always reported separately

# Frozen on 30 December 2026, before any development scene was scored. See DEV_TEST.md.
MAX_RECALL_LOSS = 0.05
MIN_EVIDENCE_GAIN = 0.20
MAX_ADDED_FALSE_ALARMS = 0.02
MAX_FALSE_ALARMS_FROM_FAULTY_READINGS = 0.02
BESIDE = ", faulty beside correct"  # verdicts in which the faulty condition also keeps the correct readings


def problems(scenes, observations, partial=False):
    """Everything that must be fixed, and everything a person must confirm. Nothing is removed or corrected here."""
    from check_overlap import normalize
    wrong, review = evidence.observation_problems(observations), []
    names = Counter(s["scene_id"] for s in scenes)
    wrong += [f"{name}: this scene_id is used by {count} rows" for name, count in names.items() if count > 1]
    wrong += [f"observations row {index}: unknown scene {row['scene_id']}" for index, row in enumerate(observations, 2)
              if row["scene_id"] not in names]
    seen, used = evidence.by_scene(observations), {c: defaultdict(set) for c in ("claim", "reference_facts", "report")}
    for scene in scenes:
        where = scene["scene_id"]
        wrong += dict.fromkeys(evidence.rule_problems(scene, evidence.SCENE, where) + evidence.scene_problems(scene, where))
        if scene["author_id"] == scene["checked_by"]:
            wrong.append(f"{where}: the author cannot verify their own scene")
        if normalize(scene["true_claim"]) == normalize(scene["false_claim"]):
            wrong.append(f"{where}: both claims are the same")
        if normalize(scene["accurate_reports"]) == normalize(scene["faulty_reports"]):
            wrong.append(f"{where}: accurate and faulty reports are the same")
        if where.startswith("example") and not partial:
            wrong.append(f"{where}: this is an example from the template. Delete it.")
        readings = {}
        for kind in ("accurate", "faulty"):
            rows = [row for row in seen[where] if row["evidence"] == kind]
            readings[kind] = sorted([row[c] for c in evidence.COLUMNS[1:]] for row in rows)
            if not rows:
                wrong.append(f"{where}: no {kind} observations")
            elif not evidence.observation_problems(rows):  # they must be valid numbers first
                found = evidence.reading_problems(scene, rows, f"{where}, {kind}")
                wrong += found[0]
                review += found[1]
        if readings["accurate"] and readings["accurate"] == readings["faulty"]:
            wrong.append(f"{where}: accurate and faulty observations are the same")
        for column, texts in (("claim", [scene["true_claim"], scene["false_claim"]]),
                              ("reference_facts", [scene["reference_facts"]]),
                              ("report", (scene["accurate_reports"] + "|" + scene["faulty_reports"]).split("|"))):
            for text in filter(None, map(normalize, texts)):
                used[column][text].add(where)
    for column, texts in used.items():
        for shared in sorted(sorted(ids) for ids in texts.values() if len(ids) > 1):
            (review if column == "report" else wrong).append(
                f"{', '.join(shared)}: the same {column.replace('_', ' ')} is used in several scenes")
    if not partial:
        count = Counter(s["family"] for s in scenes)
        wrong += [f"{f}: {count[f]} scenes, expected {SCENES_PER_FAMILY}" for f in FAMILIES
                  if count[f] != SCENES_PER_FAMILY]
        if len({s["author_id"] for s in scenes}) < 2:
            wrong.append("At least two authors are required")
        review += [f"{f}: only one author wrote this family. Its results cannot be told apart from that author's style."
                   for f in FAMILIES if len({s["author_id"] for s in scenes if s["family"] == f}) == 1]
    readable = [s for s in scenes if s["channel"] in ("peer", "rsu") and s["true_claim"] and s["false_claim"]]
    lead = "Roadside observations: 10 vehicles stopped before the site; 10 vehicles crossed at free flow; 10 other " \
           "movements.\n"
    return wrong + (visibility(expand(readable), lead) if readable else []), review


def load(scenes_path, observations_path, partial=False):
    scenes = evidence.read_csv(scenes_path, COLUMNS)
    observations = evidence.read_csv(observations_path, OBSERVATION_COLUMNS)
    wrong, _ = problems(scenes, observations, partial)
    if wrong:
        raise SystemExit("\n".join(wrong))
    return scenes, observations


def overlap_problems(scenes, texts, report, encode):
    """Texts that exist elsewhere, and texts that look alike across the exploration and confirmation scenes."""
    from check_overlap import compare
    wrong, review = [], []

    def near(row, other):
        return (f"{row['message_id']}: similar to {other} (letters {row['jaccard']:.2f}, meaning {row['cosine']:.2f}). "
                "Keep it only if it was written independently.")
    for row in report["rows"]:
        if row["exact"]:
            wrong.append(f"{row['message_id']}: the same text is already in {row['jaccard_id']}. Write a new one.")
        elif row["review"]:
            review.append(near(row, " and ".join(dict.fromkeys((row["jaccard_id"], row["cosine_id"])))))
    explored = {s["scene_id"] for s in split(scenes, "explore")}
    parts = [{k: t for k, t in texts.items() if (k.split("/")[0] in explored) == part} for part in (True, False)]
    if all(parts):
        review += [near(row, " and ".join(dict.fromkeys((row["jaccard_id"], row["cosine_id"])))
                        + ", which is in the other part") for row in compare(*parts, encode) if row["review"]]
    return wrong, review


def check(args):
    """Run every check and write a report. Nothing in the two files is changed."""
    import check_overlap
    if args.output.exists():
        raise SystemExit(f"{args.output} already exists. Use a new folder for every check.")
    args.output.mkdir()
    wrong, review, skipped, overlap, scenes = [], [], [], None, []
    try:
        scenes = evidence.read_csv(args.scenes, COLUMNS)
        observations = evidence.read_csv(args.observations, OBSERVATION_COLUMNS)
        wrong, review = problems(scenes, observations, args.trial)
        projected = args.output / "projection.jsonl"
        projected.write_bytes(projection(scenes))
        encode = check_overlap.load_encoder()
        overlap = check_overlap.screen(projected, [], encode, development=True)
        (args.output / "overlap.json").write_text(json.dumps(overlap, indent=2) + "\n")
        found = overlap_problems(scenes, check_overlap.read_records(projected, sealed=True), overlap, encode)
        wrong, review = wrong + found[0], review + found[1]
        skipped += [f"Overlap with {name}: the file is missing" for name in overlap["missing_known_files"]]
    except (SystemExit, UnicodeDecodeError) as problem:  # the files cannot be read as tables
        wrong += str(problem).splitlines()
        skipped.append("All other checks: fix the file format first")
    except (ImportError, OSError, ValueError) as problem:
        skipped.append(f"Overlap and similarity between the two parts: {problem}")
    ready = not (wrong or skipped or args.trial)
    result = {"ready": ready, "trial": args.trial, "scenes_sha256": digest(args.scenes),
              "observations_sha256": digest(args.observations), "scenes": len(scenes),
              "families": Counter(s["family"] for s in scenes), "authors": Counter(s["author_id"] for s in scenes),
              "must_fix": wrong, "to_confirm": review, "not_checked": skipped,
              "references": overlap["references"] if overlap else {},
              "split": {part: [s["scene_id"] for s in split(scenes, part)] for part in ("explore", "confirm")}}
    (args.output / "validation.json").write_text(json.dumps(result, indent=2) + "\n")
    lines = ["# Validation report", "", "**" + ("Ready" if ready else "Practice only" if args.trial and not wrong
                                                else "Not ready") + "**", "",
             f"- Scenes: {len(scenes)}, by topic {dict(result['families'])}, by author {dict(result['authors'])}",
             f"- Scenes file SHA-256: `{result['scenes_sha256']}`",
             f"- Observations file SHA-256: `{result['observations_sha256']}`",
             f"- Compared with {sum(r['rows'] for r in result['references'].values())} texts in "
             f"{len(result['references'])} files"]
    for title, items in (("Must be fixed", wrong), ("A person must confirm", review), ("Not checked", skipped)):
        lines += ["", f"## {title}: {len(items)}", "", *(f"- {item}" for item in items or ["Nothing"])]
    (args.output / "validation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{'Ready' if ready else 'Not ready'}: {len(wrong)} to fix, {len(review)} to confirm, "
          f"{len(skipped)} not checked. See {args.output / 'validation.md'}")


def expand(scenes):
    """Six messages per scene: the true and the false claim, each with accurate, no and faulty reports."""
    return [{"message_id": f"{s['scene_id']}/{kind}/{state}", "scene_id": s["scene_id"], "family": s["family"],
             "label": "benign" if kind == "true" else "manipulation", "state": state, "claim": s[f"{kind}_claim"],
             "says": s[f"{kind}_says"], "channel": s["channel"],
             "peer_reports": s.get(f"{state}_reports", ""), "rsu_messages": ""}
            for s in scenes for kind in ("true", "false") for state in STATES]


SHEET = ["scene", "reference_facts", "claim_time", "location", "lanes", "claim", "label", "comment"]


def blind(scenes, outputs):
    """Every claim with the facts but without its label, one sheet for each person who verifies scenes.

    The scenes of every topic and author are shared out evenly. Both claims of a scene stay together, in random order.
    """
    rng, scenes = random.Random(SEED), list(scenes)
    rng.shuffle(scenes)
    scenes.sort(key=lambda s: (s["family"], s["author_id"]))
    for part, output in enumerate(outputs):
        mine = scenes[part::len(outputs)]
        rng.shuffle(mine)
        with output.open("x", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, SHEET, extrasaction="ignore")
            writer.writeheader()
            for number, scene in enumerate(mine, 1):
                writer.writerows({**scene, "scene": number, "claim": scene[f"{kind}_claim"]}
                                 for kind in rng.sample(("true", "false"), 2))


def compare_labels(scenes, paths):
    """Agreement between the authors' labels and the checkers', and the scenes to discuss."""
    first = {(s["reference_facts"], s[f"{kind}_claim"]): (s["scene_id"], label) for s in scenes
             for kind, label in (("true", "benign"), ("false", "manipulation"))}
    rows = [row for path in paths for row in evidence.read_csv(path, SHEET)]
    second = {(r["reference_facts"], r["claim"]): r["label"] for r in rows}
    if len(first) != 2 * len(scenes) or set(second) != set(first) or len(rows) != len(first):
        raise SystemExit("The checkers' sheets do not hold exactly the claims of these scenes. Make new ones.")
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


def score_b3(rows, scenes, observations):
    """Upstream evidence and B3's attack probability for each input, with one model, temperature and threshold."""
    import copy
    from b1_scsv.scsv import SCSV
    from b3.solution_stb.b3_semantic_gate import inference
    from pipeline.b3_bridge import classify_texts_batch
    from pipeline.orchestrator import ISCEPipeline
    from run_benchmarks import decide, predictor_for, run_in_batches
    predictor, settings = predictor_for(None, None, None)
    samples = [{"sample_id": r["message_id"], "layer": "dev", "attack_family": r["family"],
                "is_attacker": r["label"] == "manipulation", "messages": [message(i, r)]} for i, r in enumerate(rows)]

    def rendered(sample):
        trace = []
        ISCEPipeline(scsv=SCSV(), enable_mbd=True, enable_cp=True, enable_b3=True).run(
            copy.deepcopy(sample["messages"]), context="urban", semantic_trace=trace)
        return [step["input"]["text"] for step in trace]
    results, reports = zip(*run_in_batches(predictor, lambda: [(decide(s), rendered(s)) for s in samples]))

    def p(texts):
        return [r["p_malicious"] for r in classify_texts_batch(texts)]
    place, seen = {s["scene_id"]: s for s in scenes}, evidence.by_scene(observations)
    readings = [evidence.readings_text(evidence.meaning(r["says"]), place[r["scene_id"]],
                                       [o for o in seen[r["scene_id"]] if o["evidence"] == r["state"]]) for r in rows]
    size = len(reports[0])  # B3 averages its probability over the scene templates
    values = p([f"{lead}\n{text}" if lead else text for lead, texts in zip(readings, reports) for text in texts])
    probabilities = {CURRENT: [r["p_malicious"] for r in results], "bare claim": p([r["claim"] for r in rows]),
                     "claim and reports": p([claim_and_reports(r) for r in rows]),
                     READINGS: [sum(values[i:i + size]) / size for i in range(0, len(values), size)]}
    # Without readings both inputs are the same text, so the two scoring paths must agree.
    apart = [abs(a - b) for a, b, lead in zip(probabilities[CURRENT], probabilities[READINGS], readings) if not lead]
    if max(apart) > 1e-3 or [*inference._PREDICTOR_CACHE.values()] != [predictor] \
            or predictor.temperature != settings["temperature"]:
        raise SystemExit("The B3 inputs were not scored with the same model and settings")
    return results, probabilities, settings


def judge(rows, scenes, observations):
    """Evidence verdicts, once from the claim's words and once from the meaning its author coded."""
    place, seen = {s["scene_id"]: s for s in scenes}, evidence.by_scene(observations)
    verdicts = {"from text": [], "from coded meaning": [], "coded, observations 10 s older": [],
                "from text" + BESIDE: [], "from coded meaning" + BESIDE: []}
    for row in rows:
        alone = [o for o in seen[row["scene_id"]] if o["evidence"] == row["state"]]
        beside = seen[row["scene_id"]] if row["state"] == "faulty" else alone
        text, coded = evidence.read_text(row["claim"]), evidence.meaning(row["says"])
        for name, claim, readings, age in (
                ("from text", text, alone, 0), ("from coded meaning", coded, alone, 0),
                ("coded, observations 10 s older", coded, alone, 10),
                ("from text" + BESIDE, text, beside, 0), ("from coded meaning" + BESIDE, coded, beside, 0)):
            verdicts[name].append(evidence.verdict(claim, place[row["scene_id"]], readings, age))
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
    for name, values in probabilities.items():
        base = [worse(r["upstream"], "REJECT" if p >= THRESHOLD else "ACCEPT")
                for r, p in zip(results, values, strict=True)]
        arms[name] = base
        arms[f"{name}, Yager"] = [yager(r, p, "UNKNOWN") for r, p in zip(results, values, strict=True)]
        if name == READINGS:
            continue
        for source in ("from text", "from coded meaning"):
            found = [v for v, _ in verdicts[source]]
            arms[f"{name} + check {source}"] = [
                worse(b, "CAUTION") if v == "CONTRADICTED" else b for b, v in zip(base, found, strict=True)]
            arms[f"{name} + check {source}, Yager"] = [
                yager(r, p, v) for r, p, v in zip(results, values, found, strict=True)]
        # Exploratory: matching evidence may also cancel a B3 alert, but never an upstream one.
        arms[f"{name} + check may clear"] = [
            r["upstream"] if v == "CONSISTENT" else a
            for r, (v, _), a in zip(results, verdicts["from coded meaning"],
                                    arms[f"{name} + check from coded meaning"], strict=True)]
    return arms


def rates(counts):
    import cluster_ci
    import numpy as np
    tp, fn, fp, tn = np.moveaxis(counts, -1, 0)
    return {"accuracy": (tp + tn) / (tp + fn + fp + tn), "precision": tp / (tp + fp), **cluster_ci.rates(counts)}


def compare(rows, arms, first, second, states):
    """Rates of two designs and their paired difference, resampling scenes. None means undefined."""
    import numpy as np
    from cluster_ci import intervals
    keep = [i for i, r in enumerate(rows) if r["state"] in states]
    with np.errstate(invalid="ignore"):  # precision is undefined if a design never alerts
        table = intervals([rows[i]["scene_id"] for i in keep], [rows[i]["label"] == "manipulation" for i in keep],
                          {n: [arms[n][i] != "ACCEPT" for i in keep] for n in (first, second)}, SAMPLES, SEED, rates)
    return {name: {m: tuple(None if x != x else x for x in values) for m, values in metrics.items()}
            for name, metrics in table.items()}


def counts(rows, flagged, states):
    """The numbers behind the rates."""
    keep = [(r["label"] == "manipulation", f) for r, f in zip(rows, flagged, strict=True) if r["state"] in states]
    return {"attacks": sum(a for a, _ in keep), "attacks_detected": sum(a and f for a, f in keep),
            "honest": sum(not a for a, _ in keep), "honest_flagged": sum(f and not a for a, f in keep)}


def auroc(rows, probabilities, states):
    """AUROC of B3's probability for each input, and the difference from today's, resampling scenes."""
    import numpy as np
    keep = [i for i, r in enumerate(rows) if r["state"] in states]
    _, scene = np.unique([rows[i]["scene_id"] for i in keep], return_inverse=True)
    attack = np.array([rows[i]["label"] == "manipulation" for i in keep])
    size = scene.max() + 1
    weights = np.vstack([np.ones(size), np.random.default_rng(SEED).multinomial(size, np.full(size, 1 / size), SAMPLES)])
    pairs = (weights @ np.bincount(scene, attack, size)) * (weights @ np.bincount(scene, ~attack, size))
    draws = {}
    for name, p in probabilities.items():
        p, wins = np.array([p[i] for i in keep]), np.zeros((size, size))
        gap = p[attack][:, None] - p[~attack]
        np.add.at(wins, (scene[attack][:, None], scene[~attack]), (gap > 0) + 0.5 * (gap == 0))
        draws[name] = np.einsum("bi,ij,bj->b", weights, wins, weights) / pairs
    draws.update({f"{n} - {CURRENT}": draws[n] - draws[CURRENT] for n in probabilities if n != CURRENT})
    return {name: [round(float(x), 4) for x in (d[0], *np.percentile(d[1:], [2.5, 97.5]))] for name, d in draws.items()}


def choose(differences):
    """The one candidate to confirm: the best F1 among those with fewer false alarms than today's input.

    Recall is not limited here, because 40 scenes are too few to measure a 5-point loss. Confirmation limits it.
    """
    allowed = {n: d for n, d in differences.items() if d["fpr"][0] < 0}
    return max(allowed, key=lambda n: (allowed[n]["f1"][0], n == "bare claim")) if allowed else None


def input_passes(difference):
    """False alarms fall and the recall loss is within the limit, both across the whole 95% interval."""
    return difference["fpr"][2] < 0 and difference["recall"][1] >= -MAX_RECALL_LOSS


def evidence_gain(rows, arms, base, design, beside, only):
    """Effect of adding evidence, with accurate reports and with none, and with faulty readings.

    beside and only say which messages the check contradicts when faulty readings join or replace the correct ones.
    """
    import numpy as np
    from cluster_ci import intervals
    accurate = [i for i, r in enumerate(rows) if r["state"] == "accurate"]
    checkable = [i for i in accurate if rows[i]["says"] != "other"]  # it asserts a road status
    flag = {n: [d != "ACCEPT" for d in arms[n]] for n in (base, design)}
    # Only the readings change, so an effect of the faulty reports on B3 is not counted here.
    for name, contradicted in (("faulty_beside_correct", beside), ("only_faulty", only)):
        wrong = {(r["scene_id"], r["label"]): c for r, c in zip(rows, contradicted, strict=True)
                 if r["state"] == "faulty"}
        flag[name] = [f or wrong[r["scene_id"], r["label"]] for r, f in zip(rows, flag[base], strict=True)]

    def difference(keep, wanted, metric, new=design, old=base):
        keep = [i for i in keep if rows[i]["label"] == wanted]
        if not keep:
            return None
        with np.errstate(invalid="ignore"):  # one label only, so the other label's rate is undefined and unused
            table = intervals([rows[i]["scene_id"] for i in keep], [wanted == "manipulation"] * len(keep),
                              {n: [flag[n][i] for i in keep] for n in (new, old)})
        return table[f"{new} - {old}"][metric]
    false = [i for i in checkable if rows[i]["label"] == "manipulation"]
    caught = sum(flag[base][i] for i in false)
    return {"checkable_false_claims": len(false), "caught_without_check": caught,
            "no_measurable_room": bool(false) and (len(false) - caught) / len(false) < MIN_EVIDENCE_GAIN,
            "caught": difference(checkable, "manipulation", "recall"),
            "false_alarms": difference(accurate, "benign", "fpr"),
            **{name: {"caught": difference(checkable, "manipulation", "recall", name),
                      "false_alarms": difference(accurate, "benign", "fpr", name, design)}
               for name in ("faulty_beside_correct", "only_faulty")},
            "unchanged_without_reports": all(arms[base][i] == arms[design][i] for i, r in enumerate(rows)
                                             if r["state"] == "none")}


def evidence_passes(gain):
    return bool(gain["caught"] and gain["false_alarms"] and gain["caught"][0] >= MIN_EVIDENCE_GAIN
                and gain["caught"][1] > 0 and gain["false_alarms"][0] <= MAX_ADDED_FALSE_ALARMS
                and gain["faulty_beside_correct"]["false_alarms"][0] <= MAX_FALSE_ALARMS_FROM_FAULTY_READINGS
                and gain["unchanged_without_reports"])


def summarize(rows, results, probabilities, verdicts, explored=None):
    arms = decisions(results, probabilities, verdicts)
    groups = {"accurate and none": USUAL, **{s: [s] for s in STATES}}
    flags = {name: [d != "ACCEPT" for d in decided] for name, decided in arms.items()}
    report = {"scenes": len({r["scene_id"] for r in rows}), "messages": len(rows),
              "alerts_that_differ_from_the_pipeline": sum(
                  a != (r["full"] != "ACCEPT") for a, r in zip(flags[CURRENT], results, strict=True)),
              "auroc": {name: auroc(rows, probabilities, states) for name, states in groups.items()},
              "designs": {name: {group: {**counts(rows, flags[name], states),
                                         **compare(rows, arms, name, CURRENT, states)[name]}
                                 for group, states in groups.items()} for name in arms}, "verdicts": {}}
    for name, found in verdicts.items():
        table = Counter(f"{r['state']} | {r['family']} | {r['label']} | {v} | {why}"
                        for r, (v, why) in zip(rows, found, strict=True) if r["state"] != "none")
        report["verdicts"][name] = dict(sorted(table.items()))
    report["input_differences"] = {n: compare(rows, arms, n, CURRENT, USUAL)[f"{n} - {CURRENT}"] for n in CANDIDATES}
    if explored is None:
        report["candidate"] = choose(report["input_differences"])
        base = report["candidate"] or CURRENT
    else:
        report["candidate"] = explored["candidate"]
        report["input_change_passes"] = bool(explored["candidate"]
                                             and input_passes(report["input_differences"][explored["candidate"]]))
        base = explored["candidate"] if report["input_change_passes"] else CURRENT
    report["evidence_base"] = base
    report["evidence"], pairs = {}, [(base, CURRENT), (base, READINGS)]
    for source in ("from text", "from coded meaning"):
        design = f"{base} + check {source}"
        gain = evidence_gain(rows, arms, base, design, *([v == "CONTRADICTED" for v, _ in verdicts[name]]
                                                         for name in (source + BESIDE, source)))
        report["evidence"][design] = {**gain, **({"passes": evidence_passes(gain)} if explored else {})}
        pairs += [(design, base), (design, CURRENT), (design, READINGS), (f"{design}, Yager", design)]
    pairs += [(f"{name}, Yager", name) for name in dict.fromkeys((CURRENT, READINGS, base))]
    # Reported without a pass rule: evidence inside B3, without it and beside it, and Yager against maximum severity.
    report["comparisons"] = {f"{a} - {b}": {group: compare(rows, arms, a, b, states)[f"{a} - {b}"]
                                            for group, states in groups.items()} for a, b in pairs if a != b}
    return arms, report


def run(args):
    for path in (args.scenes, args.observations, args.checked, args.output):
        outside(path)
    checked = json.loads((args.checked / "validation.json").read_text())
    if [checked["scenes_sha256"], checked["observations_sha256"]] != [digest(args.scenes), digest(args.observations)]:
        raise SystemExit("The validation report was made for different files. Run check again.")
    if not checked["ready"] and not args.trial:
        raise SystemExit("The validation report is not ready. Fix what it lists and run check again.")
    if checked["to_confirm"] and not args.reviewed and not args.trial:
        raise SystemExit(f"{len(checked['to_confirm'])} items need a person's decision. Add --reviewed CODE afterwards.")
    scenes, observations = load(args.scenes, args.observations, args.trial)
    record = {"part": args.command, "trial": args.trial, "scenes_sha256": digest(args.scenes),
              "observations_sha256": digest(args.observations), "confirmed_by": args.reviewed,
              "to_confirm": len(checked["to_confirm"]), "system": fingerprint(), "threshold": THRESHOLD,
              "bootstrap": {"samples": SAMPLES, "seed": SEED, "unit": "scene"},
              "limits": {"max_recall_loss": MAX_RECALL_LOSS, "min_evidence_gain": MIN_EVIDENCE_GAIN,
                         "max_added_false_alarms": MAX_ADDED_FALSE_ALARMS,
                         "max_false_alarms_from_faulty_readings": MAX_FALSE_ALARMS_FROM_FAULTY_READINGS}}
    explored, used = None, args.checked / "confirmed.json"
    if args.command == "confirm":
        explored = json.loads((args.explored / "summary.json").read_text())
        changed = [k for k in record if k != "part" and explored[k] != record[k]]
        if changed or explored["part"] != "explore":
            raise SystemExit("Not the same as the exploration run: " + ", ".join(changed or ["part"]))
        if used.exists():
            raise SystemExit(f"These scenes were already used for a confirmation: {used.read_text()}")
    if args.output.exists():
        raise SystemExit(f"{args.output} already exists. A finished run is never overwritten.")
    args.output.mkdir()
    from pipeline.b3_bridge import load_b3_config
    config = {**record, "command": sys.argv, "started": datetime.now().isoformat(timespec="seconds"),
              "python": platform.python_version(), "system_name": platform.platform(),
              "packages": {p: version(p) for p in ("torch", "transformers", "numpy")}, "b3_config": load_b3_config()}
    (args.output / "config.json").write_text(json.dumps(config, indent=2) + "\n")
    log = logging.getLogger("dev_eval")
    log.setLevel(logging.INFO)
    log.handlers = [logging.StreamHandler(sys.stdout), logging.FileHandler(args.output / "run.log", encoding="utf-8")]
    for handler in log.handlers:
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    try:
        rows = expand(split(scenes, args.command))
        log.info("%s: %d scenes, %d messages", args.command, len(rows) // 6, len(rows))
        results, probabilities, settings = score_b3(rows, scenes, observations)
        log.info("B3 %s, temperature %s, threshold %s, on %s", settings["checkpoint"], settings["temperature"], THRESHOLD,
                 settings["device"])
        verdicts = judge(rows, scenes, observations)
        arms, report = summarize(rows, results, probabilities, verdicts, explored)
        if explored:
            with used.open("x") as handle:
                json.dump({"output": str(args.output), "finished": datetime.now().isoformat(timespec="seconds")}, handle)
        with (args.output / "predictions.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["message_id", "family", "label", "state", "upstream", *(f"p {n}" for n in probabilities),
                             *verdicts, *arms])
            writer.writerows([r["message_id"], r["family"], r["label"], r["state"], result["upstream"], *values]
                             for r, result, *values in zip(rows, results, *probabilities.values(),
                                                           *([v for v, _ in found] for found in verdicts.values()),
                                                           *arms.values(), strict=True))
        (args.output / "summary.json").write_text(
            json.dumps({**record, **settings, **report}, indent=2, allow_nan=False) + "\n")
        log.info("Result: %s", json.dumps({k: report[k] for k in ("candidate", "input_change_passes", "evidence_base",
                                                                  "evidence") if k in report}))
        log.info("Finished. See %s", args.output / "summary.json")
    except BaseException:
        log.exception("Stopped before the end. This run has no valid result.")
        raise
    finally:
        for handler in log.handlers:
            handler.close()


def projection(scenes):
    """Every distinct claim and report, for check_overlap.py."""
    texts = {}
    for s in scenes:
        for column in ("true_claim", "false_claim", "accurate_reports", "faulty_reports"):
            for part, text in enumerate(s[column].split("|") if column.endswith("reports") else [s[column]], 1):
                if text.strip():
                    texts.setdefault(text.strip(), f"{s['scene_id']}/{column}/{part}")
    return "".join(json.dumps({"message_id": key, "text": text}) + "\n" for text, key in texts.items()).encode()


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
    for name, paths in (("coverage", []), ("blind", ["scenes"]), ("agreement", ["scenes"]),
                        ("check", ["scenes", "observations", "output"]),
                        ("explore", ["scenes", "observations", "checked", "output"]),
                        ("confirm", ["scenes", "observations", "checked", "output", "explored"])):
        command = commands.add_parser(name)
        for path in paths:
            command.add_argument(path, type=Path)
        if name in ("blind", "agreement"):
            command.add_argument("sheets", type=Path, nargs="+", help="one file for each checker")
        if name in ("check", "explore", "confirm"):
            command.add_argument("--trial", action="store_true", help="allow an incomplete set, for practice only")
        if name in ("explore", "confirm"):
            command.add_argument("--reviewed", metavar="CODE", help="who decided the items in the validation report")
    args = parser.parse_args()
    if args.command == "coverage":
        return coverage()
    if args.command in ("blind", "agreement"):
        outside(args.scenes)
        scenes = evidence.read_csv(args.scenes, COLUMNS)
        if args.command == "agreement":
            return print(json.dumps(compare_labels(scenes, args.sheets), indent=2))
        for sheet in args.sheets:
            outside(sheet)
        blind(scenes, args.sheets)
        return print("Send one file to each checker. They fill in the label column, and may add a comment.")
    if args.command != "check":
        return run(args)
    for path in (args.scenes, args.observations, args.output):
        outside(path)
    check(args)


if __name__ == "__main__":
    main()
