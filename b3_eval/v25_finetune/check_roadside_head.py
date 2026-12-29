"""Paired inference through the production orchestrator on matched validation claims."""

import json
from collections import Counter

from sklearn.metrics import roc_auc_score

from b3_eval.v25_finetune.train_roadside import DATA, cases
from pipeline import roadside_b3
from pipeline.orchestrator import ISCEPipeline


def main():
    roadside_b3.MODEL = DATA / "head.json"
    rows = []
    for message, args, label in cases("validation"):
        pair = []
        for enabled in (False, True):
            trace = []
            result = ISCEPipeline().run([message.copy()], **args, contextual_b3=enabled, semantic_trace=trace)
            if not result["b3"]["available"] or (enabled and "raw_b3" not in result["b3"]):
                raise RuntimeError("Missing contextual prediction")
            if enabled and not all("Roadside observations:" in item["input"]["text"] for item in trace):
                raise RuntimeError("Missing input observations")
            pair.append({"score": result["b3"]["p_malicious"], "decision": result["decision"]})
        rows.append({"event": message["event"], "label": label, "original": pair[0], "trained": pair[1]})
    report = {}
    for key in ("original", "trained"):
        scores = [r[key]["score"] for r in rows]
        report[key] = {"auroc": roc_auc_score([r["label"] for r in rows], scores),
                       "benign_alerts": sum(r[key]["score"] >= 0.5 for r in rows if not r["label"]),
                       "missed_attacks": sum(r[key]["score"] < 0.5 for r in rows if r["label"]),
                       "benign_decisions": dict(Counter(r[key]["decision"] for r in rows if not r["label"])),
                       "attack_decisions": dict(Counter(r[key]["decision"] for r in rows if r["label"]))}
    report["lost_attacks"] = sum(r["original"]["score"] >= 0.5 > r["trained"]["score"]
                                 for r in rows if r["label"])
    report["lost_pipeline_attacks"] = sum(r["original"]["decision"] != "ACCEPT" and
                                          r["trained"]["decision"] == "ACCEPT" for r in rows if r["label"])
    print(report)
    (DATA / "head_validation.json").write_text(json.dumps({**report, "rows": rows}, indent=2))


if __name__ == "__main__":
    main()
