"""Train and compare the pilot candidates of B3_EXECUTION_PLAN.md. Production files are never touched.

    python papers/revision/b3_pilot.py lexical
    python papers/revision/b3_pilot.py train {B,C,D,E,N} --seed N --lr X
    python papers/revision/b3_pilot.py report OUT.json

Needs peft and the output of b3_pilot_data.py. Runs are kept in RUNS, outside Git. Training reads only the train
and validation parts. Only report scores the test part, for the learning rate with the lowest validation loss.
"""
import argparse
import hashlib
import itertools
import json
import os
import random
import time
from pathlib import Path

# The model library would otherwise fetch compiled kernels from the network whenever a model changes mode.
os.environ.update(USE_HUB_KERNELS="NO", HF_HUB_OFFLINE="1")

from run_benchmarks import predictor_for, v25b_message  # also puts the repository on sys.path

import numpy as np
import torch
from cluster_ci import intervals
from cp.claim_check import extract_claim
from pipeline.synthesizer import TemplateStyle, synthesize_message
from scipy.optimize import minimize_scalar
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "b3_eval/v25_finetune/data/pilot"
RUNS = DATA / "runs"
BASE = ROOT / "b3/solution_stb/b3_semantic_gate/model/semantic_gate_v3"
ENTAILMENT = DATA / "nli"  # cross-encoder/nli-deberta-v3-small, the same architecture, see B3_EXECUTION_PLAN.md
RELATIONS = ("supported", "contradicted", "insufficient")
SEEDS, RATES = (1, 2, 3), (1e-5, 5e-5, 2e-4)
EPOCHS, PATIENCE, SITUATIONS_PER_BATCH, MAX_LENGTH = 10, 2, 2, 256
AUXILIARY, RANKING, MARGIN = 0.25, 0.25, 0.5
IRRELEVANT = " Air temperature 14 degrees."


def part(name):
    return [json.loads(line) for line in (DATA / f"{name}.jsonl").open(encoding="utf-8")]


def decisive(rows):
    return np.array([r["relation"] != "insufficient" for r in rows])


def labels(rows):
    return np.array([r["label"] for r in rows])


def log_loss(p, y):
    p = np.clip(p, 1e-7, 1 - 1e-7)
    return float(-np.mean(np.where(y == 1, np.log(p), np.log(1 - p))))


def measure(rows, p):
    """All measures on examples with decisive evidence, and the alert rate on the others."""
    p, y, clear = np.asarray(p), labels(rows), decisive(rows)
    flag, q, t = p[clear] >= 0.5, p[clear], y[clear]
    tp, fp, fn, tn = (int(np.sum(a & b)) for a, b in
                      ((flag, t == 1), (flag, t == 0), (~flag, t == 1), (~flag, t == 0)))
    pairs, same = {}, {}
    for r, value, ok in zip([r for r, c in zip(rows, clear) if c], q, flag == (t == 1)):
        pairs.setdefault((r["situation"], r["shown_state"]), []).append(ok)
        same.setdefault((r["situation"], r["asserts"]), {})[r["label"]] = value
    return {"f1": 2 * tp / (2 * tp + fp + fn) if tp else 0.0, "recall": tp / (tp + fn), "fpr": fp / (fp + tn),
            "precision": tp / (tp + fp) if tp + fp else None, "counts": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
            "auroc": float(roc_auc_score(t, q)), "auprc": float(average_precision_score(t, q)),
            "log_loss": log_loss(q, t), "brier": float(np.mean((q - t) ** 2)),
            "both_claims_correct": float(np.mean([all(v) for v in pairs.values()])),
            "ranking_accuracy": float(np.mean([v[1] > v[0] for v in same.values()])),
            "alert_rate_without_decisive_evidence": float(np.mean(p[~clear] >= 0.5))}


# ---- lexical baselines ------------------------------------------------------------------------------------------

def crossed(row):
    """Every claim word next to every evidence word, so a linear model can compare the two."""
    claim, evidence = (sorted({w.strip(".,:;?!'") for w in row[k].lower().split()}) for k in ("claim", "evidence"))
    return " ".join(f"{a}|{b}" for a in claim for b in evidence)


