"""
bridges/message_adapter.py
=============================
Translates this repo's native CAM message shape (nested, ETSI-style
fixed-point lat/lon in 1e-7 degrees, e.g. lat=485512345 -> 48.5512345N)
into the flat {sender, x, y, speed, heading, timestamp, event} schema
that MBD (mbd/mbd_layer.py) and CP (cp/cp_layer.py) expect -- both were
uploaded already assuming a local Cartesian (x, y) frame in meters, not
geodetic coordinates.

THIS IS A REAL, LOAD-BEARING CORRECTNESS CONCERN, not a formality: MBD's
Sybil check uses `dist < 2.0` (meters) and CP's spatial_consistency
divides spread by 20 (meters). Feeding raw lat/lon fixed-point integers
into those formulas directly would silently produce nonsense (values
differing by hundreds of thousands, not meters) -- every MBD/CP score
would be wrong in a way that wouldn't obviously crash, just silently
mis-detect everything. This adapter exists specifically to prevent that.

Projection used: equirectangular approximation (flat-Earth, referenced
to a single origin point) via:
    x = (lon - lon0) * cos(lat0) * EARTH_RADIUS_M
    y = (lat - lat0) * EARTH_RADIUS_M
This is accurate to well under 1% error for the ranges MBD/CP actually
reason about (tens to low hundreds of meters between nearby vehicles),
which is what their fixed thresholds (dist < 2.0, dist < 100.0, spread/20)
are calibrated for. It is NOT accurate over city-scale or longer
distances -- if this repo's scenarios ever span kilometers, a proper
geodesic/UTM projection should replace this.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, Optional

_EARTH_RADIUS_M = 6_371_000.0
_ETSI_LATLON_SCALE = 1e-7  # ETSI CAM fixed-point degrees scale


@dataclass(frozen=True)
class ProjectionOrigin:
    """Reference point (radians) all x/y coordinates are relative to."""

    lat_rad: float
    lon_rad: float

    @staticmethod
    def from_degrees(lat_deg: float, lon_deg: float) -> "ProjectionOrigin":
        return ProjectionOrigin(math.radians(lat_deg), math.radians(lon_deg))


def _etsi_fixed_point_to_degrees(value: int) -> float:
    """Converts an ETSI CAM fixed-point lat/lon integer to decimal degrees."""
    return value * _ETSI_LATLON_SCALE


def project_to_local_meters(
    lat_deg: float, lon_deg: float, origin: ProjectionOrigin
) -> tuple:
    """Equirectangular projection to local (x, y) meters relative to origin."""
    lat_rad = math.radians(lat_deg)
    lon_rad = math.radians(lon_deg)
    x = (lon_rad - origin.lon_rad) * math.cos(origin.lat_rad) * _EARTH_RADIUS_M
    y = (lat_rad - origin.lat_rad) * _EARTH_RADIUS_M
    return x, y


def _extract_denm_event(msg: Dict[str, Any]) -> Optional[str]:
    """Derive a coarse event label from DENM cause-code if present."""
    cause = _extract_field(msg, "denm.management.event_type.cause_code")
    if cause is None:
        return None
    _CAUSE_MAP = {
        1: "traffic_condition", 2: "accident", 3: "road_works",
        6: "adverse_weather", 9: "hazardous_location", 14: "wrong_way_driving",
        97: "obstacle_on_road", 98: "animal_on_road", 99: "person_on_road",
    }
    try:
        return _CAUSE_MAP.get(int(cause), f"denm_cause_{cause}")
    except (TypeError, ValueError, OverflowError):
        return f"denm_cause_{cause}"


def reported_event(msg: Dict[str, Any]) -> Optional[str]:
    """Return the sender's claim, preserving explicit text over a coarse cause code."""
    return msg.get("event") or msg.get("cause") or _extract_denm_event(msg)


