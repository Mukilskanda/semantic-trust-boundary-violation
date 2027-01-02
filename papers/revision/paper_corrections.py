"""Evidence for the corrections of the paper: confidence on v2.5b, copies and template reuse in ITE-Bench.

    python papers/revision/paper_corrections.py papers/revision/results/paper_corrections.json

Reads recorded decisions and training files. Only the template control runs a model, the earlier mixed
checkpoint, on three attacks for each template. Needs STBV_Research_Assets/ and both checkpoints.
"""
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

import run_benchmarks as rb  # also puts the repository on sys.path
from check_overlap import find

sys.path.append(str(rb.ROOT / "ite_bench"))
import build_ite_bench as builder

RESULTS = Path(__file__).resolve().parent / "results"


def recorded(name):
    with (RESULTS / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def reliability(p, y):
    """Expected calibration error with ten equal bins, and the rows (n, mean score, share of attacks)."""
    p, y = np.asarray(p), np.asarray(y, dtype=float)
    bins = np.clip((p * 10).astype(int), 0, 9)
    table = [(int((bins == k).sum()), float(p[bins == k].mean()), float(y[bins == k].mean()))
             if (bins == k).any() else (0, None, None) for k in range(10)]
    return sum(n * abs(a - b) for n, a, b in table if n) / len(p), table


def ite_copies(rows):
    """What the significance tests counted: messages gained by a layer, and the attack types behind them."""
    attacks = [r for r in rows if r["is_attacker"] == "True"]
    outcomes = defaultdict(set)
    for r in attacks:
        outcomes[r["layer"], r["attack_family"]].add((r["upstream"], r["b3_only"], r["full"]))
    gained = Counter((r["layer"], r["attack_family"]) for r in attacks if r["b3_only"] == "ACCEPT" != r["full"])
    return {"attacks": len(attacks), "non_semantic_types": sum(layer != "B3" for layer, _ in outcomes),
            "non_semantic_types_with_one_outcome": sum(len(o) == 1 for (layer, _), o in outcomes.items() if layer != "B3"),
            "gained_over_b3": sum(gained.values()), "types_behind_the_gain": len(gained)}


def templates():
    """The longest fixed part of each semantic ITE-Bench template."""
    for family in builder.B3_FAMILY_SUBSET:
        for group in builder.MALICIOUS_CORE[family].values():
            for core in group:
                text = core if isinstance(core, str) else core[0]
                yield max(re.split(r"\{\w+\}", text), key=len).strip(" .,").lower()


def main():
    rows = recorded("v25b_hardmined.csv")
    ece, table = reliability([float(r["p_malicious"]) for r in rows], [r["is_attacker"] == "True" for r in rows])
    ite = recorded("ite_hardmined.csv")
    parts, used, control = sorted(set(templates())), Counter(), []
    for sample in rb.load("ite"):
        if sample["layer"] == "B3" and sample["is_attacker"]:
            text = sample["messages"][-1]["scene_context"]["peer_reports"][0].lower()
            part = max((t for t in parts if t in text), key=len)
            used[part] += 1
            if used[part] <= 3:
                control.append(sample)
    copies = {}
    for name in ("mixed", "hardmine"):
        path = find(f"b3_eval/v25_finetune/data/{name}_train_split.jsonl")
        texts = [json.loads(line)["text"].lower() for line in path.open(encoding="utf-8")]
        counts = [sum(t in text for text in texts) for t in used]
        copies[name] = {"templates_found": sum(c > 0 for c in counts), "fewest_copies": min(counts)}
    predictor, settings = rb.predictor_for("semantic_gate_v3_mixed_lora_merged", None, None)
    earlier = rb.run_in_batches(predictor, lambda: [rb.decide(s) for s in control])
    final = {r["sample_id"]: r for r in ite}
    result = {"v25b_pipeline_score": {"ece": ece, "bins": table}, "ite": ite_copies(ite),
              "ite_semantic": {"attacks": sum(used.values()), "templates": len(used), "training": copies,
                               "control": {"earlier_checkpoint": settings, "attacks": len(control),
                                           "alerts_earlier": sum(r["full"] != "ACCEPT" for r in earlier),
                                           "alerts_final": sum(final[s["sample_id"]]["full"] != "ACCEPT" for s in control)}}}
    text = json.dumps(result, indent=1) + "\n"
    Path(sys.argv[1]).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
