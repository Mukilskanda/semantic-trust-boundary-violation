"""B3 must use whatever accelerator the machine has, and never require one."""

import re
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("transformers")

from b3.solution_stb.b3_semantic_gate.inference import best_device

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("name", ["cuda", "xpu", "mps"])
def test_uses_the_available_accelerator(monkeypatch, name):
    monkeypatch.setattr(torch.accelerator, "is_available", lambda: True)
    monkeypatch.setattr(torch.accelerator, "current_accelerator", lambda *a, **k: torch.device(name))
    assert best_device().type == name


def test_falls_back_to_cpu(monkeypatch):
    monkeypatch.setattr(torch.accelerator, "is_available", lambda: False)
    assert best_device().type == "cpu"


def test_no_script_forces_cuda():
    forced = re.compile(r"""\.to\(["']cuda|device\s*=\s*["']cuda["'](?!\s+if)""")
    found = [str(p.relative_to(ROOT)) for d in ("b3", "b3_eval", "pipeline", "deployment_eval", "baselines")
             for p in (ROOT / d).rglob("*.py") if forced.search(p.read_text(encoding="utf-8"))]
    assert found == []
