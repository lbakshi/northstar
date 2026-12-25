"""Synthetic checks for advisory, bounded wrist framing options."""

import unittest

from coordination.astra.framing import framing_options


def sample(bounds=None):
    return {"state": "Holding", "row": [[100, 200, 300, 400, 500, 600],
                                        [100, 200, 300, 400, 500, 600]],
            "bounds": bounds or [[-24, 24]] * 6}


def assess(delta):
    x = delta[0] + delta[3] * .4
    y = delta[1] - delta[4] * .6 + delta[2] * .5
    return {"blocked": False, "reason": "No mapped intersection in nominal model",
            "nearest_mm": 50., "camera_shift_mm": 2.,
            "image_shift_px": [x * .2, y * .2], "clearance": "unknown"}


class FramingOptions(unittest.TestCase):
    def test_bounded_diverse_and_repeatable(self):
        calls = []

        def checked(delta):
            calls.append(delta[:])
            return assess(delta)

        first = framing_options(sample(), assess=checked, visited=[],
                                cancelled=lambda: False)
        again = framing_options(sample(), assess=assess, visited=[],
                                cancelled=lambda: False)
        self.assertEqual(first, again)
        self.assertLessEqual(len(calls), 32)
        self.assertEqual(len(first), 6)
        self.assertTrue(any(sum(bool(v) for v in option["delta"]) == 2
                            for option in first))
        self.assertGreaterEqual(len({(option["image_shift_px"][0] > 0,
                                      option["image_shift_px"][1] > 0)
                                     for option in first}), 3)
        for option in first:
            self.assertEqual(option["delta"][5], 0)
            self.assertLessEqual(max(map(abs, option["delta"])), 24)
            self.assertLessEqual(sum(map(abs, option["delta"])), 32)
            self.assertIs(option["motion_permitted"], False)
            self.assertEqual(option["clearance"], "unknown")

    def test_bounds_visited_and_measured_goal_gap(self):
        restricted = sample([[0, 0], [-8, 0], [0, 0], [0, 0], [0, 0], [0, 0]])
        visited = [[100, 192, 300, 400, 500, 600]]
        options = framing_options(restricted, assess=assess, visited=visited,
                                  cancelled=lambda: False)
        self.assertEqual(options, [])
        unsettled = sample()
        unsettled["row"][0][1] -= 3
        self.assertEqual(framing_options(unsettled, assess=assess, visited=[],
                                         cancelled=lambda: False), [])

    def test_blocked_paths_never_become_options(self):
        def mapped(delta):
            report = assess(delta)
            report["blocked"] = delta[0] > 0
            return report

        options = framing_options(sample(), assess=mapped, visited=[],
                                  cancelled=lambda: False)
        self.assertTrue(options)
        self.assertTrue(all(option["delta"][0] <= 0 for option in options))

    def test_cancellation_and_invalid_assessment_propagate(self):
        with self.assertRaises(InterruptedError):
            framing_options(sample(), assess=assess, visited=[],
                            cancelled=lambda: True)
        ticks = 0

        def cancel():
            nonlocal ticks
            ticks += 1
            return ticks == 3

        with self.assertRaises(InterruptedError):
            framing_options(sample(), assess=assess, visited=[],
                            cancelled=cancel)
        with self.assertRaises(ValueError):
            framing_options(sample(), assess=lambda _: {"blocked": False},
                            visited=[], cancelled=lambda: False)
        with self.assertRaises(ValueError):
            framing_options(sample(), assess=lambda _: {**assess([8, 0, 0, 0, 0, 0]),
                                                         "clearance": "clear"},
                            visited=[], cancelled=lambda: False)

    def test_far_or_ineffective_changes_are_withheld(self):
        def far(delta):
            return {**assess(delta), "camera_shift_mm": 31.}

        self.assertEqual(framing_options(sample(), assess=far, visited=[],
                                         cancelled=lambda: False), [])
        def still(delta):
            return {**assess(delta), "image_shift_px": [0., 0.]}
        self.assertEqual(framing_options(sample(), assess=still, visited=[],
                                         cancelled=lambda: False), [])


if __name__ == "__main__":
    unittest.main()
