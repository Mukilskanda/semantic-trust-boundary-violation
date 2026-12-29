"""Positive motion evidence from a single receiver-owned trajectory."""
from dataclasses import dataclass
from math import dist, isfinite


@dataclass(frozen=True)
class TrackFrame:
    timestamp_ms: float
    position: tuple[float, float]


def positive_motion(observation, frames):
    """Require sustained progress, adequate sampling and plausible speed.

    A stuck tracker can look stationary indefinitely. This check supports
    only positive movement, and never represents a second sensor.
    """
    if len(frames) < 9 or any(not isinstance(f, TrackFrame) for f in frames):
        return None
    if any(not isinstance(f.position, tuple) or len(f.position) != 2 for f in frames):
        return None
    if not all(isinstance(v, (int, float)) and isfinite(v)
               for f in frames for v in (f.timestamp_ms, *f.position)):
        return None
    first, last = frames[0], frames[-1]
    if (first.timestamp_ms, first.position) != (observation.start_ms, observation.start):
        return None
    if (last.timestamp_ms, last.position) != (observation.end_ms, observation.end):
        return None
    displacement = dist(first.position, last.position)
    if displacement < 2 or last.timestamp_ms - first.timestamp_ms != 1000:
        return None
    direction = tuple((b - a) / displacement for a, b in zip(first.position, last.position))
    progress = []
    for a, b in zip(frames, frames[1:]):
        interval = b.timestamp_ms - a.timestamp_ms
        if not 0 < interval <= 200 or dist(a.position, b.position) > 0.035 * interval:
            return None
        advance = sum((y - x) * axis for x, y, axis in zip(a.position, b.position, direction))
        if advance < -0.1:
            return None
        progress.append(advance)
    if sum(step > 0.05 for step in progress) < 6:
        return None
    if any(dist(f.position, first.position) < .3 for f in frames if f.timestamp_ms - first.timestamp_ms >= 500):
        return None
    return {"frames": len(frames), "displacement_m": displacement,
            "max_gap_ms": max(b.timestamp_ms - a.timestamp_ms for a, b in zip(frames, frames[1:]))}
