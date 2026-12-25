"""Pure, bounded camera-view advice for one supervised SO-101 task.

``project(counts)`` gives the nominal camera eye in base-frame millimetres.
``clear(delta)`` is a caller-supplied nominal simulation screen, not proof of
physical clearance. A proposal never authorizes or dispatches movement.
"""

from itertools import combinations, product
import math


def _counts(values):
    if not isinstance(values, (list, tuple)) or len(values) != 6:
        return None
    if any(type(value) is not int for value in values):
        return None
    return tuple(values)


def _eye(values):
    try:
        eye = tuple(float(value) for value in values)
    except (TypeError, ValueError, OverflowError):
        return None
    if len(eye) != 3 or not all(math.isfinite(value) for value in eye):
        return None
    return eye


def _distance(a, b):
    return math.dist(a, b)


def choose_view(sample, *, project, clear, previous, limit, attempts, needed):
    """Suggest a short, overlapping extra view, or return ``None``.

    The caller decides whether a task permits exploration, checks actual path
    clearance and current feedback, and reassesses the new paired observation.
    ``attempts`` counts consecutive exploratory moves and must be reset only
    after useful new evidence or ordinary task progress. This function has no
    state and cannot infer those conditions from a point map.
    """
    if needed is not True or type(attempts) is not int or not 0 <= attempts < 2:
        return None
    if type(limit) is not int or limit < 1:
        return None
    if not callable(project) or not callable(clear) or not isinstance(sample, dict):
        return None
    row, bounds = sample.get("row"), sample.get("bounds")
    if not isinstance(row, (list, tuple)) or len(row) < 2:
        return None
    measured, goals = _counts(row[0]), _counts(row[1])
    if measured is None or goals is None or any(abs(a - b) > 2 for a, b in zip(measured, goals)):
        return None
    if not isinstance(bounds, (list, tuple)) or len(bounds) != 6:
        return None
    ranges = []
    for pair in bounds:
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or any(type(value) is not int for value in pair) or pair[0] > pair[1]):
            return None
        ranges.append(pair)
    try:
        start = _eye(project(list(measured)))
    except Exception:
        return None
    reference = None if previous is None else _eye(previous)
    if start is None or (previous is not None and reference is None):
        return None

    # Prefer fewer axes. From the rehearsal start two joints can move the
    # camera only 11.6 mm, so consider a third within the same step limits.
    magnitudes = tuple(value for value in (4, 8, 12, 16, 24) if value <= limit)
    for axes in (1, 2, 3):
        candidates = []
        for joints, size, signs in product(combinations(range(5), axes), magnitudes,
                                          product((-1, 1), repeat=axes)):
            delta = [0] * 6
            for joint, sign in zip(joints, signs):
                delta[joint] = sign * size
            if any(not low <= offset <= high for offset, (low, high) in zip(delta, ranges)):
                continue
            target = [goal + offset for goal, offset in zip(goals, delta)]
            try:
                eye = _eye(project(target))
            except Exception:
                continue
            if eye is None:
                continue
            shift = _distance(start, eye)
            if not 12 <= shift <= 60:
                continue
            if reference is not None and _distance(reference, eye) < 8:
                continue
            score = (abs(shift - 20), max(abs(value) for value in delta),
                     sum(abs(value) for value in delta), tuple(delta))
            candidates.append((score, delta, shift))
        for _, delta, shift in sorted(candidates):
            try:
                if clear(list(delta)) is not True:
                    continue
            except Exception:
                continue
            return {"delta": delta, "expected_shift_mm": round(shift, 2),
                    "motion_permitted": False}
    return None
