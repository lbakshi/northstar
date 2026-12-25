"""Bounded camera-framing options from a measured SO-101 hold.

These are advisory alternatives for an already authorized task. The caller
checks authority, fresh images, the full path and the controller again.
"""

from itertools import combinations, product
import math


def _counts(values):
    if not isinstance(values, (tuple, list)) or len(values) != 6:
        return None
    if any(type(value) is not int for value in values):
        return None
    return tuple(values)


def _ranges(values):
    if not isinstance(values, (tuple, list)) or len(values) != 6:
        return None
    result = []
    for pair in values:
        if (not isinstance(pair, (tuple, list)) or len(pair) != 2
                or any(type(value) is not int for value in pair)
                or pair[0] > pair[1]):
            return None
        result.append(tuple(pair))
    return result


def _assessment(value):
    """Reject malformed measurements instead of passing them to a motion plan."""
    if not isinstance(value, dict) or type(value.get("blocked")) is not bool:
        raise ValueError("Invalid mapped-path assessment")
    if value.get("clearance") != "unknown" or not isinstance(value.get("reason"), str):
        raise ValueError("Mapped-path assessment must preserve uncertainty")
    nearest = value.get("nearest_mm")
    shift = value.get("camera_shift_mm")
    image = value.get("image_shift_px")
    edge_gain = value.get("edge_gain_px")
    if (nearest is not None and (type(nearest) not in (float, int)
                                or not math.isfinite(nearest) or nearest < 0)
            or type(shift) not in (float, int) or not math.isfinite(shift)
            or shift < 0 or not isinstance(image, (tuple, list)) or len(image) != 2
            or any(type(v) not in (float, int) or not math.isfinite(v) for v in image)):
        raise ValueError("Invalid mapped-path distance or image estimate")
    if edge_gain is not None and (not isinstance(edge_gain, dict)
            or set(edge_gain) not in (set(), {"left", "right", "top", "bottom"})
            or any(type(v) not in (int, float) or not math.isfinite(v)
                   or abs(v) > 1000 for v in edge_gain.values())):
        raise ValueError("Invalid predicted edge motion")
    return nearest, float(shift), tuple(float(v) for v in image), edge_gain


def _same_direction(delta, previous):
    """Compare joint-space directions without treating them as image evidence."""
    norm = math.sqrt(sum(v*v for v in delta) * sum(v*v for v in previous))
    return norm > 0 and sum(a*b for a, b in zip(delta, previous)) >= .8 * norm


def framing_options(sample, *, assess, visited, cancelled, tracking_limits=(2,) * 6,
                    cropped=(), retreat=False, alternate=False, discouraged=(), coordinated=False):
    """Propose at most six distinct, small camera turns with nominal assessments.

    Up to 32 ordinary or 180 full-search candidates are assessed. Sampling does not claim an unobserved path
    is clear. The returned image offset is the predicted shift of a stationary
    scene center in right/down pixels on the 160 x 120 analysis image.
    """
    if not callable(assess) or not callable(cancelled):
        raise TypeError("Expected assessment and cancellation callbacks")
    if cancelled():
        raise InterruptedError("Task cancelled before framing assessment")
    if not isinstance(sample, dict) or sample.get("state") not in (None, "Holding"):
        return []
    row = sample.get("row")
    if not isinstance(row, (tuple, list)) or len(row) < 2:
        return []
    measured, goals, bounds = _counts(row[0]), _counts(row[1]), _ranges(sample.get("bounds"))
    if (measured is None or goals is None or bounds is None
            or any(abs(a - b) > limit for a, b, limit in
                   zip(measured, goals, tracking_limits, strict=True))):
        return []
    if not isinstance(discouraged, (tuple, list)):
        raise ValueError("Invalid discouraged directions")
    old_directions = []
    for previous in discouraged:
        direction = _counts(previous)
        if direction is None:
            raise ValueError("Invalid discouraged direction")
        old_directions.append(direction)
    seen = set()
    for previous in visited:
        pose = _counts(previous)
        if pose is None:
            raise ValueError("Invalid visited goal")
        seen.add(pose)

    # Twenty one-axis probes, then coordinated changes. Reassess all
    # against fresh telemetry on the next decision instead of caching scores.
    deltas = []
    for axis, magnitude, sign in product(range(5), (8, 16), (-1, 1)):
        delta = [0] * 6
        delta[axis] = sign * magnitude
        deltas.append(delta)
    # The instrumented simulator can also test the full set of two-axis
    # directions. Keep the same per-joint and total travel bounds.
    full_search = retreat or alternate or coordinated
    axes = combinations(range(5), 2) if full_search else ((0, 3), (1, 4), (2, 3))
    for a, b in axes:
        for sa, sb in product((-2, -1, 1, 2) if full_search else (-1, 1), repeat=2):
            delta = [0] * 6
            delta[a], delta[b] = 8 * sa, 8 * sb
            deltas.append(delta)
    options = []
    for delta in deltas:
        if cancelled():
            raise InterruptedError("Task cancelled during framing assessment")
        travel = [g + d - m for m, g, d in zip(measured, goals, delta)]
        if (max(map(abs, travel)) > 24 or sum(map(abs, travel)) > 32
                or any(not low <= step <= high for step, (low, high) in zip(delta, bounds))
                or sum(abs(v) for v in delta) > 32
                or tuple(goal + step for goal, step in zip(goals, delta)) in seen):
            continue
        report = assess(delta)
        nearest, shift, image, edges = _assessment(report)
        pixels = math.hypot(*image)
        if report["blocked"] or shift > 30 or pixels > 24 or (not retreat and pixels < .35):
            continue
        candidate = dict(report, delta=list(delta))
        candidate["motion_permitted"] = False
        # More visible displacement gives Astra a meaningful framing choice.
        # Prefer some separation from the veto margin and limited translation.
        margin = nearest if nearest is not None else 0.0
        gain = image[0] * (("left" in cropped) - ("right" in cropped))
        gain += image[1] * (("top" in cropped) - ("bottom" in cropped))
        if edges and cropped:
            inward = [edges[edge] for edge in cropped]
            # A move that brings one cropped side inward while losing another
            # is less useful than one that improves both.
            gain = min(inward)
            combined = sum(inward)
        else:
            combined = gain
        # Retreat may temporarily worsen the crop. Only a later observation
        # can support switching to framing from another angle.
        advance = report["away_mm"] if retreat else gain
        repeated = int(any(_same_direction(delta, old) for old in old_directions))
        score = (max(0, 25 - margin), repeated, -advance, -combined,
                 -min(pixels, 8) + shift * .2, shift, -min(margin, 80),
                 sum(abs(v) for v in delta), tuple(delta))
        sector = round(4 * math.atan2(image[1], image[0]) / math.pi) % 8
        options.append((score, sector, candidate))
    options.sort(key=lambda row: row[0])
    chosen, sectors = [], set()
    for _, sector, candidate in options:
        if sector not in sectors:
            chosen.append(candidate)
            sectors.add(sector)
            if len(chosen) == 6:
                return chosen
    for _, _, candidate in options:
        if candidate not in chosen:
            chosen.append(candidate)
            if len(chosen) == 6:
                break
    return chosen
