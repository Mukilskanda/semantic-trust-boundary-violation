"""Custodian-only comparison of sealed messages with an explicit reference corpus."""
import argparse
import hashlib
import json
from pathlib import Path
import unicodedata

import numpy as np

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
JACCARD = 0.80
COSINE = 0.95


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def read_records(path, sealed=False):
    records = {}
    with path.open(encoding="utf-8-sig") as source:
        for number, line in enumerate(source, 1):
            row = json.loads(line)
            key = row["message_id"] if sealed else row.get("sample_id", number)
            key = str(key) if sealed else f"{path.parent.name}/{path.name}:{key}"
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
    refs, targets = list(reference.values()), list(queries.values())
    ids = list(reference)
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("queries", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("references", type=Path, nargs="+")
    parser.add_argument("--development", action="store_true")
    args = parser.parse_args()
    if args.output.exists() or args.queries.resolve() in {p.resolve() for p in args.references}:
        parser.error("Use a fresh output path and separate query and reference files")
    if not args.development and args.output.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
        parser.error("Keep sealed results outside the repository")
    queries = read_records(args.queries, sealed=True)
    reference, manifest = {}, {}
    for path in args.references:
        records = read_records(path)
        source = f"{path.parent.name}/{path.name}"
        if source in manifest:
            parser.error("Reference parent and filename combinations must be unique")
        reference.update(records)
        manifest[source] = dict(rows=len(records), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    required = {"mixed_train_split.jsonl", "mixed_val_split.jsonl", "hardmine_v1_raw.jsonl",
                "hardmine_train_split.jsonl", "hardmine_val_split.jsonl"}
    missing = sorted(required - {p.name for p in args.references})
    if missing and not args.development:
        parser.error("Missing historical references: " + ", ".join(missing))
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(MODEL, revision=REVISION, local_files_only=True)

    def encode(texts):
        return model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)

    rows = compare(reference, queries, encode)
    report = dict(development=args.development, references=manifest, missing_known_files=missing,
                  model=MODEL, revision=REVISION, thresholds=dict(jaccard=JACCARD, cosine=COSINE),
                  query_sha256=hashlib.sha256(args.queries.read_bytes()).hexdigest(),
                  counts={k: sum(r[k] for r in rows) for k in ("exact", "review")},
                  quantiles={k: np.quantile([r[k] for r in rows], [0, .5, .95, 1]).tolist()
                             for k in ("jaccard", "cosine")}, rows=rows)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
