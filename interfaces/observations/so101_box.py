"""Pixel-only box alignment measurement in an image with x right and y down."""

import json
import math
import sys


def _pairs(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate observation field")
    return obj


def _number(value):
    return type(value) in (int, float) and -100000 <= value <= 100000 and math.isfinite(value)


def _point(value, width, height):
    if (type(value) is not list or len(value) != 2
            or not all(_number(n) for n in value)
            or not 0 < value[0] < width - 1 or not 0 < value[1] < height - 1):
        raise ValueError("Expected a visible interior pixel point")
    return tuple(value)


def _mid(a, b):
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def measure(frame):
    """Measure alignment only. A measurement grants no physical motion."""
    if (type(frame) is not dict or set(frame) !=
            {"arm_id", "captured_ms", "size_px", "tips_px", "lid_px"}
            or frame["arm_id"] != "so101-bench-01"
            or type(frame["captured_ms"]) is not int or frame["captured_ms"] < 0):
        raise ValueError("Expected one identified, timestamped box observation")
    size = frame["size_px"]
    if (type(size) is not list or len(size) != 2
            or any(type(n) is not int or not 4 <= n <= 100000 for n in size)):
        raise ValueError("Expected positive image dimensions in pixels")
    width, height = size
    tips, lid = frame["tips_px"], frame["lid_px"]
    if type(tips) is not list or len(tips) != 2 or type(lid) is not list or len(lid) != 4:
        raise ValueError("Expected two tips and four lid corners")
    tips = [_point(p, width, height) for p in tips]
    lid = [_point(p, width, height) for p in lid]
    if len(set(tips + lid)) != 6:
        raise ValueError("Landmarks must be distinct")
    if any(math.dist(lid[i - 1], lid[i]) < 1 for i in range(4)):
        raise ValueError("Each lid edge must span at least one pixel")

    def cross(a, b, c):
        return (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])

    turns = [cross(lid[i], lid[(i + 1) % 4], lid[(i + 2) % 4]) for i in range(4)]
    if min(abs(n) for n in turns) < 1 or not (all(n > 0 for n in turns) or all(n < 0 for n in turns)):
        raise ValueError("Lid corners must follow a nondegenerate convex perimeter")
    jaw = _mid(*tips)
    left, right = _mid(lid[0], lid[1]), _mid(lid[2], lid[3])
    tip_vector = (tips[1][0] - tips[0][0], tips[1][1] - tips[0][1])
    box_vector = (right[0] - left[0], right[1] - left[1])
    span = math.hypot(*tip_vector)
    if span < 1 or math.hypot(*box_vector) < 1:
        raise ValueError("Tip and box axes require visible span")
    tip_angle = math.atan2(tip_vector[1], tip_vector[0])
    box_angle = math.atan2(box_vector[1], box_vector[0])
    angle = (math.degrees(box_angle - tip_angle) + 90) % 180 - 90
    ux, uy = tip_vector[0] / span, tip_vector[1] / span

    def projection(p):
        return (p[0] - tips[0][0]) * ux + (p[1] - tips[0][1]) * uy

    values = [projection(p) for p in lid]
    center = _mid(left, right)
    return dict(arm_id=frame["arm_id"], captured_ms=frame["captured_ms"],
                angle_error_deg=angle,
                center_error_px=[center[0] - jaw[0], center[1] - jaw[1]],
                span_px=span, brackets_projection=min(values) >= 0 and max(values) <= span,
                motion_permitted=False)


if __name__ == "__main__":
    try:
        print(json.dumps(measure(json.load(sys.stdin, object_pairs_hook=_pairs)), allow_nan=False))
    except (ValueError, KeyError, TypeError) as error:
        sys.exit(f"Box measurement unavailable: {error}")
