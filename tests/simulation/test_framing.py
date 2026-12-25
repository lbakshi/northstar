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

    def test_opposing_cropped_edges_favor_joint_improvement(self):
        def edge_assessment(delta):
            report = assess(delta)
            if delta == [8, 0, 0, 0, 0, 0]:
                report["edge_gain_px"] = dict(left=3., right=3., top=0., bottom=0.)
            else:
                report["edge_gain_px"] = dict(left=8., right=-8., top=0., bottom=0.)
            return report

        options = framing_options(sample(), assess=edge_assessment, visited=[],
                                  cropped=("left", "right"), cancelled=lambda: False)
        self.assertEqual(options[0]["delta"], [8, 0, 0, 0, 0, 0])
        self.assertEqual(options[0]["edge_gain_px"]["right"], 3.)
        self.assertIs(options[0]["motion_permitted"], False)

        def changed(delta):
            report = edge_assessment(delta)
            report["blocked"] = delta == [8, 0, 0, 0, 0, 0]
            return report
        blocked = framing_options(sample(), assess=changed, visited=[],
                                  cropped=("left", "right"), cancelled=lambda: False)
        self.assertTrue(blocked)
        self.assertNotIn([8, 0, 0, 0, 0, 0], [o["delta"] for o in blocked])

    def test_worsened_direction_can_be_deprioritized_without_being_vetoed(self):
        first = framing_options(sample(), assess=assess, visited=[],
                                cancelled=lambda: False)
        previous = first[0]["delta"]
        revised = framing_options(sample(), assess=assess, visited=[],
                                  cancelled=lambda: False,
                                  discouraged=(previous,))
        self.assertNotEqual(revised[0]["delta"], previous)
        def only_previous(delta):
            return dict(assess(delta), blocked=delta != previous)
        still_available = framing_options(sample(), assess=only_previous,
                                          visited=[], cancelled=lambda: False,
                                          discouraged=(previous,))
        self.assertEqual(still_available[0]["delta"], previous)
        with self.assertRaises(ValueError):
            framing_options(sample(), assess=assess, visited=[],
                            cancelled=lambda: False, discouraged=([1, 0, 0],))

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
        with self.assertRaises(ValueError):
            framing_options(sample(), assess=lambda delta: {
                **assess(delta), "edge_gain_px": {"left": float("nan")}},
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
