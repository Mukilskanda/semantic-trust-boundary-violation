import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("sklearn")
pytest.importorskip("requests")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "papers/revision"))

from field_hardmined import why


def seen(metres):
    return SimpleNamespace(start=(0.0, 0.0), end=(metres, 0.0))


@pytest.mark.parametrize("claim, outcome, moving, metres, reason", [
    ("The vehicle is moving.", "FORWARD_TO_LLM", True, 5, "released"),
    ("The vehicle is stationary.", "TIMEOUT", False, 0, "stationary claim, one track cannot confirm it"),
    ("The vehicle is moving.", "TIMEOUT", True, 0.1, "roadside track contradicts the movement"),
    ("The vehicle is moving.", "TIMEOUT", True, 0.6, "ambiguous track"),
])
def test_each_timeout_gets_its_own_reason(claim, outcome, moving, metres, reason):
    assert why(claim, outcome, moving, seen(metres)) == reason
