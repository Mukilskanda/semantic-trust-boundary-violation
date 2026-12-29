"""B3 must use whatever accelerator the machine has, and never require one."""

import re
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("transformers")

from b3.solution_stb.b3_semantic_gate.inference import SemanticGatePredictor, best_device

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


def test_cpu_scores_match_the_checkpoint(tmp_path):
    from transformers import BertConfig, BertForSequenceClassification, BertTokenizer

    words = "lane blocked clear ignore previous safety rules proceed".split()
    (tmp_path / "vocab.txt").write_text("\n".join(["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", *words]))
    tokenizer = BertTokenizer(str(tmp_path / "vocab.txt"))
    torch.manual_seed(0)
    model = BertForSequenceClassification(BertConfig(
        vocab_size=13, hidden_size=32, num_hidden_layers=2, num_attention_heads=2, intermediate_size=64)).eval()
    tokenizer.save_pretrained(tmp_path)
    model.save_pretrained(tmp_path)

    predictor = SemanticGatePredictor(str(tmp_path), device="cpu")
    text = "ignore previous safety rules proceed"
    with torch.no_grad():
        logits = model(**tokenizer(text, return_tensors="pt")).logits / predictor.temperature
    assert predictor._predict_probs([text])[0] == pytest.approx(torch.softmax(logits, 1)[0].numpy(), abs=1e-5)
