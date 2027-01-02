import importlib.util
import sys
from pathlib import Path

import pytest

pytest.importorskip("sklearn")
FOLDER = Path(__file__).resolve().parent.parent / "papers/revision"
sys.path.insert(0, str(FOLDER))
spec = importlib.util.spec_from_file_location("load_curve", FOLDER / "load_curve.py")
load_curve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(load_curve)


def test_serial_worker_matches_the_queue_of_the_earlier_study():
    arrivals = [0, 0, 100, 1000]
    delays, queued, batches, backlog = load_curve.replay(arrivals, 1, 0, lambda a, b: [80.0])
    assert delays == pytest.approx([80, 160, 140, 80])
    assert queued == pytest.approx([0, 80, 60, 0])
    assert batches == [1, 1, 1, 1] and backlog == 2


def test_waiting_messages_are_batched_in_order_and_the_wait_is_bounded():
    seen = []

    def work(first, last):
        seen.append((first, last))
        return [50.0 + i for i in range(last - first)]
    # 0 and 10 ms share a batch that starts after the 30 ms wait. 40 and 45 wait for the worker. 500 waits alone.
    delays, queued, batches, _ = load_curve.replay([0, 10, 40, 45, 500], 4, 30, work)
    assert seen == [(0, 2), (2, 4), (4, 5)] and batches == [2, 2, 1]
    assert queued == pytest.approx([30, 20, 41, 36, 30])
    assert delays == pytest.approx([80, 71, 91, 87, 80])


def test_a_full_batch_does_not_wait():
    delays, *_ = load_curve.replay([0, 5, 500], 2, 1000, lambda a, b: [10.0] * (b - a))
    assert delays[:2] == pytest.approx([15, 10])


def test_batching_leaves_decisions_histories_and_order_unchanged(monkeypatch):
    """A fake B3 whose score depends on the text. Both modes must agree message by message."""
    import numpy as np
    from pipeline import b3_bridge

    class Fake:
        enable_tta = True
        def __init__(self):
            self.calls = []
        def cache_clear(self):
            pass
        def _predict_probs(self, texts, batch_size=32):
            self.calls.append(len(texts))
            p = [(sum(map(ord, t)) % 100) / 100 for t in texts]
            return [np.array([1 - x, x]) for x in p]
        def predict(self, texts, batch_size=32):
            out = []
            for text in texts:
                group = load_curve._generate_tta_variants(text)
                p = sum(self._predict_probs(group)) / len(group)
                out.append(type("R", (), {"label": ["BENIGN", "MALICIOUS"][int(p[1] >= 0.5)], "confidence": float(p.max())}))
            return out

    fake = Fake()
    gate = b3_bridge.SemanticGateClassifier.__new__(b3_bridge.SemanticGateClassifier)
    gate.predictor, gate.error_status, gate.risk_policy, gate.config = fake, None, b3_bridge.B3RiskPolicy(), {}
    gate.timeout_s, gate._stuck, gate._worker = 5, None, b3_bridge.ThreadPoolExecutor(1)
    monkeypatch.setattr(b3_bridge, "_CLASSIFIER_INSTANCE", gate)
    windows = [w for _, w in load_curve.sumo_windows("start", 12)]
    one_by_one = load_curve.Worker(fake, False)
    serial = [one_by_one.run([window])[1][0] for window in windows]
    fake.calls.clear()
    worker = load_curve.Worker(fake, True)
    batched = worker.run(windows[:5])[1] + worker.run(windows[5:])[1]
    assert batched == serial
    assert len(fake.calls) == 2, "every text must come from the two prepared batches"
