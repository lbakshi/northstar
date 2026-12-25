"""Bounded, advisory context from a local Skydive Live map snapshot.

The browser map is historical visual evidence. It has no calibrated clearance
contract and cannot authorize motion, even when the latest point is recent.
"""

import math


_KEYS = {"schema", "device_id", "frame", "capture_ms", "points", "patches",
         "objects", "motion_permitted"}
_KINDS = {"red", "green", "blue", "yellow", "neutral", "dark", "mixed"}
_UNKNOWN = ["unobserved_space", "occluded_space", "outside_sampled_surfaces"]


def _unavailable():
    return {"available": False, "motion_permitted": False,
            "reason": "invalid_or_unpaired_map", "unknown_areas": _UNKNOWN.copy()}


def _timestamp(value):
    # Milliseconds since Unix epoch, including offline replays of saved frames.
    return type(value) is int and 1_000_000_000_000 <= value <= 10_000_000_000_000


def _indices(value, count, *, size=None):
    return (type(value) is list and bool(value)
            and (size is None or len(value) == size)
            and len(value) <= count
            and all(type(index) is int and 0 <= index < count for index in value)
            and len(set(value)) == len(value))


def _valid(value, sample):
    if (type(value) is not dict or set(value) != _KEYS or type(sample) is not dict
            or ("simulation" in sample and sample["simulation"] is not False)
            or type(sample.get("id")) is not str or not sample["id"]
            or not _timestamp(sample.get("capture"))
            or value["schema"] != "skydive-map-v1"
            or value["device_id"] != sample["id"]
            or value["frame"] != "nominal_arm_base_mm"
            or value["motion_permitted"] is not False
            or not _timestamp(value["capture_ms"])
            or value["capture_ms"] > sample["capture"]):
        return False

    points, patches, objects = value["points"], value["patches"], value["objects"]
    if (type(points) is not list or len(points) > 4096
            or type(patches) is not list or len(patches) > 4096
            or type(objects) is not list or len(objects) > 12):
        return False
    for point in points:
        if (type(point) is not list or len(point) != 4
                or any(type(axis) not in (int, float) or not math.isfinite(axis)
                       or abs(axis) > 3000 for axis in point[:3])
                or not _timestamp(point[3])
                or point[3] > value["capture_ms"]):
            return False
    if any(not _indices(patch, len(points), size=3) for patch in patches):
        return False
    for obj in objects:
        if (type(obj) is not dict or set(obj) != {"kind", "indices"}
                or type(obj["kind"]) is not str or obj["kind"] not in _KINDS
                or not _indices(obj["indices"], len(points))):
            return False
    return True


def _positions(points, indices):
    n = len(indices)
    return [round(sum(points[index][axis] for index in indices) / n, 1)
            for axis in range(3)]


def _representatives(count, limit):
    if count <= limit:
        return list(range(count))
    return [index * (count - 1) // (limit - 1) for index in range(limit)]


def planning_context(value, sample):
    """Return JSON-compatible historical cues, or a small unavailable result.

    No geometry here is a collision screen or a verified free-space estimate.
    The caller must use its independently paired live image and controller
    checks for every decision.
    """
    try:
        if not _valid(value, sample):
            return _unavailable()
        points = value["points"]
        capture = sample["capture"]
        return {
            "available": True,
            "motion_permitted": False,
            "frame": "nominal_arm_base_mm",
            "status": "historical_uncalibrated",
            "latest_age_ms": capture - value["capture_ms"],
            "point_count": len(points),
            "surface_count": len(value["patches"]),
            "candidate_count": len(value["objects"]),
            "point_sample": [
                {"xyz_mm": points[index][:3], "age_ms": capture - points[index][3],
                 "status": "historical_uncalibrated"}
                for index in _representatives(len(points), 8)
            ],
            "surface_sample": [
                {"center_mm": _positions(points, value["patches"][index]),
                 "status": "candidate_surface"}
                for index in _representatives(len(value["patches"]), 4)
            ],
            "candidate_sample": [
                {"kind": obj["kind"], "center_mm": _positions(points, obj["indices"]),
                 "point_count": len(obj["indices"]), "status": "unverified_object"}
                for obj in value["objects"]
            ],
            "unknown_areas": _UNKNOWN.copy(),
        }
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
        return _unavailable()
