"""Synthetic depth detections. Camera coordinates are right, down, forward in mm."""
from dataclasses import dataclass
import math


FRAME = "table_z_up_mm"
Point = tuple[float, float, float]


def fields(value, *names):
    if type(value) is not dict or set(value) != set(names):
        raise ValueError(f"Expected fields {names}")


def identifier(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 100:
        raise ValueError("Expected a nonempty ID")
    return value


def number(value, bound=100_000):
    # Bound integers before converting to float, also rejecting booleans and NaN.
    if type(value) not in (int, float) or not -bound <= value <= bound:
        raise ValueError("Expected a finite number in range")
    return value


def point(value):
    if type(value) not in (list, tuple) or len(value) != 3:
        raise ValueError("Expected three coordinates")
    return tuple(number(x) for x in value)


def timestamp(value):
    if type(value) is not int or not 0 <= value < 2**53:
        raise ValueError("Expected nonnegative integer simulation milliseconds")
    return value


def dot(a, b):
    return sum(x*y for x, y in zip(a, b, strict=True))


def rotation(rows):
    if type(rows) not in (list, tuple) or len(rows) != 3:
        raise ValueError("Expected a 3 by 3 camera rotation")
    a, b, c = map(point, rows)
    cross = (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
    if max(abs(dot(a, a)-1), abs(dot(b, b)-1), abs(dot(a, b)), math.dist(cross, c)) > 1e-6:
        raise ValueError("Expected a right-handed orthonormal camera rotation")
    return a, b, c


@dataclass(frozen=True)
class Detection:
    """Endpoints in the table frame after registration. Either end may be hidden."""
    id: str
    kind: str
    radius_mm: float
    confidence: float
    a_mm: Point | None
    b_mm: Point | None


def decode(frame, workspace_id):
    """Validate the entire observation before returning any registered geometry."""
    fields(frame, "simulation", "workspace_id", "frame", "vehicle_id", "captured_ms",
           "camera_mm", "camera_to_table", "detections", "grasp")
    if (frame["simulation"] is not True or frame["workspace_id"] != workspace_id
            or frame["frame"] != FRAME or type(frame["detections"]) is not list):
        raise ValueError("Wrong workspace, frame or simulation source")
    identifier(frame["vehicle_id"])
    timestamp(frame["captured_ms"])
    origin = point(frame["camera_mm"])
    rows = rotation(frame["camera_to_table"])

    def register(value):
        if value is None:
            return None
        local = point(value)
        if local[2] <= 0:
            raise ValueError("Camera depth must be positive")
        return tuple(t + dot(row, local) for t, row in zip(origin, rows))

    detections = {}
    for item in frame["detections"]:
        fields(item, "id", "kind", "radius_mm", "confidence", "a_mm", "b_mm")
        key = identifier(item["id"])
        kind = identifier(item["kind"])
        radius = number(item["radius_mm"])
        quality = number(item["confidence"])
        if key in detections or radius <= 0 or not 0 < quality <= 1:
            raise ValueError("Duplicate ID or invalid detection dimensions/confidence")
        a, b = register(item["a_mm"]), register(item["b_mm"])
        if a is None and b is None:
            raise ValueError("Expected at least one visible endpoint")
        detections[key] = Detection(key, kind, radius, quality, a, b)

    grasp = frame["grasp"]
    if grasp is not None:
        fields(grasp, "gripper_id", "target_id", "closed")
        if (identifier(grasp["gripper_id"]) == identifier(grasp["target_id"])
                or type(grasp["closed"]) is not bool):
            raise ValueError("Invalid grasp observation")
    return detections
