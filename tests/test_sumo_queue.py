import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "sumo_queue", Path(__file__).resolve().parent.parent / "papers/revision/sumo_queue.py")
sumo_queue = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sumo_queue)


def test_one_worker_serves_arrivals_in_order():
    # Two messages at 0 ms, one at 100 ms and one at 1000 ms, 80 ms of work each.
    delays, backlog = sumo_queue.queue([0, 0, 100, 1000], [80, 80, 80, 80])
    assert delays == pytest.approx([80, 160, 140, 80])
    assert backlog == 2  # both messages at 0 ms are unfinished, as are two at 100 ms
