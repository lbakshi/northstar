"""Contract tests for the geometry-independent joint route search."""

import math
import unittest

from coordination.astra.joint_route import find_route


BOUNDS = ((-90, 90), (-90, 90), (0, 0), (0, 0), (0, 0), (0, 40))
START = (-60, 0, 0, 0, 0, 10)
GOAL = (60, 0, 0, 0, 0, 10)


def around_disc(a, b):
    """Segment in the first two joints must avoid a radius-20 disc."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length_squared = dx * dx + dy * dy
    fraction = 0 if length_squared == 0 else max(
        0, min(1, -(a[0] * dx + a[1] * dy) / length_squared)
    )
    return (a[0] + fraction * dx) ** 2 + (a[1] + fraction * dy) ** 2 > 20 ** 2


class JointRouteTests(unittest.TestCase):
    def test_direct_and_zero_budget(self):
        route = find_route(START, GOAL, BOUNDS, lambda a, b: True, max_nodes=0)
        self.assertEqual(route, (tuple(map(float, START)), tuple(map(float, GOAL))))
        self.assertEqual(find_route(START, GOAL, BOUNDS, around_disc, max_nodes=0), ())

    def test_detour_is_deterministic_bounded_and_clear(self):
        route = find_route(START, GOAL, BOUNDS, around_disc, max_nodes=40)
        self.assertGreater(len(route), 2)
        self.assertEqual(route[0], tuple(map(float, START)))
        self.assertEqual(route[-1], tuple(map(float, GOAL)))
        self.assertEqual(route, find_route(START, GOAL, BOUNDS, around_disc, max_nodes=40))
        self.assertLess(abs(route[1][1]), 45)  # Verified trim of the first bend.
        for point in route:
            self.assertTrue(all(low <= angle <= high for angle, (low, high) in zip(point, BOUNDS)))
            self.assertEqual(point[5], 10.0)
        for a, b in zip(route, route[1:]):
            self.assertTrue(around_disc(a, b))

    def test_invalid_endpoints_and_impossible_partition(self):
        calls = []

        def partition(a, b):
            calls.append((a, b))
            return (a[0] < 0) == (b[0] < 0)

        self.assertEqual(find_route(START, GOAL, BOUNDS, partition, max_nodes=20), ())
        self.assertTrue(calls)
        self.assertEqual(find_route(START, GOAL, BOUNDS, lambda a, b: a != START), ())

    def test_tree_search_around_opposing_gates(self):
        def gates(a, b):
            for x, must_be_above in ((-25, True), (25, False)):
                if min(a[0], b[0]) <= x <= max(a[0], b[0]):
                    if a[0] == b[0]:
                        return False
                    y = a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0])
                    if (must_be_above and y <= 20) or (not must_be_above and y >= -20):
                        return False
            return True

        route = find_route(START, GOAL, BOUNDS, gates, max_nodes=40)
        self.assertGreaterEqual(len(route), 4)
        self.assertEqual(route[0], tuple(map(float, START)))
        self.assertEqual(route[-1], tuple(map(float, GOAL)))
        self.assertTrue(all(gates(a, b) for a, b in zip(route, route[1:])))

    def test_rejects_invalid_requests(self):
        cases = (
            ((math.nan,) + START[1:], GOAL, BOUNDS, 10),
            (START, GOAL, BOUNDS[:5], 10),
            (START, GOAL, ((1, -1),) + BOUNDS[1:], 10),
            ((-91,) + START[1:], GOAL, BOUNDS, 10),
            (START, GOAL, BOUNDS, -1),
            (START[:5], GOAL, BOUNDS, 10),
            (START, GOAL, ((math.inf, 90),) + BOUNDS[1:], 10),
            (("-60",) + START[1:], GOAL, BOUNDS, 10),
            ((True,) + START[1:], GOAL, BOUNDS, 10),
            (START, GOAL, (("-90", 90),) + BOUNDS[1:], 10),
            (START, GOAL, ((False, 90),) + BOUNDS[1:], 10),
            (START, GOAL, ((-1e308, 1e308),) + BOUNDS[1:], 10),
        )
        for start, goal, bounds, budget in cases:
            with self.subTest(start=start, bounds=bounds, budget=budget):
                with self.assertRaises(ValueError):
                    find_route(start, goal, bounds, lambda a, b: True, max_nodes=budget)
        with self.assertRaises(ValueError):
            find_route(START, GOAL, BOUNDS, None)
        with self.assertRaises(ValueError):
            find_route(START, GOAL, BOUNDS, lambda a, b: True, seed=1.5)

    def test_numpy_real_bounds_when_available(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("NumPy is unavailable")
        bounds = tuple((np.float32(low), np.float64(high)) for low, high in BOUNDS)
        self.assertEqual(len(find_route(START, GOAL, bounds, around_disc)), 3)


if __name__ == "__main__":
    unittest.main()
