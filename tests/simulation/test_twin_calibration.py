"""Simulated calibration must identify two hidden zeros from the count history alone."""
import json
import unittest
from unittest.mock import patch

import numpy as np

from sim.so101.twin.calibration import STARTS, _observe, _score, _vary_dynamics, calibration_study
from sim.so101.twin.gravity_fit import (
    MOVING_READS, REST_READS, GravityFit, passive_copy, passive_motion, scale_gripper,
)
from sim.so101.twin.profile import ZERO_DEG, bench_model


class CalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bench = bench_model()
        cls.generator = passive_copy(cls.bench)
        cls.solver = GravityFit(cls.bench)

    def test_blind_fit_with_identical_start_counts_and_opposite_offsets(self):
        rng = np.random.default_rng(242)
        phase = rng.uniform(-.5, .5, STARTS.shape)
        histories = []
        for hidden in (np.array([.83, -.91]), np.array([-.83, .91])):
            counts = _observe(self.generator, hidden, phase)
            np.testing.assert_array_equal(counts[:, 0], STARTS)
            self.assertEqual(counts.shape, (42, REST_READS + MOVING_READS, 6))
            self.assertIn(counts.dtype.kind, "iu")
            histories.append(counts)
            fit = self.solver.estimate(counts)
            # No reliance on a particular order of the calibration poses.
            shuffled = self.solver.estimate(counts[rng.permutation(len(counts))])
            for method in ("fitted_dynamics_deg", "fitted_mass_deg"):
                np.testing.assert_allclose(fit[method], hidden, atol=.25, rtol=0)
                np.testing.assert_allclose(shuffled[method], fit[method], atol=1e-10)
        np.testing.assert_array_equal(histories[0][:, :REST_READS], histories[1][:, :REST_READS])
        self.assertFalse(np.array_equal(*histories))

    def test_unknown_drag_gravity_and_gripper_mass(self):
        model = passive_copy(self.bench)
        scale_gripper(model, 1.05)
        _vary_dynamics(model, self.bench, np.array([.025, -.02]), np.array([.04, -.03]), 1.2)
        hidden = np.array([.68, -.84])
        rng = np.random.default_rng(830)
        counts = _observe(model, hidden, rng.uniform(-.5, .5, STARTS.shape))
        fit = self.solver.estimate(counts)
        np.testing.assert_allclose(fit["fitted_mass_deg"], hidden, atol=.25, rtol=0)
        self.assertAlmostEqual(fit["gripper_mass_fraction"], .05, delta=.02)
        self.assertLess(np.linalg.norm(fit["fitted_mass_deg"] - hidden),
                        np.linalg.norm(fit["fixed_dynamics_deg"] - hidden))

    def test_invalid_uninformative_and_single_heading_data(self):
        static = np.repeat(STARTS[:, None], REST_READS + MOVING_READS, axis=1)
        for values in (static.astype(float), static[:, :-1], static[:, :, :5],
                       np.zeros_like(static), static[:2]):
            with self.assertRaises(ValueError):
                self.solver.estimate(values)
        with self.assertRaisesRegex(ValueError, "Insufficient"):
            self.solver.estimate(static)
        static[:, -1, 1] += 20
        with self.assertRaisesRegex(ValueError, "pan headings"):
            self.solver.estimate(static[:14])
        static[:, 2, 2] += 5
        with self.assertRaisesRegex(ValueError, "stationary"):
            self.solver.estimate(static)

    def test_passive_only_and_no_contact_or_out_of_range_starts(self):
        with self.assertRaisesRegex(ValueError, "disabled"):
            passive_motion(self.bench, ZERO_DEG)
        for pose in ([0, 0, 75, 0, 0, 20], [140, 0, 0, 0, 0, 20]):
            with self.assertRaises(ValueError):
                passive_motion(self.generator, pose)

    def test_both_joints_must_pass_without_rounding(self):
        errors = np.array([[.25, -.25], [.25001, 0], [0, -.25001]])
        result = _score(np.zeros_like(errors), errors)
        self.assertEqual(result["both_within_tolerance"], 1)
        self.assertEqual(result["joint_pass_counts"], [2, 2])

    def test_deterministic_blind_study_and_independent_model(self):
        model = self.bench
        copied = [v.copy() for v in (model.opt.gravity, model.dof_damping,
                                      model.dof_frictionloss, model.body_mass, ZERO_DEG)]
        original = GravityFit.estimate
        calls = []

        def observe(solver, counts):
            self.assertIn(counts.dtype.kind, "iu")
            self.assertEqual(counts.shape, (42, 91, 6))
            calls.append(counts[:, 0].copy())
            return original(solver, counts)

        # Keep the real simulator and solver. The separate reach tests cover
        # held-out scoring, so avoid computing six sets of identical reaches.
        with patch("sim.so101.twin.calibration.validate_reaches", return_value={}), \
                patch.object(GravityFit, "estimate", observe):
            first = calibration_study(model, trials=2, seed=715)
            second = calibration_study(model, trials=2, seed=715)
        self.assertEqual(len(calls), 2 * (1 + 2 * 5))
        self.assertEqual(first, second)
        json.dumps(first, allow_nan=False)
        self.assertTrue(first["no_gravity_control"]["estimate_rejected"])
        self.assertTrue(first["no_gravity_control"]["identical_histories"])
        self.assertEqual(first["scores"]["rounded"]["fitted_dynamics"]["both_within_tolerance"], 2)
        primary = first["primary_estimator"]
        self.assertEqual(first["scores"]["rounded"][primary]["both_within_tolerance"], 2)
        self.assertEqual(model.opt.disableflags, 0)
        for before, after in zip(copied, (model.opt.gravity, model.dof_damping, model.dof_frictionloss,
                                          model.body_mass, ZERO_DEG), strict=True):
            np.testing.assert_array_equal(before, after)

    def test_invalid_inputs_rejected_before_running(self):
        for trials, seed in ((0, 5), (True, 2), (501, 1), (1, -1), (1, 1.2)):
            with self.assertRaises(ValueError):
                calibration_study(self.bench, trials, seed)
