"""Focused checks for the offline synthetic uncertainty study."""

import json
import unittest

import numpy as np

from sim.so101.twin.profile import CENTER, DIRECTION, TICKS, ZERO_DEG, bench_model, bounds_deg
from sim.so101.twin.uncertainty import uncertainty_study


class UncertaintyStudyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = bench_model()
        cls.bounds = bounds_deg(cls.model)

    def test_reproducible_paired_cases_and_gravity_comparison(self):
        gravity = self.model.opt.gravity.copy()
        first = uncertainty_study(self.model, self.bounds, ZERO_DEG, samples=96, seed=101)
        second = uncertainty_study(self.model, self.bounds, ZERO_DEG, samples=96, seed=101)
        self.assertEqual(json.dumps(first, sort_keys=True, allow_nan=False),
                         json.dumps(second, sort_keys=True, allow_nan=False))
        np.testing.assert_array_equal(self.model.opt.gravity, gravity)
        self.assertEqual(first["accepted_samples"], 96)
        self.assertGreaterEqual(first["rejected_candidates"], 0)
        self.assertEqual(set(first["estimation_error"]),
                         {"quantization", "shoulder_reference", "count_noise",
                          "reversal_play", "combined"})
        for case in first["estimation_error"].values():
            self.assertEqual(case["count"], 96)
            self.assertLessEqual(case["median_mm"], case["p95_mm"])
            self.assertLessEqual(case["p95_mm"], case["worst_mm"])
            self.assertEqual(case["within_5mm_fraction"], case["within_5mm_count"] / 96)
        self.assertLess(first["estimation_error"]["quantization"]["worst_mm"],
                        first["estimation_error"]["shoulder_reference"]["worst_mm"])
        self.assertEqual(first["dynamic_tracking_error"]["gravity_on"]["count"], 12)
        self.assertEqual(first["dynamic_tracking_error"]["gravity_off"]["count"], 12)
        self.assertGreater(first["dynamic_tracking_error"]["gravity_on"]["median_mm"],
                           first["dynamic_tracking_error"]["gravity_off"]["median_mm"])
        for case in first["dynamic_tracking_error"].values():
            self.assertEqual(case["poses_with_contact"], 0)
            self.assertEqual(case["contact_steps"], 0)
        self.assertEqual(first["assumptions"]["center_count"], CENTER)
        self.assertEqual(first["assumptions"]["ticks_per_revolution"], TICKS)
        self.assertEqual(first["assumptions"]["count_signs"], DIRECTION.tolist())
        self.assertEqual(first["assumptions"]["shoulder_reference_ticks"], 11)
        cycle = first["quasistatic_reversal"]["samples"]
        self.assertEqual(cycle[18]["motor_delta_ticks"], 18)
        self.assertEqual(cycle[30]["motor_delta_ticks"], 6)
        self.assertEqual([s["link_delta_ticks"] for s in cycle[18:31]], [12] * 13)
        self.assertEqual(cycle[31]["link_delta_ticks"], 11)
        self.assertAlmostEqual(cycle[24]["tool_error_mm"], 0)
        self.assertGreater(cycle[30]["tool_error_mm"], 0)

    def test_rejects_bad_inputs_and_unreachable_pose_region(self):
        for bounds, zero, samples, seed in (
            (np.zeros((5, 2)), ZERO_DEG, 8, 1),
            (self.bounds, np.zeros(5), 8, 1),
            (self.bounds, ZERO_DEG, 0, 1),
            (self.bounds, ZERO_DEG, 8, -1),
            (np.zeros((6, 2)), ZERO_DEG, 8, 1),
        ):
            with self.subTest(samples=samples, seed=seed, shape=np.shape(bounds)):
                with self.assertRaises(ValueError):
                    uncertainty_study(self.model, bounds, zero, samples=samples, seed=seed)

    def test_seed_changes_synthetic_sample(self):
        a = uncertainty_study(self.model, self.bounds, ZERO_DEG, samples=24, seed=1)
        b = uncertainty_study(self.model, self.bounds, ZERO_DEG, samples=24, seed=2)
        self.assertNotEqual(a["estimation_error"]["combined"],
                            b["estimation_error"]["combined"])
