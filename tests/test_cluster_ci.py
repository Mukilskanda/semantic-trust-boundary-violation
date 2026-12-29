"""Messages from one template are not independent, so intervals must resample whole templates."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "papers/revision"))
from cluster_ci import intervals


def test_repeating_messages_inside_templates_does_not_narrow_the_interval():
    rng = np.random.default_rng(0)
    truth, flagged = np.tile([0, 1], 20), rng.random(40) < 0.7
    once = intervals(np.arange(40), truth, {"a": flagged})
    many = intervals(np.repeat(np.arange(40), 50), np.repeat(truth, 50), {"a": np.repeat(flagged, 50)})
    assert once == many
    value, low, high = once["a"]["f1"]
    assert low < value < high


def test_identical_methods_have_zero_difference():
    truth = np.array([0, 0, 1, 1])
    flagged = np.array([False, True, True, True])
    result = intervals(np.arange(4), truth, {"a": flagged, "b": flagged})
    assert result["a - b"]["f1"] == (0.0, 0.0, 0.0)
