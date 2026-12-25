"""Provisional surfaces and appearance groups from one matched wrist pair.

Input XYZ and projection depths are millimetres. Returned indices refer to the
original rows, so callers can retain their own timestamps and uncertainty.
Neither a patch nor an appearance group proves free space or object identity.
"""

from math import hypot, isfinite, sqrt


def evidence(view, rows):
    """Find local support in at most 160 points from one fresh matched pair."""
    points = []
    for index, row in enumerate(rows):
        if index >= 160:
            break
        try:
            x, y, z, r, g, b, _stamp = row
            values = (x, y, z, r, g, b)
            if not all(isfinite(value) for value in values):
                continue
            projected = view.project((x, y, z))
            if projected is None or len(projected) != 3 or not all(isfinite(v) for v in projected):
                continue
            u, v, depth = projected
            if depth <= 0:
                continue
        except (TypeError, ValueError):
            continue
        points.append((index, (x, y, z), (r, g, b), (u, v, depth)))

    def distance_sq(a, b):
        return sum((left - right) ** 2 for left, right in zip(a[1], b[1]))

    near = []
    for a in points:
        near.append([j for j, b in enumerate(points) if a is not b
                     and hypot(a[3][0] - b[3][0], a[3][1] - b[3][1]) <= 19
                     and abs(a[3][2] - b[3][2]) <= 25
                     and distance_sq(a, b) <= 55 ** 2])

    patches = []
    seen = set()
    for i, a in enumerate(points):
        close = sorted(near[i], key=lambda j: distance_sq(a, points[j]))[:7]
        for j in close:
            b = points[j]
            k = next((k for k in close if k != j and k in near[j]
                      and abs((b[3][0]-a[3][0])*(points[k][3][1]-a[3][1])
                              - (b[3][1]-a[3][1])*(points[k][3][0]-a[3][0])) >= 24), None)
            if k is None:
                continue
            c = points[k]
            ab = [b[1][axis] - a[1][axis] for axis in range(3)]
            ac = [c[1][axis] - a[1][axis] for axis in range(3)]
            normal = (ab[1]*ac[2] - ab[2]*ac[1],
                      ab[2]*ac[0] - ab[0]*ac[2],
                      ab[0]*ac[1] - ab[1]*ac[0])
            length = sqrt(sum(value*value for value in normal))
            if length < 100:  # browser threshold: 0.0001 square metres
                continue
            if not any(m != j and m != k and m in near[j] and m in near[k]
                       and abs(sum(normal[axis] * (points[m][1][axis] - a[1][axis])
                                   for axis in range(3))) < 5*length for m in close):
                continue
            key = tuple(sorted((a[0], b[0], c[0])))
            if key not in seen:
                seen.add(key)
                patches.append(list(key))
            break

    objects = []
    visited = set()
    for i, seed in enumerate(points):
        if i in visited:
            continue
        group = [i]
        visited.add(i)
        for member in group:
            for j in near[member]:
                if j in visited or distance_sq(points[j], seed) > 90 ** 2:
                    continue
                if sqrt(sum((points[j][2][axis]-seed[2][axis])**2
                            for axis in range(3))) > 65:
                    continue
                visited.add(j)
                group.append(j)
        if len(group) >= 4:
            r, g, b = (sum(points[j][2][axis] for j in group) / len(group)
                       for axis in range(3))
            high = max(r, g, b)
            if high < 42:
                kind = "dark"
            elif high - min(r, g, b) < 30:
                kind = "neutral"
            elif min(r, g) > b + 30 and abs(r - g) < 35:
                kind = "yellow"
            elif r > g + 20 and r > b + 20:
                kind = "red"
            elif g > r + 20 and g > b + 20:
                kind = "green"
            elif b > r + 20 and b > g + 20:
                kind = "blue"
            else:
                kind = "mixed"
            objects.append({"kind": kind, "indices": [points[j][0] for j in group]})
            if len(objects) == 12:
                break
    return {"patches": patches, "objects": objects}