INPUTS = {"claim": [lambda r: r["claim"]], "evidence": [lambda r: r["evidence"]],
          "joined": [lambda r: r["claim"] + " " + r["evidence"]],
          "fields": [lambda r: r["claim"], lambda r: r["evidence"]],
          "fields and word pairs": [lambda r: r["claim"], lambda r: r["evidence"], crossed]}
FEATURES = {"words": [dict(ngram_range=(1, 2))], "characters": [dict(analyzer="char_wb", ngram_range=(3, 5))],
            "both": [dict(ngram_range=(1, 2)), dict(analyzer="char_wb", ngram_range=(3, 5))]}


class Lexical:
    def __init__(self, columns, features, min_df, c):
        self.parts = [(f, TfidfVectorizer(sublinear_tf=True, min_df=min_df, **(
            dict(token_pattern=r"\S+") if f is crossed else options)))
            for f in INPUTS[columns] for options in (FEATURES[features][:1] if f is crossed else FEATURES[features])]
        self.model = LogisticRegression(C=c, max_iter=3000)

    def fit(self, rows):
        self.model.fit(hstack([v.fit_transform([f(r) for r in rows]) for f, v in self.parts]), labels(rows))
        return self

    def predict(self, rows):
        return self.model.predict_proba(hstack([v.transform([f(r) for r in rows]) for f, v in self.parts]))[:, 1]


def lexical():
    train, validation, results = part("train"), part("validation"), []
    for settings in itertools.product(INPUTS, FEATURES, (1, 2), (0.1, 1, 10, 100)):
        found = measure(validation, Lexical(*settings).fit(train).predict(validation))
        results.append({"settings": settings, **{k: found[k] for k in ("f1", "auroc", "log_loss", "both_claims_correct")}})
    results.sort(key=lambda r: (-r["f1"], r["log_loss"]))
    RUNS.mkdir(exist_ok=True)
    (RUNS / "lexical.json").write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    for name in INPUTS:
        print(name, next(r for r in results if r["settings"][0] == name))


# ---- B3 candidates ----------------------------------------------------------------------------------------------

def build(design):
    from b3_eval.v25_finetune import train_lora_mixed as trainer
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    start = ENTAILMENT if design in "NDE" else BASE
    model = AutoModelForSequenceClassification.from_pretrained(str(start), local_files_only=True)
    if design in "NDE":  # contradiction, entailment, neutral become honest = entailment, attack = contradiction
        old, model.classifier = model.classifier, torch.nn.Linear(model.config.hidden_size, 2)
        model.classifier.load_state_dict({"weight": old.weight[[1, 0]], "bias": old.bias[[1, 0]]})
        model.num_labels = model.config.num_labels = 2
    model.requires_grad_(False)
    model = get_peft_model(model, LoraConfig(
        r=trainer.LORA_R, lora_alpha=trainer.LORA_ALPHA, lora_dropout=trainer.LORA_DROPOUT, bias="none",
        target_modules=trainer.LORA_TARGETS, modules_to_save=["pooler.dense", "classifier"], task_type="SEQ_CLS"))
    relation = torch.nn.Linear(model.config.hidden_size, len(RELATIONS)) if design in "DE" else None
    parts = torch.nn.ModuleDict({"b3": model, **({"relation": relation} if relation else {})})
    return parts.to("cuda"), AutoTokenizer.from_pretrained(str(start), local_files_only=True)


def encode(tokenizer, rows, design):
    claims, evidence = [r["claim"] for r in rows], [r["evidence"] for r in rows]
    texts = [claims] if design == "B" else [claims, evidence] if design == "C" else [evidence, claims]  # premise first
    batch = tokenizer(*texts, padding=True, return_tensors="pt")
    if batch["input_ids"].shape[1] > MAX_LENGTH:
        raise SystemExit("An input would be cut off")
    return batch.to("cuda")


