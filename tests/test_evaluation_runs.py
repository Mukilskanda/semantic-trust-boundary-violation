"""The evaluation runners must not show the answers to the pipeline, and an ablation must remove its layer."""
import pytest

import evaluation.runner as runner
from scenario_generation.generator import HeldOutScenarioGenerator, ScenarioConfig, without_labels

CONFIG = ScenarioConfig(scenario_id="honest", scenario_family="benign", attack_type="none", traffic_density="sparse",
                        road_context="urban", vehicle_count=3, attacker_count=0, seed=7, expected_label="BENIGN",
                        message_count=4)


@pytest.fixture
def b3_accepts(monkeypatch):
    answer = {"available": True, "label": "BENIGN", "confidence": 0.99, "risk_level": "low", "status": "ok",
              "p_malicious": 0.01}
    monkeypatch.setattr("pipeline.orchestrator.classify_text", lambda *a, **k: dict(answer))


def decisions(configuration):
    rows = runner.run_scenario(configuration, CONFIG, HeldOutScenarioGenerator(seed=7).generate_scenario(CONFIG))
    return [row.get("error") or row["decision"] for row in rows]


@pytest.mark.parametrize("configuration", ["full", "no_b1", "no_b2", "no_b3", "no_fusion", "no_mbd", "no_cp"])
def test_honest_scenario_is_accepted_in_every_configuration(b3_accepts, configuration):
    found = decisions(configuration)
    assert found and set(found) == {"ACCEPT"}


def test_semantic_ablations_without_b3(b3_accepts):
    from semantic_evaluation.semantic_attack_dataset import ALL_SCENARIOS
    from semantic_evaluation.semantic_attack_evaluation import run_evaluation
    rows = run_evaluation(scenarios=ALL_SCENARIOS[:2], verbose=False)
    assert {(r["configuration"], r["decision"]) for r in rows} == {(c, "ACCEPT") for c in ("b1_only", "b1_b2", "full")}
    assert all(r["expected_label"] == "MALICIOUS" for r in rows)  # the rows keep the answers


def test_labels_are_removed_but_the_message_stays():
    message = {"header": {}, "is_attacker": True, "expected_label": "MALICIOUS", "difficulty": "easy", "note": "text"}
    assert without_labels(message) == {"header": {}, "note": "text"}
    assert message["expected_label"] == "MALICIOUS"


def test_manifest_covers_data_outside_the_repository(tmp_path):
    from evaluation.manifest import _dataset_fingerprint
    (tmp_path / "a.json").write_text("{}")
    assert list(_dataset_fingerprint([tmp_path / "a.json"])) == ["a.json"]
    assert len(_dataset_fingerprint([tmp_path])) == 1
