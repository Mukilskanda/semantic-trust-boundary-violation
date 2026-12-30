"""MBD must judge motion in real units, whatever transport delivered the message."""

import pytest

from bridges.message_adapter import ProjectionOrigin, to_flat_report
from deployment_eval.carla_bridge import VehicleSnapshot, build_cam_message
from pipeline.orchestrator import ISCEPipeline
from scripts.run_veremi_evaluation import run_mbd_stream

SOURCES = ["carla_live", "carla_live_replay", "sumo_replay", None]


def drive(speed_kmh, source, frozen=False):
    """Twelve messages, 100 ms apart, from one car driving straight."""
    pipeline, speed = ISCEPipeline(enable_b3=False), speed_kmh / 3.6
    for tick in range(12):
        x = 0 if frozen else speed * tick / 10
        message = build_cam_message(VehicleSnapshot(1, 2001, 5, x, 2, speed, 0, 0, 5 + tick / 10),
                                    tick + 1, event_override=None, denm_cause_code=None)
        message.pop("source", None)
        if source:
            message["source"] = source
        result = pipeline.run([message])
    return result


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("speed_kmh", [30, 60, 90])
def test_steady_honest_car_passes(speed_kmh, source):
    result = drive(speed_kmh, source)
    assert result["mbd"]["kinematics_detail"]["implied_speed_kmh"] == pytest.approx(speed_kmh, abs=1)
    assert result["mbd"]["passed"]
    assert result["decision"] == "ACCEPT"


@pytest.mark.parametrize("source", SOURCES)
def test_frozen_position_while_claiming_motion_fails(source):
    assert not drive(60, source, frozen=True)["mbd"]["passed"]


def veremi(tick, speed_mps=20.0, attacker=False, frozen=False):
    return {"sender": 7, "x": 0.0 if frozen else speed_mps * tick, "y": 0.0, "speed": speed_mps,
            "heading": 0.0, "timestamp": 100.0 + tick, "is_attacker": attacker, "source": "veremi"}


def test_veremi_seconds_and_mps_become_ms_and_kmh():
    flat = to_flat_report(veremi(1), ProjectionOrigin(0, 0))
    assert flat["timestamp"] == 101_000.0
    assert flat["speed"] == pytest.approx(72.0)


def test_veremi_stream_accepts_honest_and_flags_frozen_car():
    assert not any(pred for pred, _, _ in run_mbd_stream([veremi(t) for t in range(8)], 0.5))
    frozen = run_mbd_stream([veremi(t, attacker=True, frozen=True) for t in range(8)], 0.5)
    assert len(frozen) == 8 and all(pred for pred, _, _ in frozen[1:])