@torch.autocast("cuda", torch.bfloat16)
def loss_of(model, tokenizer, rows, design):
    out = model["b3"](**encode(tokenizer, rows, design), output_hidden_states=design in "DE")
    logits = out.logits.float()
    loss = torch.nn.functional.cross_entropy(logits, torch.tensor([r["label"] for r in rows], device="cuda"))
    if design in "DE":
        target = torch.tensor([RELATIONS.index(r["relation"]) for r in rows], device="cuda")
        loss = loss + AUXILIARY * torch.nn.functional.cross_entropy(
            model["relation"](out.hidden_states[-1][:, 0].float()), target)
    if design == "E":
        places = {(r["situation"], r["asserts"], r["label"]): i for i, r in enumerate(rows)
                  if r["relation"] != "insufficient"}
        false, honest = zip(*((i, places[s, a, 0]) for (s, a, y), i in places.items() if y == 1))
        margin = logits[:, 1] - logits[:, 0]
        loss = loss + RANKING * torch.relu(MARGIN - margin[list(false)] + margin[list(honest)]).mean()
    return loss


@torch.autocast("cuda", torch.bfloat16)
@torch.no_grad()
def predict(model, tokenizer, rows, design):
    model.eval()
    logits = [model["b3"](**encode(tokenizer, rows[i:i + 32], design)).logits.float().cpu()
              for i in range(0, len(rows), 32)]
    return torch.softmax(torch.cat(logits).double(), 1)[:, 1].numpy()


def trainable(model):
    return {k: v.detach().cpu().clone() for k, v in model.named_parameters() if v.requires_grad}


def folder(design, seed, lr):
    return RUNS / f"{design}_seed{seed}_lr{lr:g}"


