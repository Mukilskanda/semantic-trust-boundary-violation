"""Verify paired live outcomes and isolate the former CARLA sequence/type bug."""

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

from deployment_eval.run_carla_paired import SEEDS, SCENARIOS, summarize
from pipeline.orchestrator import ISCEPipeline


def audit(folder):
    all_rows = []
    type_effect = Counter()
    paired_semantics = Counter()
    stale_type_rejections = Counter()
    for seed in SEEDS:
        data = json.loads((folder / f"seed_{seed}.json").read_text())
        rows = data["rows"]
        expected = {(case["name"], i) for case in SCENARIOS for i in range(40)}
        if len(rows) != len(expected) or {(r["scenario"], r["tick"]) for r in rows} != expected:
            raise ValueError(f"Incomplete seed {seed}")
        if data["manifest"]["seed"] != seed or any(r["seed"] != seed for r in rows):
            raise ValueError("Incorrect seed identity")
        current, counterfactual = ISCEPipeline(enable_b3=False), ISCEPipeline(enable_b3=False)
        for row in rows:
            original = deepcopy(row["trace"]["window"])
            legacy = deepcopy(original)
            for msg in legacy:
                msg["header"]["message_id"] = msg["header"]["sequence_number"]
            fixed = current.run(original, context="urban")
            old = counterfactual.run(legacy, context="urban")
            if row["ground_truth"] == "benign":
                type_effect[f"{old['decision']}->{fixed['decision']}"] += 1
                # Hold B3 fixed to isolate the effect of the header on fusion.
                # This is a counterfactual, not a rerun of the archived model.
                semantic = row["trace"]["stages"]["b3"]
                legacy_label = counterfactual.trust_engine.decide(
                    old["b1"], old["b2"], semantic).trust_level.value
                fixed_label = current.trust_engine.decide(
                    fixed["b1"], fixed["b2"], semantic).trust_level.value
                if fixed_label != row["before"]:
                    raise ValueError("Fixed-input replay failed to reproduce live baseline")
                paired_semantics[f"{legacy_label}->{fixed_label}"] += 1
                if old["decision"] == "REJECT" and "Blocked by rule table policy" in old["b1"]["reasons"]:
                    stale_type_rejections[row["scenario"]] += 1
            if row["after"] == "CAUTION" and row["receiver_action"] != "REQUEST_CORROBORATION":
                raise ValueError("Caution bypassed the receiver")
            if row["ground_truth"] != "benign" and row["before"] != "ACCEPT" and row["after"] == "ACCEPT":
                raise ValueError("Previously detected attack became accepted")
        all_rows.extend(rows)
    report = summarize(all_rows)
    if report != json.loads((folder / "summary.json").read_text()):
        raise ValueError("Saved summary differs from independent recount")
    findings = {"windows": len(all_rows), "upstream_only_legacy_to_fixed": dict(type_effect),
                "fixed_b3_legacy_to_fixed": dict(paired_semantics),
                "legacy_benign_rule_rejections": dict(stale_type_rejections),
                "candidate_cautions": sum(r["after"] == "CAUTION" for r in all_rows),
                "attacks_forwarded": report["attacks_forwarded"]}
    (folder / "audit.json").write_text(json.dumps(findings, indent=2))
    print(findings)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    audit(parser.parse_args().folder)
