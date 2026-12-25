"""Conservative recognition of saved nominal-frame SO-101 surroundings.

Rows are supported [x, y, z, r, g, b, stamp_ms] landmarks in base-frame mm.
Only fresh matched-pair observations belong here. Results identify a candidate
map for revalidation; neither a match nor a distinction proves clearance.
"""

import math


_CELL_MM = 30
_COMPARABLE_MM = 30
_MATCH_MM = 8
_COLOR_DISTANCE = 50
_MIN_EYE_SHIFT_MM = 12


def _inconclusive():
    return {"status": "inconclusive", "environment": None, "confidence": 0.0}


def _point(value):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return None
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in value):
        return None
    return tuple(float(v) for v in value)


def _rows(value):
    if not isinstance(value, (list, tuple)) or len(value) > 4096:
        return None
    rows = []
    for row in value:
        if not isinstance(row, (list, tuple)) or len(row) != 7:
            return None
        xyz = _point(row[:3])
        if (xyz is None or any(type(c) is not int or not 0 <= c <= 255 for c in row[3:6])
                or type(row[6]) is not int or row[6] < 0):
            return None
        rows.append((xyz, tuple(row[3:6])))
    return rows


def _cell(xyz):
    return tuple(math.floor(v / _CELL_MM) for v in xyz)


def _index(rows):
    cells = {}
    for index, (xyz, _) in enumerate(rows):
        cells.setdefault(_cell(xyz), []).append(index)
    return cells


def _nearby(cells, xyz):
    x, y, z = _cell(xyz)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                yield from cells.get((x + dx, y + dy, z + dz), ())


def _spread(points):
    if len(points) < 3:
        return False
    spans = [max(p[axis] for p in points) - min(p[axis] for p in points)
             for axis in range(3)]
    return sum(span >= 30 for span in spans) >= 2


def _compare(saved, cells, observed):
    """Return unique saved IDs for coverage, disagreement and stable anchors."""
    stable, comparable, different, geometric = set(), set(), set(), set()
    used = set()
    for xyz, color in observed:
        nearby = []
        for index in _nearby(cells, xyz):
            if index in used:
                continue
            other_xyz, other_color = saved[index]
            distance = math.dist(xyz, other_xyz)
            if distance <= _COMPARABLE_MM:
                color_distance = math.dist(color, other_color)
                nearby.append((distance, color_distance, index))
        if not nearby:
            continue  # Absent or outside the saved field is unknown, not changed.
        exact = [item for item in nearby
                 if item[0] <= _MATCH_MM and item[1] <= _COLOR_DISTANCE]
        distance, _, index = min(exact or nearby)
        used.add(index)
        comparable.add(index)
        if exact:
            stable.add(index)
        else:
            different.add(index)
            if distance > _MATCH_MM:
                geometric.add(index)
    return comparable, different, geometric, stable


def _separated(eyes):
    return any(math.dist(a, b) >= _MIN_EYE_SHIFT_MM
               for i, a in enumerate(eyes) for b in eyes[i + 1:])


def recognize(environments, observations):
    """Return recognized, distinct or inconclusive with conservative evidence.

    ``distinct`` requires each of two separated overlapping views to differ
    on at least 80% of reliably comparable rows against *every* saved map.
    A few distributed unchanged anchors establish alignment first. Missing
    points, moved points beyond local overlap and camera-frame shifts remain
    unknown. The caller verifies device, workspace and calibration identity.
    """
    if (not isinstance(environments, dict) or not environments
            or not isinstance(observations, (list, tuple)) or not 1 <= len(observations) <= 12):
        return _inconclusive()
    views = []
    for observation in observations:
        if not isinstance(observation, dict):
            return _inconclusive()
        eye, rows = _point(observation.get("eye")), _rows(observation.get("rows"))
        if eye is None or rows is None or not rows:
            return _inconclusive()
        views.append((eye, rows))

    matches = []
    all_distinct = True
    distinct_strengths = []
    for env_id, raw in environments.items():
        if not isinstance(env_id, str) or not env_id:
            return _inconclusive()
        saved = _rows(raw)
        if saved is None or len(saved) < 8:
            all_distinct = False
            continue
        cells = _index(saved)
        evidence = [_compare(saved, cells, rows) for _, rows in views]
        comparable = sum(len(item[0]) for item in evidence)
        different = sum(len(item[1]) for item in evidence)
        covered = set().union(*(item[0] for item in evidence))
        anchors = set().union(*(item[3] for item in evidence))
        aligned = _spread([saved[i][0] for i in anchors])
        if aligned and comparable >= 8 and len(covered) >= max(8, math.ceil(0.5 * len(saved))):
            fraction = (comparable - different) / comparable
            if fraction >= 0.7 and len(anchors) >= 8:
                matches.append((fraction, env_id))

        divergent = []
        reliable_views = 0
        for (eye, _), (seen, changed, geometric, stable) in zip(views, evidence):
            count = len(seen)
            if (count >= 15 and count >= math.ceil(0.5 * len(saved))
                    and len(stable) >= 3
                    and _spread([saved[i][0] for i in stable])
                    and _spread([saved[i][0] for i in seen])):
                reliable_views += 1
                if len(changed) / count >= 0.8 and len(geometric) / count >= 0.2:
                    divergent.append((eye, stable, changed, geometric,
                                      len(changed) / count))
        pairs = [(a, b) for i, a in enumerate(divergent) for b in divergent[i + 1:]]
        separated = any(math.dist(a[0], b[0]) >= _MIN_EYE_SHIFT_MM for a, b in pairs)
        consistent = all(len(a[1] & b[1]) >= 3
                         and len(a[2] & b[2]) >= 0.8 * min(len(a[2]), len(b[2]))
                         and len(a[3] & b[3]) >= 3 for a, b in pairs)
        if not separated or not consistent or len(divergent) != reliable_views or not aligned:
            all_distinct = False
        else:
            distinct_strengths.append(min(item[4] for item in divergent))

    matches.sort(reverse=True)
    if matches:
        if len(matches) > 1 and matches[0][0] - matches[1][0] < 0.15:
            return _inconclusive()
        return {"status": "recognized", "environment": matches[0][1],
                "confidence": round(matches[0][0], 3)}
    if all_distinct and distinct_strengths and _separated([eye for eye, _ in views]):
        return {"status": "distinct", "environment": None,
                "confidence": round(min(distinct_strengths), 3)}
    return _inconclusive()
