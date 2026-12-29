"""Read-only audit of the recovered B3 training chain."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random

from check_overlap import normalize

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "b3_eval/v25_finetune/data"
BENCH = ROOT / "data/stbv_bench"


def require(condition, description):
    if not condition:
        raise ValueError(description)


def read(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def pairs(rows):
    for row in rows:
        require(row["label"] in (0, 1) and normalize(row["text"]), "Invalid text or label")
    return Counter((row["text"], row["label"]) for row in rows)


def verify_v1(splits):
    rng = random.Random(42)
    families = defaultdict(list)
    seen = set()
    with (BENCH / "v1/stbv_bench.jsonl").open(encoding="utf-8") as stream:
        for i, line in enumerate(stream):
            row = json.loads(line)
            key = row["sample_id"]
            require(key not in seen, "Duplicate v1 ID")
            seen.add(key)
            if i >= 10000:
                family = row["attack_family"]
                label = int(bool(row["transformed_message"].get("is_attacker", family != "benign_control")))
                families[family].append((key, family, label))
    require(len(seen) == 100000 and len(families) == 21, "Unexpected v1 inventory")
    chosen = []
    for family in sorted(families):
        rng.shuffle(families[family])
        chosen.extend(families[family][:405])
    rng.shuffle(chosen)
    rng.shuffle(chosen)
    for name, expected in (("val", chosen[:1276]), ("train", chosen[1276:])):
        actual = [(r["sample_id"], r["attack_family"], r["label"]) for r in splits[name]]
        require(actual == expected, f"v1 {name} sample selection differs")


def main():
    sources = {v: read(BENCH / v / f"stbv_bench_{v}.jsonl") for v in ("v25", "v25b", "v25c")}
    for name, rows in sources.items():
        manifest = json.loads((BENCH / name / "manifest.json").read_text(encoding="utf-8"))
        require(len(rows) == manifest["n_total"] and sum(r["label"] for r in rows) == manifest["n_malicious"],
                f"{name} manifest counts differ")
        require(len({r["sample_id"] for r in rows}) == len(rows), f"{name} duplicate ID")
        pairs(rows)
    base = {k: read(DATA / f"{k}_split_full.jsonl") for k in ("train", "val", "test")}
    combined = sum(base.values(), [])
    require(sorted(combined, key=lambda r: r["sample_id"]) ==
            sorted(sources["v25"], key=lambda r: r["sample_id"]), "v2.5 split coverage differs")
    templates = [{r["template_id"] for r in rows} for rows in base.values()]
    require(len(set.union(*templates)) == sum(map(len, templates)), "v2.5 template leakage")
    v1 = {k: read(DATA / f"mixed_v1_{k}_full.jsonl") for k in ("train", "val")}
    verify_v1(v1)
    hard = read(DATA / "hardmine_v1_raw.jsonl")
    require(len(hard) == 91, "Hard-mined count differs")
    additions = {}
    counts = {}
    final = {}
    for key in ("train", "val"):
        mixed, continued, mined = [read(DATA / f"{stage}_{key}_split.jsonl")
                                  for stage in ("mixed", "continued", "hardmine")]
        require(pairs(mixed) == pairs(base[key] + v1[key]), f"Mixed {key} mismatch")
        require(pairs(mixed) <= pairs(continued) <= pairs(mined), f"Lost {key} records")
        additions[key] = (pairs(continued) - pairs(mixed), pairs(mined) - pairs(continued))
        counts[key] = [len(mixed), len(continued), len(mined)]
        final[key] = mined
    require(counts == {"train": [15764, 20960, 21040], "val": [3174, 4075, 4086]}, "Stage counts differ")
    for i, rows in enumerate((sources["v25c"], hard)):
        require(additions["train"][i] + additions["val"][i] == pairs(rows), "Augmentation mismatch")
    groups = {**final, "v25_test": base["test"], "v25b": sources["v25b"], "hardmine_raw": hard}
    texts = {k: {normalize(r["text"]) for r in rows} for k, rows in groups.items()}
    overlap = {f"{left}/{right}": len(texts[left] & texts[right])
               for left in ("train", "val", "hardmine_raw") for right in ("val", "v25_test", "v25b")
               if left != right and (left != "hardmine_raw" or right != "val")}
    files = list(DATA.glob("*.json*")) + list(BENCH.glob("*/*.json*"))
    hashes = {}
    for path in sorted(files):
        with path.open("rb") as stream:
            hashes[path.relative_to(ROOT).as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
    report = dict(stage_order=["mixed", "continued", "hardmine"], counts=counts,
                  source_counts={k: len(v) for k, v in sources.items()}, v1_ids_verified=8505,
                  hardmine_rows=len(hard), normalized_overlap=overlap,
                  normalized_duplicates={k: len(v) - len(texts[k]) for k, v in groups.items()},
                  sha256=hashes)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
