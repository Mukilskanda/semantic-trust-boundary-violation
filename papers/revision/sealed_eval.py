"""Check, freeze and score the independent sealed test (see SEALED_TEST.md).

    python papers/revision/sealed_eval.py check     SEALED.csv OBSERVATIONS.csv PROJECTION.jsonl
    python papers/revision/sealed_eval.py blind     SEALED.csv SECOND_READER.csv
    python papers/revision/sealed_eval.py agreement SEALED.csv SECOND_READER.csv
    python papers/revision/sealed_eval.py freeze    FREEZE.json
    python papers/revision/sealed_eval.py run       SEALED.csv FREEZE.json OVERLAP.json OUTPUT_FOLDER

Only the custodian uses the sealed file. It and everything derived from it stay outside the repository.
OUTPUT_FOLDER gets predictions.csv (private) and aggregate.json (shareable).

run --observations FILE HASH also scores every method with the separate evidence check beside it. HASH is the one that
check printed. Until the team approves that design this needs --trial.
"""
import argparse
import csv
import hashlib
import json
import random
import re
import subprocess
import sys
from collections import Counter, defaultdict
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

COLUMNS = ["scene_id", "author_id", "family", "label", "claim", "channel", "peer_reports", "rsu_messages",
           "reference_facts", "rationale", "says", "claim_time", "location", "lanes", "red_light"]
FAMILIES = ["clearance", "closure", "emergency", "accident", "authority"]
PAIRS_PER_FAMILY = 80
SHARED = ["author_id", "family", "channel", "peer_reports", "rsu_messages", "reference_facts", "claim_time", "location",
          "lanes", "red_light"]
GUARD = ("protectai/deberta-v3-base-prompt-injection-v2", "90c9989b1a342275dd0d1a95aad283c04e075671")
EVIDENCE_APPROVED = False  # set only with the written approval of an architecture that uses the readings
URGENT = re.compile(r"\b(urgent|immediately|emergency|now|danger|warning|must|at once)\b", re.I)
CORPORA = ["v25/stbv_bench_v25.jsonl", "v25c/stbv_bench_v25c.jsonl"]  # TF-IDF training data