def train(design, seed, lr):
    from b3_eval.v25_finetune.train_lora_mixed import GRAD_CLIP, WARMUP_RATIO, WEIGHT_DECAY, set_seed
    from transformers import get_linear_schedule_with_warmup
    target = folder(design, seed, lr)
    target.mkdir(parents=True, exist_ok=False)
    set_seed(seed)
    rows, validation = part("train"), part("validation")
    clear, truth = decisive(validation), labels(validation)
    blocks = [list(g) for _, g in itertools.groupby(rows, key=lambda r: r["situation"])]
    model, tokenizer = build(design)
    parameters = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(parameters, lr=lr, weight_decay=WEIGHT_DECAY)
    steps = EPOCHS * -(-len(blocks) // SITUATIONS_PER_BATCH)
    schedule = get_linear_schedule_with_warmup(optimizer, int(steps * WARMUP_RATIO), steps)
    rng, best, history, started = random.Random(seed), None, [], time.perf_counter()
    for epoch in range(1, EPOCHS + 1):
        model.train()
        rng.shuffle(blocks)
        total = 0.0
        for i in range(0, len(blocks), SITUATIONS_PER_BATCH):
            loss = loss_of(model, tokenizer, sum(blocks[i:i + SITUATIONS_PER_BATCH], []), design)
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(parameters, GRAD_CLIP)
            optimizer.step()
            schedule.step()
            total += loss.item()
        p = predict(model, tokenizer, validation, design)
        found = measure(validation, p)
        history.append({"epoch": epoch, "train_loss": total * SITUATIONS_PER_BATCH / len(blocks),
                        **{k: found[k] for k in ("log_loss", "f1", "auroc", "both_claims_correct")}})
        print(design, seed, lr, history[-1], flush=True)
        if best is None or found["log_loss"] < best["log_loss"]:
            best = {"epoch": epoch, **found}
            torch.save(trainable(model), target / "best.pt")
        elif epoch - best["epoch"] >= PATIENCE:
            break
    assert clear.any() and truth[clear].mean() == 0.5
    (target / "run.json").write_text(json.dumps(
        {"design": design, "seed": seed, "lr": lr, "best": best, "history": history,
         "seconds": round(time.perf_counter() - started, 1), "gpu": torch.cuda.get_device_name(),
         "torch": torch.__version__, "manifest_sha256": hashlib.sha256((DATA / "manifest.json").read_bytes()).hexdigest()},
        indent=1) + "\n", encoding="utf-8")


def runs(design):
    found = [json.loads(p.read_text()) for p in sorted(RUNS.glob(f"{design}_*/run.json"))]
    by_rate = {lr: [r for r in found if r["lr"] == lr] for lr in RATES}
    complete = {lr: g for lr, g in by_rate.items() if sorted(r["seed"] for r in g) == list(SEEDS)}
    if not complete:
        return None, found
    return min(complete, key=lambda lr: np.mean([r["best"]["log_loss"] for r in complete[lr]])), found


# ---- comparison ---------------------------------------------------------------------------------------------------

def incumbent(rows):
    """Today's model on the claim, on claim and evidence, and on the scene report with the evidence inside."""
    from b3_format import score
    predictor, _ = predictor_for(None, None, None)
    def report(row):
        message = v25b_message(0, row["claim"])
        message["scene_context"]["rsu_messages"] = [row["evidence"]]
        return [synthesize_message([message], {}, "urban", template=s)["text"] for s in TemplateStyle]
    texts = {"A, claim": [[r["claim"]] for r in rows], "A, claim and evidence": [[r["claim"] + " " + r["evidence"]] for r in rows],
             "A, scene report with evidence": [report(r) for r in rows]}
    return {name: np.array([np.mean(x) for x in np.reshape(score(predictor, sum(groups, []))[0], (len(rows), -1))])
            for name, groups in texts.items()}


def rule(rows, coded):
    """Attack probability from the direct rule. 0.5 minus a little means that it cannot judge the claim."""
    p = []
    for row in rows:
        said = row["asserts"] if coded else None
        if not coded and row["family"] in ("clearance", "closure"):
            status = extract_claim(row["claim"])[0]
            said = {"CLEAR": 0, "BLOCKED": 1}.get(status)
        state = row["shown_state"]  # the rule reads the measurements without error
        p.append(0.49 if said is None or state is None else float(said != state))
    return np.array(p)


def temperature(p, y):
    """One temperature on the log odds, fitted on the calibration part."""
    odds = np.log(np.clip(p, 1e-7, 1 - 1e-7) / np.clip(1 - p, 1e-7, 1 - 1e-7))
    return float(minimize_scalar(lambda t: log_loss(1 / (1 + np.exp(-odds / t)), y), bounds=(0.05, 20), method="bounded").x)


def rescale(p, t):
    odds = np.log(np.clip(p, 1e-7, 1 - 1e-7) / np.clip(1 - p, 1e-7, 1 - 1e-7))
    return 1 / (1 + np.exp(-odds / t))


def describe(rows, p, calibration, p_calibration, altered=None):
    clear = decisive(calibration)
    t = temperature(p_calibration[clear], labels(calibration)[clear])
    scaled = measure(rows, rescale(p, t))
    result = {**measure(rows, p), "temperature": t, "log_loss_scaled": scaled["log_loss"], "brier_scaled": scaled["brier"],
              "by_family": {f: measure([r for r in rows if r["family"] == f], p[[r["family"] == f for r in rows]])["counts"]
                            for f in sorted({r["family"] for r in rows})}}
    if altered is not None:
        result["irrelevant_sentence"] = {"mean_change": float(np.mean(np.abs(altered - p))),
                                         "changed_decisions": int(np.sum((altered >= 0.5) != (p >= 0.5)))}
    return result


def report(output):
    train_rows, calibration, test = part("train"), part("calibration"), part("test")
    altered = [{**r, "evidence": r["evidence"] + IRRELEVANT} for r in test]
    grid = json.loads((RUNS / "lexical.json").read_text())
    result, flags = {"settings": {}, "validation": {}, "test": {}, "differences": {}}, {}
    clear, predictions = decisive(test), [dict(id=r["id"]) for r in test]

    def keep(name, p):
        flags.setdefault(name.split(", seed")[0], []).append((np.asarray(p) >= 0.5)[clear])
        for row, value in zip(predictions, p):
            row[name] = round(float(value), 6)

    chosen = {name: next(r for r in grid if r["settings"][0] == name) for name in INPUTS}
    primary = "TF-IDF, " + grid[0]["settings"][0]
    for name, best in chosen.items():
        model, label = Lexical(*best["settings"]).fit(train_rows), f"TF-IDF, {name}"
        p = model.predict(test)
        result["settings"][label], result["validation"][label] = best["settings"], {k: best[k] for k in best if k != "settings"}
        result["test"][label] = describe(test, p, calibration, model.predict(calibration), model.predict(altered))
        keep(label, p)
    for name, coded in (("Direct rule, text extractor", False), ("Direct rule, coded meaning", True)):
        p = rule(test, coded)
        result["test"][name] = {**measure(test, p), "judged": int(np.sum(p[clear] != 0.49)), "of": int(clear.sum())}
        keep(name, p)
    old, old_calibration = incumbent(test), incumbent(calibration)
    for name, p in old.items():
        result["test"][name] = describe(test, p, calibration, old_calibration[name])
        keep(name, p)
    for design in "BCNDE":
        lr, found = runs(design)
        result["validation"][design] = [{k: r[k] for k in ("seed", "lr", "seconds")} | {
            k: r["best"][k] for k in ("epoch", "log_loss", "f1", "both_claims_correct")} for r in found]
        if lr is None:
            continue
        result["settings"][design] = {"lr": lr}
        model, tokenizer = build(design)
        if design == "N":  # the entailment model before any training
            p = predict(model, tokenizer, test, design)
            result["test"]["N0, not trained"] = describe(test, p, calibration, predict(model, tokenizer, calibration, design),
                                                         predict(model, tokenizer, altered, design))
            keep("N0, not trained", p)
        for seed in SEEDS:
            state = torch.load(folder(design, seed, lr) / "best.pt", weights_only=True)
            if set(state) != set(trainable(model)):
                raise SystemExit("The saved run does not fit the model")
            model.load_state_dict(state, strict=False)
            p = predict(model, tokenizer, test, design)
            result["test"][f"{design}, seed {seed}"] = describe(
                test, p, calibration, predict(model, tokenizer, calibration, design), predict(model, tokenizer, altered, design))
            keep(f"{design}, seed {seed}", p)
        del model
    rows = [r for r, c in zip(test, clear) if c]
    truth = np.tile(labels(rows) == 1, len(SEEDS))
    for first, second in (("C", primary), ("N", primary), ("N", "N0, not trained"), ("N", "C"), ("N", "TF-IDF, fields and word pairs"), ("N", "TF-IDF, joined"),
                          ("N", "A, scene report with evidence"), ("N", "Direct rule, text extractor"),
                          ("D", primary), ("E", primary), ("D", "N"), ("E", "N")):
        if first in flags and second in flags:
            a, b = (np.concatenate(flags[n] if len(flags[n]) == len(SEEDS) else flags[n] * len(SEEDS)) for n in (first, second))
            result["differences"][f"{first} - {second}"] = {
                unit: intervals([r[unit] for r in rows] * len(SEEDS), truth, {first: a, second: b})[f"{first} - {second}"]
                for unit in ("situation", "wording")}
    result["primary_lexical"] = primary
    result["manifest"] = json.loads((DATA / "manifest.json").read_text())
    with open(output, "x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=1) + "\n")
    with open(Path(output).with_suffix(".jsonl"), "x", encoding="utf-8") as stream:
        stream.writelines(json.dumps(row) + "\n" for row in predictions)
    for name, m in result["test"].items():
        print(f"{name:40} F1 {m['f1']:.3f} recall {m['recall']:.3f} FPR {m['fpr']:.3f} both {m['both_claims_correct']:.3f}")
    print(json.dumps(result["differences"], indent=1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("lexical")
    training = commands.add_parser("train")
    training.add_argument("design", choices="BCDEN")
    training.add_argument("--seed", type=int, choices=SEEDS, required=True)
    training.add_argument("--lr", type=float, choices=RATES, required=True)
    commands.add_parser("report").add_argument("output")
    args = parser.parse_args()
    if args.command == "train":
        train(args.design, args.seed, args.lr)
    else:
        lexical() if args.command == "lexical" else report(args.output)
