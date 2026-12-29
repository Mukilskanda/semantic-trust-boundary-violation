"""The runtime must load the checkpoint that its temperature and roadside layer were fitted for."""
import json
from pathlib import Path

import yaml

from pipeline import b3_bridge

ROOT = Path(__file__).resolve().parent.parent
CHECKPOINT = "semantic_gate_v3_mixed_lora_hardmine_merged"


def test_active_checkpoint_matches_its_fitted_settings():
    gate = yaml.safe_load((ROOT / "isce_config.yaml").read_text(encoding="utf-8"))["b3_semantic_gate"]
    assert Path(gate["model_path"]).name == CHECKPOINT
    assert gate["temperature_scaling"] == 3.18
    assert gate["confidence_aware_benign"] is False
    roadside = json.loads((ROOT / "pipeline/roadside_b3.json").read_text(encoding="utf-8"))
    assert roadside["b3_checkpoint"] == CHECKPOINT


def test_fallback_checkpoint_matches_the_configuration():
    source = Path(b3_bridge.__file__).read_text(encoding="utf-8")
    assert f'model/{CHECKPOINT}")' in source