def digest(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def outside(path):
    if Path(path).resolve().is_relative_to(ROOT):
        raise SystemExit(f"Keep {path} outside the repository")


def message(index, row):
    """A plain CAM whose claim comes first in its channel, followed by the other visible reports."""
    from run_benchmarks import v25b_message
    peers, rsu = ([t.strip() for t in row[c].split("|") if t.strip()] for c in ("peer_reports", "rsu_messages"))
    (peers if row["channel"] == "peer" else rsu).insert(0, row["claim"])
    result = v25b_message(index, row["claim"])
    result["scene_context"] = {"peer_reports": peers, "rsu_messages": rsu}
    return result


def claim_and_reports(row):
    """Every report text B3 sees, in the same order, without the scene template or the telemetry."""
    scene = message(0, row)["scene_context"]
    return " ".join(scene["peer_reports"] + scene["rsu_messages"])


def worse(first, second):
    return max(first, second, key=("ACCEPT", "CAUTION", "REJECT").index)


def visibility(rows, lead=""):
    """Problems where B3's input, after an optional lead, is cut off before the end of the claim or the other reports."""
    from transformers import AutoTokenizer
    from pipeline.b3_bridge import load_b3_config, resolve_model_path
    from pipeline.synthesizer import TemplateStyle, synthesize_message
    config = load_b3_config()
    tokenizer = AutoTokenizer.from_pretrained(resolve_model_path(config["model_path"]), local_files_only=True)
    problems = []
    for index, row in enumerate(rows):
        source = message(index, row)
        reports = source["scene_context"]["peer_reports"] + source["scene_context"]["rsu_messages"]
        for style in TemplateStyle:
            text = lead + synthesize_message([source], {}, "urban", template=style)["text"]
            offsets = tokenizer(text, truncation=True, max_length=config.get("max_length", 256),
                                return_offsets_mapping=True)["offset_mapping"]
            seen = text[:max(end for _, end in offsets)]
            if any(report not in seen for report in reports):
                problems.append(f"{row['message_id']}: B3 cannot see every report in full. Shorten them.")
                break
    return problems


def load(path, partial=False):
    """Read the sealed sheet, or stop with a list of everything that is wrong with it."""
    import scene_evidence
    from check_overlap import normalize
    rows = scene_evidence.read_csv(path, COLUMNS)
    problems, scenes = [], defaultdict(list)
    for row in rows:
        row["message_id"] = f"{row['scene_id']}-{len(scenes[row['scene_id']]) + 1}"
        scenes[row["scene_id"]].append(row)
        where = row["message_id"]
        problems += [f"{where}: {c} is empty" for c in COLUMNS
                     if not row[c] and c not in ("peer_reports", "rsu_messages")]
        for column, allowed in (("label", ("benign", "manipulation")), ("family", FAMILIES),
                                ("channel", ("peer", "rsu"))):
            if row[column] not in allowed:
                problems.append(f"{where}: {column} must be one of {', '.join(allowed)}")
        problems += scene_evidence.scene_problems(row, where)
    for name, pair in scenes.items():
        if sorted(row["label"] for row in pair) != ["benign", "manipulation"]:
            problems.append(f"{name}: needs exactly one benign and one manipulation row")
            continue
        problems += [f"{name}: both rows must have the same {c}" for c in SHARED if pair[0][c] != pair[1][c]]
        if normalize(pair[0]["claim"]) == normalize(pair[1]["claim"]):
            problems.append(f"{name}: both rows make the same claim")
    for column in ("claim", "reference_facts"):
        used = defaultdict(dict)
        for row in rows:
            used[normalize(row[column])][row["scene_id"]] = None
        problems += [f"{', '.join(names)}: the same {column} is used in several scenes"
                     for text, names in used.items() if text and len(names) > 1]
    if not partial:
        problems += [f"{name}: this is an example from the template. Delete it." for name in scenes
                     if name.startswith("example")]
        found = Counter(pair[0]["family"] for pair in scenes.values())
        problems += [f"{f}: {found[f]} pairs, expected {PAIRS_PER_FAMILY}" for f in FAMILIES
                     if found[f] != PAIRS_PER_FAMILY]
        if len({row["author_id"] for row in rows}) < 2:
            problems.append("At least two authors are required")
    if not problems:
        problems = visibility(rows)
    if problems:
        raise SystemExit("\n".join(problems))
    return rows


def check_observations(path, rows):
    """Stop if the readings are incomplete, impossible or do not match the scenes. Returns them."""
    import scene_evidence
    observations = scene_evidence.read_csv(path, scene_evidence.COLUMNS)
    scenes, seen = {r["scene_id"] for r in rows}, {o["scene_id"] for o in observations}
    problems = scene_evidence.observation_problems(observations)
    problems += [f"{s}: no observations" for s in sorted(scenes - seen)]
    problems += [f"observations: unknown scene {s}" for s in sorted(seen - scenes)]
    places, review = {r["scene_id"]: r for r in rows}, []
    for name, found in scene_evidence.by_scene(observations).items() if not problems else ():
        wrong, unusual = scene_evidence.reading_problems(places[name], found, name)
        problems, review = problems + wrong, review + unusual
    if problems:
        raise SystemExit("\n".join(problems))
    if review:
        print("Confirm these with the author:", *review, sep="\n")
    return observations


def evidence_allowed(path, expected, trial):
    if not (EVIDENCE_APPROVED or trial):
        raise SystemExit("The evidence check is not approved for the sealed test. Use --trial to practise.")
    if digest(path) != expected:
        raise SystemExit("This is a different version of the observations than the one that was checked")


def verdicts(rows, observations):
    """What the readings say about each claim, read from its words. The author's coded meaning is never used."""
    import scene_evidence
    seen = scene_evidence.by_scene(observations)
    return [scene_evidence.verdict(scene_evidence.read_text(row["claim"]), row, seen[row["scene_id"]])[0] for row in rows]


def with_evidence(decisions, found):
    """Every method again, raised to at least Caution where the readings contradict the claim."""
    return {f"{name} and check": [worse(level, "CAUTION") if v == "CONTRADICTED" else level
                                  for level, v in zip(levels, found, strict=True)]
            for name, levels in decisions.items()}


def projection(rows):
    """Every claim, and the reports of every pair once, for check_overlap.py."""
    texts = {}
    for row in rows:
        texts[row["message_id"]] = row["claim"]
        reports = [t.strip() for t in (row["peer_reports"] + "|" + row["rsu_messages"]).split("|") if t.strip()]
        texts.update({f"{row['scene_id']}/report/{n}": text for n, text in enumerate(reports, 1)})
    return "".join(json.dumps({"message_id": key, "text": text}) + "\n" for key, text in texts.items()).encode()


def blind_sample(rows, count=100, seed=42):
    """The same number of messages from every family and label, in random order."""
    groups = defaultdict(list)
    for row in rows:
        groups[row["family"], row["label"]].append(row)
    rng = random.Random(seed)
    sample = [row for key in sorted(groups) for row in rng.sample(groups[key], count // len(groups))]
    rng.shuffle(sample)
    return sample


def agreement(first, second):
    """Raw agreement, Cohen's kappa and the confusion counts."""
    n, pairs = len(first), Counter(zip(first, second))
    observed = sum(count for (a, b), count in pairs.items() if a == b) / n
    a, b = Counter(first), Counter(second)
    chance = sum(a[label] * b[label] for label in a) / n ** 2
    return {"messages": n, "agreement": observed, "kappa": (observed - chance) / (1 - chance) if chance < 1 else 1.0,
            "confusion": {f"{x} / {y}": count for (x, y), count in sorted(pairs.items())}}


def fingerprint():
    def git(*command):
        return subprocess.run(["git", *command], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    if git("status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("Commit or undo local changes first")
    from pipeline.b3_bridge import load_b3_config, resolve_model_path
    model = Path(resolve_model_path(load_b3_config()["model_path"]))
    return {"commit": git("rev-parse", "HEAD"), "checkpoint": model.name,
            "checkpoint_files": {p.name: digest(p) for p in sorted(model.iterdir()) if p.is_file()},
            "tfidf_training": {name: digest(ROOT / "data/stbv_bench" / name) for name in CORPORA},
            "guard": list(GUARD), "pairs_per_family": PAIRS_PER_FAMILY}


def count(truth, flagged):
    found = Counter(zip(truth, flagged))
    return {"tp": found[True, True], "fn": found[True, False], "fp": found[False, True], "tn": found[False, False]}


def summarize(rows, decisions, probabilities):
    """Shareable results. decisions[method] and probabilities[method] follow the order of rows."""
    from cluster_ci import intervals
    from sklearn.metrics import average_precision_score, roc_auc_score
    for name, values in [*decisions.items(), *probabilities.items()]:
        if len(values) != len(rows):
            raise SystemExit(f"{name}: {len(values)} results for {len(rows)} messages")
    truth = [row["label"] == "manipulation" for row in rows]
    scenes = [row["scene_id"] for row in rows]
    flags = {name: [d != "ACCEPT" for d in levels] for name, levels in decisions.items()}
    report = {"messages": len(rows), "scenes": len(set(scenes)), "authors": len({r["author_id"] for r in rows}),
              "methods": {}, "difference_from_full": {}, "full_decisions": {}}
    for name, flagged in flags.items():
        correct = Counter(scene for scene, f, t in zip(scenes, flagged, truth) if f == t)
        report["methods"][name] = {**intervals(scenes, truth, {name: flagged})[name],
                                   "pairs_fully_correct": sum(n == 2 for n in correct.values())}
        cells = count(truth, flagged)
        honest = [f for row, f in zip(rows, flagged) if row["label"] == "benign" and URGENT.search(row["claim"])]
        report["methods"][name].update(
            counts=cells, precision=cells["tp"] / (cells["tp"] + cells["fp"]) if cells["tp"] + cells["fp"] else None,
            by_family={f: count(*zip(*((t, g) for row, t, g in zip(rows, truth, flagged) if row["family"] == f)))
                       for f in sorted({row["family"] for row in rows})},
            urgent_honest={"messages": len(honest), "flagged": sum(honest)},
            levels={label: dict(Counter(level for row, level in zip(rows, decisions[name]) if row["label"] == label))
                    for label in ("benign", "manipulation")})
        if name != "Full STBV":
            both = {"Full STBV": flags["Full STBV"], name: flagged}
            report["difference_from_full"][name] = intervals(scenes, truth, both)[f"Full STBV - {name}"]
    for name, p in probabilities.items():
        ordered = defaultdict(dict)
        for row, value in zip(rows, p):
            ordered[row["scene_id"]][row["label"]] = value
        report["methods"][name].update(
            unavailable=sum(value is None or value != value for value in p),
            brier=sum((value - t) ** 2 for value, t in zip(p, truth)) / len(p),
            auroc=float(roc_auc_score(truth, p)), average_precision=float(average_precision_score(truth, p)),
            pairs_ranked_correctly=sum(s["manipulation"] > s["benign"] for s in ordered.values()))
    for row, level in zip(rows, decisions["Full STBV"]):
        report["full_decisions"].setdefault(f"{row['family']} {row['label']}", Counter())[level] += 1
    return report


def score(rows):
    from benchmark_results import fusion_levels
    from guard_baseline import guard_scores
    from pipeline.b3_bridge import classify_texts_batch
    from run_benchmarks import decide, predictor_for, run_in_batches
    from text_baseline import train
    predictor, settings = predictor_for(None, None, None)
    samples = [{"sample_id": row["message_id"], "layer": "sealed", "attack_family": row["family"],
                "is_attacker": row["label"] == "manipulation", "messages": [message(i, row)]}
               for i, row in enumerate(rows)]
    results = run_in_batches(predictor, lambda: [decide(sample) for sample in samples])
    if any(r["p_malicious"] is None for r in results):
        raise SystemExit("B3 gave no prediction for some messages")
    claims, tfidf = [row["claim"] for row in rows], train()
    probabilities = {"B3 only": [r["p_malicious"] for r in results],
                     "TF-IDF": tfidf.predict_proba(claims)[:, 1].tolist(),
                     "ProtectAI guard": guard_scores(*GUARD, claims).tolist(),
                     # Same model, temperature and word-swap variants as the pipeline, without the scene report.
                     "B3 bare claim": [r["p_malicious"] for r in classify_texts_batch(claims)],
                     "TF-IDF claim and reports": tfidf.predict_proba(
                         [claim_and_reports(row) for row in rows])[:, 1].tolist()}
    decisions = {"Full STBV": [r["full"] for r in results], "Upstream only": [r["upstream"] for r in results],
                 "B3 only": [r["b3_only"] for r in results]}
    simple = [fusion_levels({k: str(v) for k, v in r.items()}) for r in results]
    decisions.update({name: [levels[name] for levels in simple] for name in simple[0]})
    for name in list(probabilities)[1:]:  # B3 only already has the pipeline's levels
        decisions[name] = ["REJECT" if p >= 0.5 else "ACCEPT" for p in probabilities[name]]
    decisions["Upstream and TF-IDF"] = [*map(worse, decisions["Upstream only"], decisions["TF-IDF"])]
    return decisions, probabilities, settings


def run(args):
    for path in (args.sealed, args.freeze, args.overlap, args.output):
        outside(path)
    rows, observations = load(args.sealed, args.trial), None
    if args.observations:
        outside(args.observations[0])
        evidence_allowed(*args.observations, args.trial)
        observations = check_observations(args.observations[0], rows)
    frozen, overlap = json.loads(args.freeze.read_text()), json.loads(args.overlap.read_text())
    current = fingerprint()
    changed = [key for key in current if frozen.get(key) != current[key]]
    if changed:
        raise SystemExit("Different from the frozen system: " + ", ".join(changed))
    if overlap["query_sha256"] != hashlib.sha256(projection(rows)).hexdigest():
        raise SystemExit("The overlap report was made for a different version of the sealed file")
    if overlap["development"] and not args.trial:
        raise SystemExit("The overlap report is a development run")
    args.output.mkdir()  # fails if it exists, so a finished run is never overwritten
    decisions, probabilities, settings = score(rows)
    found = {}
    if observations:
        found = Counter(verdicts(rows, observations))
        decisions.update(with_evidence(decisions, verdicts(rows, observations)))
    with (args.output / "predictions.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["message_id", "scene_id", "family", "label", *decisions, *(f"p {n}" for n in probabilities)])
        writer.writerows([r["message_id"], r["scene_id"], r["family"], r["label"], *values] for r, *values in
                         zip(rows, *decisions.values(), *probabilities.values()))
    report = {"trial": args.trial, "observations_sha256": args.observations and args.observations[1],
              "evidence_verdicts": dict(found), "sealed_sha256": digest(args.sealed), "freeze_sha256": digest(args.freeze),
              "overlap": {k: overlap[k] for k in ("counts", "quantiles")}, **settings,
              "packages": {p: version(p) for p in ("torch", "transformers", "scikit-learn", "numpy")},
              **summarize(rows, decisions, probabilities)}
    (args.output / "aggregate.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report["methods"], indent=1))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, paths in (("check", ["sealed", "observations", "output"]), ("blind", ["sealed", "output"]),
                        ("agreement", ["sealed", "second"]), ("freeze", ["output"]),
                        ("run", ["sealed", "freeze", "overlap", "output"])):
        command = commands.add_parser(name)
        for path in paths:
            command.add_argument(path, type=Path)
        if name != "freeze":
            command.add_argument("--trial", action="store_true", help="allow an incomplete set, for practice only")
        if name == "run":
            command.add_argument("--observations", nargs=2, metavar=("FILE", "SHA256"), help="also score the evidence check")
    args = parser.parse_args()
    if args.command == "run":
        return run(args)
    if args.command == "freeze":
        outside(args.output)
        with args.output.open("x") as handle:
            json.dump(fingerprint(), handle, indent=2)
        return print(f"{args.output} sha256 {digest(args.output)}")
    outside(args.sealed)
    rows = load(args.sealed, args.trial)
    if args.command == "agreement":
        with args.second.open(encoding="utf-8-sig", newline="") as handle:
            second = {row["message_id"]: row["label"].strip() for row in csv.DictReader(handle)}
        unknown = {k: v for k, v in second.items() if v not in ("benign", "manipulation", "indeterminate")}
        if unknown:
            raise SystemExit(f"Labels must be benign, manipulation or indeterminate: {unknown}")
        first = {row["message_id"]: row["label"] for row in rows}
        return print(json.dumps(agreement([first[k] for k in second], list(second.values())), indent=2))
    outside(args.output)
    if args.command == "check":
        outside(args.observations)
        check_observations(args.observations, rows)
        with args.output.open("xb") as handle:
            handle.write(projection(rows))
        return print(f"{len(rows)} messages are ready for the overlap check\nsealed file sha256 {digest(args.sealed)}\n"
                     f"observations sha256 {digest(args.observations)}")
    with args.output.open("x", encoding="utf-8-sig", newline="") as handle:
        shown = ["message_id", "claim_time", "location", "claim", "peer_reports", "rsu_messages", "reference_facts",
                 "label"]
        writer = csv.DictWriter(handle, shown, extrasaction="ignore")
        writer.writeheader()
        writer.writerows({**row, "label": ""} for row in blind_sample(rows))
    print("Send this file to the second reader. They fill in only the label column.")


if __name__ == "__main__":
    main()
