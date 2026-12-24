"""Deterministic, bounded joint-space routing for six-angle arm poses.

Angles and limits are in degrees. ``clear(a, b)`` must check the entire
straight segment, including its endpoints; this module knows no geometry.
``max_nodes`` limits added search vertices, excluding the two endpoints.
"""

import math
import numbers
import random


def _angles(values, name):
    try:
        result = tuple(_number(value) for value in values)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must contain six finite angles") from exc
    if len(result) != 6 or not all(math.isfinite(value) for value in result):
        raise ValueError(f"{name} must contain six finite angles")
    return result


def _number(value):
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError("angles and bounds must be real numbers")
    return float(value)


def find_route(start, goal, bounds, clear, *, max_nodes=160, seed=101):
    """Return a clear route including both endpoints, or ``()`` on failure.

    Invalid requests raise ``ValueError``. A zero node budget tests only the
    direct segment. The last joint stays fixed if its endpoint angles match.
    """
    start = _angles(start, "start")
    goal = _angles(goal, "goal")
    try:
        limits = tuple(tuple(_number(value) for value in pair) for pair in bounds)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("bounds must contain six finite (low, high) pairs") from exc
    if len(limits) != 6:
        raise ValueError("bounds must contain six finite (low, high) pairs")
    if any(len(pair) != 2 or not all(math.isfinite(value) for value in pair)
           for pair in limits):
        raise ValueError("bounds must contain six finite (low, high) pairs")
    if any(low > high or not low <= a <= high or not low <= b <= high
           for (low, high), a, b in zip(limits, start, goal)):
        raise ValueError("endpoints must lie within ordered bounds")
    if not callable(clear):
        raise ValueError("clear must be callable")
    if isinstance(max_nodes, bool) or not isinstance(max_nodes, int) or max_nodes < 0:
        raise ValueError("max_nodes must be a nonnegative integer")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    spans = tuple(high - low for low, high in limits)
    if not all(math.isfinite(span) for span in spans):
        raise ValueError("bound ranges must be finite")

    if not clear(start, start) or not clear(goal, goal):
        return ()
    if clear(start, goal):
        return (start, goal)
    if max_nodes == 0:
        return ()

    active = tuple(j for j, span in enumerate(spans) if span and (j != 5 or start[5] != goal[5]))

    def within(joint, angle):
        low, high = limits[joint]
        return min(high, max(low, angle))

    def travel(waypoint):
        # Coordinated axes finish together. Prefer less peak joint travel
        # per leg, breaking ties by total displacement across all joints.
        legs = [[abs(x-y) for x, y in zip(endpoint, waypoint)] for endpoint in (start, goal)]
        return sum(map(max, legs)), sum(map(sum, legs))

    # A short, reproducible one-bend search often avoids a small obstruction
    # without building trees. Count each proposal against a fixed work cap.
    proposals = min(36, 2 * max_nodes)
    tried = 0
    for fraction in (0.5, 0.25, 0.75):
        base = tuple(within(j, a + fraction * (b - a))
                     for j, (a, b) in enumerate(zip(start, goal)))
        for magnitude in (0.25, 0.5):
            candidates = []
            for joint in active:
                for sign in (-1, 1):
                    if tried >= proposals:
                        break
                    tried += 1
                    waypoint = list(base)
                    waypoint[joint] = within(joint, base[joint] + sign * magnitude * spans[joint])
                    waypoint = tuple(waypoint)
                    if waypoint != start and waypoint != goal and clear(start, waypoint) and clear(waypoint, goal):
                        # The base point is on the blocked direct path. Keep
                        # only smaller offsets whose two edges are verified.
                        blocked, accepted = base[joint], waypoint[joint]
                        for _ in range(4):
                            trial_angle = (blocked + accepted) / 2
                            trial = list(waypoint)
                            trial[joint] = within(joint, trial_angle)
                            trial = tuple(trial)
                            if clear(start, trial) and clear(trial, goal):
                                waypoint = trial
                                accepted = trial[joint]
                            else:
                                blocked = trial[joint]
                        candidates.append(waypoint)
            if candidates:
                return (start, min(candidates, key=travel), goal)

    rng = random.Random(seed)
    trees = [[(start, -1)], [(goal, -1)]]

    def distance(a, b):
        return sum(((a[j] - b[j]) / spans[j]) ** 2 for j in active)

    def nearest(tree, target):
        return min(range(len(tree)), key=lambda index: distance(tree[index][0], target))

    def trace(tree, index):
        path = []
        while index >= 0:
            point, index = tree[index]
            path.append(point)
        return path

    # Attempts are capped even when every proposed extension is obstructed.
    added = 0
    for attempt in range(8 * max_nodes):
        if added >= max_nodes or not active:
            break
        side = 0 if len(trees[0]) <= len(trees[1]) else 1
        tree, other = trees[side], trees[1 - side]
        if attempt % 5 == 0:
            target = other[rng.randrange(len(other))][0]
        else:
            target = tuple(
                rng.uniform(*limits[j]) if j in active else start[j]
                for j in range(6)
            )
        parent = nearest(tree, target)
        origin = tree[parent][0]
        length = math.sqrt(distance(origin, target))
        if length == 0:
            continue
        ratio = min(1.0, 0.22 / length)
        point = tuple(within(j, origin[j] + ratio * (target[j] - origin[j])) if j in active else start[j]
                      for j in range(6))
        if point == origin or not clear(origin, point):
            continue
        tree.append((point, parent))
        added += 1
        adjacent = nearest(other, point)
        opposite = other[adjacent][0]
        if clear(point, opposite):
            if side == 0:
                route = list(reversed(trace(tree, len(tree) - 1))) + trace(other, adjacent)
            else:
                route = list(reversed(trace(other, adjacent))) + trace(tree, len(tree) - 1)
            # Greedy shortcutting reduces needless intermediate commands.
            short = [route[0]]
            index = 0
            checks = 0
            while index < len(route) - 1:
                next_index = index + 1
                for candidate in range(len(route) - 1, index + 1, -1):
                    if checks >= 4 * max_nodes:
                        break
                    checks += 1
                    if clear(route[index], route[candidate]):
                        next_index = candidate
                        break
                short.append(route[next_index])
                index = next_index
            return tuple(short)
    return ()