def kinematics_only_cam(msg):
    """Recognize only the numeric CAM schema, including replay metadata.

    Unknown fields, free text, event claims and sensor context stay eligible
    for semantic evaluation. B1 and MBD still validate the numeric inputs.
    """
    if set(msg) - {"header", "cam", "certificate_id", "cert_id", "source", "timestamp",
                   "is_attacker", "_validation_assessment", "message_type"}:
        return False
    if msg.get("message_type", "CAM") != "CAM":
        return False
    try:
        header, cam = msg["header"], msg["cam"]
        parameters = cam["cam_parameters"]
        basic = parameters["basic_container"]
        location = basic["reference_position"]
        high = parameters["high_frequency_container"]
        vehicle = high["basic_vehicle_container_high_frequency"]
        if (header["message_id"] != 1 or set(header) - {"station_id", "message_id", "sequence_number"}
                or set(cam) != {"generation_delta_time", "cam_parameters"}
                or set(parameters) != {"basic_container", "high_frequency_container"}
                or set(basic) != {"station_type", "reference_position"}
                or set(location) != {"latitude", "longitude"}
                or set(high) != {"basic_vehicle_container_high_frequency"}
                or set(vehicle) - {"speed", "heading", "yaw_rate", "steering_wheel_angle",
                                   "lateral_acceleration", "longitudinal_acceleration"}
                or not {"speed", "heading"} <= set(vehicle)):
            return False
        values = [*header.values(), cam["generation_delta_time"], basic["station_type"],
                  *location.values(), *vehicle.values()]
        return all(type(v) in (int, float) and math.isfinite(v) for v in values)
    except (KeyError, TypeError, AttributeError, OverflowError):
        return False


def unverified_denm_notice(msg):
    """Recognize a single structured hazard report with no additional instructions."""
    if msg.get("message_type") != "DENM" or msg.get("header", {}).get("message_id") != 2:
        return False
    if any(key in msg for key in ("cause", "scene_context", "local_perception", "context")):
        return False
    denm = msg.get("denm")
    if not isinstance(denm, dict) or set(denm) != {"management", "situation"}:
        return False
    event = msg.get("event")
    if not isinstance(event, str):
        return False
    code = {"accident": 2, "road_closure": 3, "road_works": 3,
            "hazardous_location": 9, "emergency_vehicle_approaching": 9,
            "traffic_condition": 1}.get(event)
    if code is None:
        return False
    if event == "emergency_vehicle_approaching":
        basic = msg.get("cam", {}).get("cam_parameters", {}).get("basic_container", {})
        if basic.get("station_type") != 10:
            return False
    return all(value == {"event_type": {"cause_code": code}} for value in denm.values())


def _extract_field(msg: Dict[str, Any], *candidates: str, default: Any = None) -> Any:
    """Tries several possible key paths (this repo's CAM messages have
    varied slightly across test fixtures -- some nest under 'cam', some
    don't). Returns the first match."""
    for path in candidates:
        node: Any = msg
        ok = True
        for part in path.split("."):
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                ok = False
                break
        if ok and node is not None:
            return node
    return default


