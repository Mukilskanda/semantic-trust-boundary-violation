"""Build field results from saved predictions and verify the frozen inputs."""
import hashlib
import json
from pathlib import Path
from collections import Counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FIELD = ROOT / "b3_eval/v25_finetune/data/field"


def load(name):
    return json.loads((FIELD / name).read_text(encoding="utf8"))


def main():
    freeze = load("freeze.json")
    for path, expected in freeze["hashes"].items():
        with (ROOT / path).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"Changed frozen input: {path}")
    scores = load("test_results.json")
    records = [json.loads(l) for l in (FIELD / "test.jsonl").open(encoding="utf8")]
    predictions = scores["predictions"]
    overlap = load("overlap_gpu.json")["rows"]
    if not len(records) == len(predictions) == len(overlap):
        raise ValueError("Different test populations")
    for i, (record, prediction, match) in enumerate(zip(records, predictions, overlap)):
        if (record["pair"], record["label"]) != (prediction["pair"], prediction["label"]) or match["message_id"] != str(i):
            raise ValueError("Test ordering mismatch")
    rows = []
    for key, name in (("current", "Current B3"), ("retrained", "B3 + LoRA"),
                      ("tfidf", "TF-IDF + LR"), ("claim_only", "Claim-only LR"),
                      ("contextual", "Contextual head"), ("evidence_rule", "Evidence rule")):
        m = scores["metrics"]["all"][key]
        cells = [name, f"{m['auroc']:.3f}", f"{m['auprc']:.3f}"]
        for mode, threshold in (("default", .5), ("tuned", freeze["thresholds"][key])):
            stats = m[mode]
            counts = Counter((p["label"], p["scores"][key] >= threshold) for p in predictions)
            if counts[0, True] != stats["false_positives"] or counts[1, False] != stats["missed"]:
                raise ValueError(f"Incorrect metrics for {key}")
            cells.extend([f"{stats['f1']:.3f}", f"{stats['fpr']:.3f}"])
        rows.append(" & ".join(cells) + r" \\")
    table = [r"\begin{table}[!t]", r"\centering\scriptsize",
             r"\caption{Reserved sites, 470 matched pairs. Default threshold 0.5 and validation-selected thresholds.}",
             r"\label{tab:field}", r"\begin{tabular}{@{}lrrrrrr@{}}", r"\toprule",
             r" & & & \multicolumn{2}{c}{Default} & \multicolumn{2}{c}{Tuned} \\",
             r"Method & AUROC & AUPRC & F1 & FPR & F1 & FPR \\", r"\midrule", *rows,
             r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    (HERE / "field_results.tex").write_text("\n".join(table) + "\n", encoding="utf8")
    replay = load("test_replay.json")
    report = dict(metrics=scores["metrics"], paired_accuracy_delta_ci95=scores["paired_accuracy_delta_ci95"],
                  thresholds=freeze["thresholds"], replay=replay["outcomes"], hashes=freeze["hashes"],
                  overlap={source: dict(n=sum(r["source"] == source for r in records),
                                        exact=sum(m["exact"] for r, m in zip(records, overlap) if r["source"] == source),
                                        flagged=sum(m["review"] for r, m in zip(records, overlap) if r["source"] == source))
                           for source in ("511NY", "V2X-Seq")})
    (HERE / "field_results.json").write_text(json.dumps(report, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
