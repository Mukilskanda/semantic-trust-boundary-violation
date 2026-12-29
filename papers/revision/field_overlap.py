"""Screen the field benchmark against prior training and development text."""
from pathlib import Path
import json
import sys

from sentence_transformers import SentenceTransformer
from check_overlap import MODEL, REVISION, compare, normalize

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "b3_eval/v25_finetune/data"
FIELD = DATA / "field"


def main():
    files = [FIELD / "fit.jsonl", FIELD / "validation.jsonl", DATA / "hardmine_train_split.jsonl",
             DATA / "hardmine_val_split.jsonl", DATA / "roadside/validation.jsonl",
             DATA / "roadside/calibration.jsonl", DATA / "roadside/selection.jsonl",
             DATA / "urgent/train_split.jsonl", DATA / "urgent/validation_split.jsonl",
             DATA / "urgent/calibration_split.jsonl", *sorted((ROOT / "b3_eval/data").glob("*split.jsonl")),
             ROOT / "data/stbv_bench/v25b/stbv_bench_v25b.jsonl", DATA / "test_split_full.jsonl"]
    refs = {}
    for path in files:
        for i, line in enumerate(path.open(encoding="utf8"), 1):
            refs.setdefault(normalize(json.loads(line)["text"]), f"{path.parent.name}/{path.name}:{i}")
    queries = {str(i): normalize(json.loads(line)["text"])
               for i, line in enumerate((FIELD / "test.jsonl").open(encoding="utf8"))}
    model = SentenceTransformer(MODEL, revision=REVISION, local_files_only=True)
    def encode(texts):
        return model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=True)
    rows = compare({v: k for k, v in refs.items()}, queries, encode)
    report = dict(references=[str(p.relative_to(ROOT)) for p in files], revision=REVISION, rows=rows)
    Path(sys.argv[1]).write_text(json.dumps(report, indent=2))
    print(len(refs), len(queries), sum(r["exact"] for r in rows), sum(r["review"] for r in rows))


if __name__ == "__main__":
    main()
