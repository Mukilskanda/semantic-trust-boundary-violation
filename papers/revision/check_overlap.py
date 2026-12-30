"""Compare new test texts with every text already used for training or evaluation.

    python papers/revision/check_overlap.py PROJECTION.jsonl REPORT.json [MORE_REFERENCES.jsonl ...]

The known corpora are always included. They come from the repository or from STBV_Research_Assets inside it.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import unicodedata

import numpy as np

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
JACCARD = 0.80
COSINE = 0.95
ROOT = Path(__file__).resolve().parents[2]
TRAINING = [f"b3_eval/v25_finetune/data/{name}.jsonl" for name in (
    "train_split", "val_split", "test_split", "mixed_train_split", "mixed_val_split", "continued_train_split",
    "continued_val_split", "hardmine_v1_raw", "hardmine_train_split", "hardmine_val_split", "field/fit", "field/train",
    "field/validation", "field/test", "roadside/train", "roadside/validation", "roadside/calibration",
    "roadside/selection", "urgent/train_split", "urgent/validation_split", "urgent/calibration_split")]
EVALUATION = [*(f"data/stbv_bench/{v}/stbv_bench_{v}.jsonl" for v in ("v25", "v25b", "v25c")),
              "hard_ood_bench/hard_ood_corpus.jsonl", "hard_ood_bench/hard_ood_corpus_v2.jsonl",
              "hard_ood_bench/hard_ood_replacement_batch.jsonl", "indep_bench/independent_corpus.jsonl",
              "indom_bench/indomain_corpus.jsonl", "indom_bench/indomain_corpus_v2.jsonl"]
SCENES = ["data/stbv_bench/v1/stbv_bench.jsonl", "ite_bench/data/ite_bench.jsonl"]  # texts are inside messages
OTHERS = ["external_semantic_eval/external_corpus.json", "b3_eval/v25_finetune/nontemplated_probe_v1.jsonl",
          "papers/revision/dev_scenes_template.csv", "papers/revision/sealed_template.csv"]


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def find(name):
    return next((base / name for base in (ROOT, ROOT / "STBV_Research_Assets") if (base / name).is_file()), None)


def bare_texts(path):
    """Texts from the files that do not store one text per line."""
    if path.suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as source:
            return [text for row in csv.DictReader(source) for column, cell in row.items()
                    if column.endswith(("claim", "reports", "messages")) for text in cell.split("|")]
    if path.suffix == ".json":
        return [row["text"] for row in json.loads(path.read_text(encoding="utf-8"))["entries"]]
    texts = []
    with path.open(encoding="utf-8") as source:
        for row in (json.loads(line) for line in source if line.strip()):
            for message in row.get("messages") or [row.get("transformed_message") or {}]:
                scene = message.get("scene_context") or {}
                texts += [*scene.get("peer_reports", []), *scene.get("rsu_messages", [])]
            texts += [row["text"]] if "text" in row else []
    return texts


def known_references():
    """Every known text by source, the files used with their hashes, and the files that are missing."""
    records, manifest, missing = {}, {}, []
    for name in [*TRAINING, *EVALUATION, *SCENES, *OTHERS]:
        path = find(name)
        if path is None:
            missing.append(name)
            continue
        if name in SCENES + OTHERS:
            texts = dict.fromkeys(normalize(t) for t in bare_texts(path) if isinstance(t, str) and t.strip())
            found = {f"{name}:{index}": text for index, text in enumerate(texts, 1)}
        else:
            found = read_records(path, source=name)
        records.update(found)
        manifest[name] = dict(rows=len(found), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    return records, manifest, missing


def read_records(path, sealed=False, source=None):
    records = {}
    with path.open(encoding="utf-8-sig") as handle:
        for number, line in enumerate(handle, 1):
            row = json.loads(line)
            key = row["message_id"] if sealed else row.get("sample_id", number)
            key = str(key) if sealed else f"{source or path.parent.name + '/' + path.name}:{key}"
            text = normalize(row["text"])
            if not text or not key.strip() or key in records:
                raise ValueError(f"Invalid record at {path.name}:{number}")
            records[key] = text
    if not records:
        raise ValueError(f"Empty corpus: {path.name}")
    return records


def gram_matrix(texts, vocabulary):
    from scipy.sparse import csr_matrix
    indices, offsets = [], [0]
    for text in texts:
        grams = {text[i:i + 5] for i in range(max(1, len(text) - 4))}
        indices.extend(sorted(vocabulary.setdefault(g, len(vocabulary)) for g in grams))
        offsets.append(len(indices))
    return csr_matrix((np.ones(len(indices), dtype=np.int32), indices, offsets),
                      shape=(len(texts), len(vocabulary)))


def compare(reference, queries, encoder):
    first = {}
    for key, text in reference.items():
        first.setdefault(text, key)  # training files repeat texts, and one copy is enough
    refs, ids, targets = list(first), list(first.values()), list(queries.values())
    exact = set(refs)
    vocabulary = {}
    base = gram_matrix(refs, vocabulary)
    test = gram_matrix(targets, vocabulary)
    base.resize((len(refs), len(vocabulary)))
    sizes = np.diff(base.indptr)
    embeddings = encoder(refs)
    result = []
    query_ids = list(queries)
    for start in range(0, len(targets), 32):
        block = test[start:start + 32]
        intersection = (block @ base.T).toarray()
        union = np.diff(block.indptr)[:, None] + sizes - intersection
        lexical = intersection / union
        semantic = np.clip(encoder(targets[start:start + 32]) @ embeddings.T, -1, 1)
        for i, key in enumerate(query_ids[start:start + 32]):
            a, b = lexical[i].argmax(), semantic[i].argmax()
            jaccard, cosine = float(lexical[i, a]), float(semantic[i, b])
            match = queries[key] in exact
            result.append(dict(message_id=key, exact=match, jaccard=jaccard,
                               jaccard_id=ids[a], cosine=cosine, cosine_id=ids[b],
                               review=match or jaccard >= JACCARD or cosine >= COSINE))
    return result


def load_encoder():
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(MODEL, revision=REVISION, local_files_only=True)
    return lambda texts: model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)


def screen(queries_path, extra, encode, development=False):
    """The overlap report. Raises ValueError if a known file is missing, unless development is set."""
    queries = read_records(queries_path, sealed=True)
    reference, manifest, missing = known_references()
    if missing and not development:
        raise ValueError("Missing reference files: " + ", ".join(missing))
    for path in extra:
        source = f"{path.parent.name}/{path.name}"
        if source in manifest:
            raise ValueError("Reference parent and filename combinations must be unique")
        records = read_records(path)
        reference.update(records)
        manifest[source] = dict(rows=len(records), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    rows = compare(reference, queries, encode)
    return dict(development=development, references=manifest, missing_known_files=missing,
                model=MODEL, revision=REVISION, thresholds=dict(jaccard=JACCARD, cosine=COSINE),
                query_sha256=hashlib.sha256(queries_path.read_bytes()).hexdigest(),
                counts={k: sum(r[k] for r in rows) for k in ("exact", "review")},
                quantiles={k: np.quantile([r[k] for r in rows], [0, .5, .95, 1]).tolist()
                           for k in ("jaccard", "cosine")}, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("queries", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("references", type=Path, nargs="*", help="further JSONL files with a text field")
    parser.add_argument("--development", action="store_true", help="allow missing files, for practice only")
    args = parser.parse_args()
    if args.output.exists() or args.queries.resolve() in {p.resolve() for p in args.references}:
        parser.error("Use a fresh output path and separate query and reference files")
    if not args.development and args.output.resolve().is_relative_to(ROOT):
        parser.error("Keep sealed results outside the repository")
    try:
        report = screen(args.queries, args.references, load_encoder(), args.development)
    except ValueError as problem:
        parser.error(str(problem))
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
