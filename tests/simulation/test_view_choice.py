"""Offline tests for bounded, advisory viewpoint selection."""

import json
import unittest

from coordination.astra.view_choice import choose_view


def sample(*, measured=None, goals=None, bounds=None):
    measured = [100, 200, 300, 400, 500, 600] if measured is None else measured
    return {"row": [measured, measured if goals is None else goals],
            "bounds": [[-24, 24]] * 5 + [[0, 0]] if bounds is None else bounds}


def project(counts):
    # Synthetic measured-count projection, millimetres in one fixed base frame.
    return [1.5 * (counts[0] - 100), 1.5 * (counts[1] - 200), 100]


class ViewChoiceTests(unittest.TestCase):
    def test_proposes_overlapping_advisory_view_without_jaw_motion(self):
        advice = choose_view(sample(), project=project, clear=lambda delta: True,
                             previous=None, limit=16, attempts=0, needed=True)
        self.assertFalse(advice["motion_permitted"])
        self.assertEqual(advice["delta"][5], 0)
        self.assertGreaterEqual(advice["expected_shift_mm"], 12)
        self.assertLessEqual(advice["expected_shift_mm"], 60)
        self.assertLessEqual(max(map(abs, advice["delta"])), 16)
        json.dumps(advice)

    def test_skips_when_unneeded_budget_exhausted_or_stalled(self):
        arguments = dict(project=project, clear=lambda delta: True,
                         previous=None, limit=16, attempts=0, needed=True)
        self.assertIsNone(choose_view(sample(), **{**arguments, "needed": False}))
        self.assertIsNone(choose_view(sample(), **{**arguments, "attempts": 2}))
        self.assertIsNone(choose_view(sample(), **{**arguments, "limit": 4}))
        self.assertIsNone(choose_view(sample(goals=[110, 200, 300, 400, 500, 600]), **arguments))

    def test_respects_bounds_reference_and_nominal_screen(self):
        arguments = dict(project=project, previous=[0, 0, 100], limit=24,
                         attempts=1, needed=True)
        restricted = sample(bounds=[[0, 0], [0, 0], [0, 0], [0, 0], [0, 0], [0, 0]])
        self.assertIsNone(choose_view(restricted, clear=lambda delta: True, **arguments))
        self.assertIsNone(choose_view(sample(), clear=lambda delta: False, **arguments))
        # With only the negative pan candidate allowed, the old reference lies
        # at that candidate eye; returning to it is not a useful new view.
        negative = sample(measured=[112, 200, 300, 400, 500, 600],
                          bounds=[[-12, 0]] + [[0, 0]] * 5)
        self.assertIsNone(choose_view(negative, clear=lambda delta: True, **arguments))

    def test_coordinates_two_axes_only_when_single_axis_is_insufficient(self):
        def short_axis_projection(counts):
            return [0.75 * (counts[0] - 100) + 0.75 * (counts[1] - 200), 0, 100]

        advice = choose_view(sample(), project=short_axis_projection,
                             clear=lambda delta: True, previous=None,
                             limit=12, attempts=0, needed=True)
        self.assertEqual(sum(value != 0 for value in advice["delta"]), 2)
        self.assertGreaterEqual(advice["expected_shift_mm"], 12)

    def test_rejects_bad_projection_or_sample_without_motion(self):
        arguments = dict(clear=lambda delta: True, previous=None,
                         limit=16, attempts=0, needed=True)
        self.assertIsNone(choose_view(sample(), project=lambda counts: [float("nan"), 0, 0], **arguments))
        self.assertIsNone(choose_view(sample(measured=[True] * 6), project=project, **arguments))
        self.assertIsNone(choose_view(sample(), project=project,
                                      **{**arguments, "previous": [float("inf"), 0, 0]}))


if __name__ == "__main__":
    unittest.main()