def _finite(name: str, value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        number = math.nan
    if not math.isfinite(number):
        raise ValueError(f"to_flat_report: {name} is not a usable number")
    return number


def to_flat_report(
    cam_message: Dict[str, Any],
    origin: ProjectionOrigin,
    event: Optional[str] = None,
) -> Dict[str, Any]:
    """Converts one native CAM message dict into MBD/CP's flat schema.

    Raises ValueError (does not silently substitute defaults) if a
    required field is missing or not a finite number -- a silently-defaulted position/speed
    would corrupt every MBD/CP score derived from it, which is worse
    than failing loudly here.
    """
    if "x" in cam_message and "y" in cam_message:
        x, y, speed_val, heading, timestamp_ms = (
            _finite(name, cam_message.get(name)) for name in ("x", "y", "speed", "heading", "timestamp"))
        if cam_message.get("source") == "veremi":  # VeReMi records m/s and seconds
            speed_val *= 3.6
            timestamp_ms *= 1000.0
        return {
            "sender": cam_message.get("sender"),
            "x": x,
            "y": y,
            "speed": speed_val,
            "heading": heading % 360.0,
            "timestamp": timestamp_ms,
            "event": event or cam_message.get("event"),
            "source": cam_message.get("source"),
        }

    sender = _extract_field(cam_message, "header.station_id", "cam.station_id", "station_id")
    lat_raw = _extract_field(
        cam_message,
        "cam.cam_parameters.basic_container.reference_position.latitude",
        "cam.latitude", "latitude", "lat",
    )
    lon_raw = _extract_field(
        cam_message,
        "cam.cam_parameters.basic_container.reference_position.longitude",
        "cam.longitude", "longitude", "lon",
    )
    speed_raw = _extract_field(
        cam_message,
        "cam.cam_parameters.high_frequency_container.basic_vehicle_container_high_frequency.speed",
        "cam.speed", "speed",
    )
    heading_raw = _extract_field(
        cam_message,
        "cam.cam_parameters.high_frequency_container.basic_vehicle_container_high_frequency.heading",
        "cam.heading", "heading",
    )
    timestamp = _extract_field(
        cam_message, "cam.generation_delta_time", "timestamp", "generation_delta_time"
    )

    missing = [
        name
        for name, val in [
            ("sender/station_id", sender), ("latitude", lat_raw), ("longitude", lon_raw),
            ("speed", speed_raw), ("heading", heading_raw), ("timestamp", timestamp),
        ]
        if val is None
    ]
    if missing:
        raise ValueError(
            f"to_flat_report: message missing required field(s) {missing}; "
            f"cannot safely convert to MBD/CP schema (refusing to silently "
            f"default position/kinematic fields)."
        )
    if not isinstance(sender, (str, int, float)) or sender != sender:
        raise ValueError("to_flat_report: sender/station_id is not a usable name")
    lat_raw, lon_raw, speed_raw, heading_raw, timestamp = (_finite(name, value) for name, value in (
        ("latitude", lat_raw), ("longitude", lon_raw), ("speed", speed_raw),
        ("heading", heading_raw), ("timestamp", timestamp)))

    # ETSI fixed-point CAM lat/lon are large integers (e.g. 485512345);
    # already-decimal degrees (e.g. 48.55) are passed through unchanged.
    lat_deg = _etsi_fixed_point_to_degrees(lat_raw) if abs(lat_raw) > 1000 else float(lat_raw)
    lon_deg = _etsi_fixed_point_to_degrees(lon_raw) if abs(lon_raw) > 1000 else float(lon_raw)
    x, y = project_to_local_meters(lat_deg, lon_deg, origin)

    # The nested ETSI container defines units even for small values. The
    # transport's source label can change during replay and is not a unit tag.
    vehicle = _extract_field(cam_message,
        "cam.cam_parameters.high_frequency_container.basic_vehicle_container_high_frequency")
    fixed_units = cam_message.get("source") == "carla_live"
    fixed_speed = fixed_units or isinstance(vehicle, dict) and "speed" in vehicle
    speed_kmh = (speed_raw * 0.01 * 3.6) if fixed_speed or abs(speed_raw) > 300 else float(speed_raw)

    # Heading: ETSI CAM heading is in 0.1 degree units (0-3600); normalize
    # to 0-360. Values already in range are passed through unchanged.
    fixed_heading = fixed_units or isinstance(vehicle, dict) and "heading" in vehicle
    heading_deg = (heading_raw / 10.0) if fixed_heading or abs(heading_raw) > 360 else float(heading_raw)

    event_str = event or reported_event(cam_message)

    return {
        "sender": sender,
        "x": x,
        "y": y,
        "speed": speed_kmh,
        "heading": heading_deg % 360.0,
        "timestamp": timestamp,
        "event": event_str,
        "source": cam_message.get("source"),
    }
