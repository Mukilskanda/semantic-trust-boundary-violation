"""The results script must reproduce the published tables from the archived decisions."""
import csv
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("benchmark_results", ROOT / "papers/revision/benchmark_results.py")
results = importlib.util.module_from_spec(spec)
spec.loader.exec_module(results)


@pytest.mark.parametrize("path,published", [
    ("ite_bench/results/ite_config_2.csv", [0.691, 0.894, 0.667, 0.764, 0.236]),
    ("ite_bench/results/ite_config_5.csv", [0.913, 0.896, 1.000, 0.945, 0.349]),
    ("b3_eval/v25_finetune/ablation_results/v25b_full_hardmine/config_5.csv", [0.852, 0.782, 0.999, 0.877, 0.315]),
])
def test_archived_decisions_give_the_published_metrics(path, published):
    with (ROOT / path).open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert list(results.metrics(rows, "decision").values()) == pytest.approx(published, abs=0.0006)


def fusion_row(upstream, b3_only, p_malicious, score, confidence):
    return {"upstream": upstream, "b3_only": b3_only, "p_malicious": p_malicious,
            "upstream_score": score, "upstream_confidence": confidence}


def test_simple_fusion_rules_on_the_plan_counterexample():
    # The upstream rejects at 0.215. Benign B3 evidence lifts the unfloored fused score to 0.612.
    levels = results.fusion_levels(fusion_row("REJECT", "ACCEPT", "0.01", "0.2", "0.95"))
    assert levels["Maximum severity"] == "REJECT"
    assert levels["Yager, no floors"] == "CAUTION"


def test_fatal_upstream_failure_rejects_under_every_rule():
    assert set(results.fusion_levels(fusion_row("REJECT", "REJECT", "", "0.0", "1.0")).values()) == {"REJECT"}
