"""Simulated transmission states and actual timestamps must stay outside the estimator."""

import json
import unittest
from unittest.mock import patch

import mujoco as mj
import numpy as np

from sim.so101.twin.calibration import STARTS, _observe
from sim.so101.twin.gravity_fit import JOINTS, REST_READS, GravityFit, passive_copy
from sim.so101.twin.profile import ZERO_DEG, bench_model
from sim.so101.twin.robustness import (
    CHECKS, CHECK_COUNTS, _draw, _observations, robustness_study,
)
from sim.so101.twin.transmission import Transmission


class RobustnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bench = bench_model()

    def setUp(self):
        self.varied = passive_copy(self.bench)

    def test_rigid_observations_match_calibration_before_and_after_noise(self):
        rng = np.random.default_rng(852)
        zero, initial, flanks, noise, check_noise, delays = _draw(self.varied, self.bench, rng)
        motors, links, peaks = Transmission(self.bench).simulate(self.varied, initial, zero, flanks)
        np.testing.assert_array_equal(motors, links)
        self.assertEqual(peaks, {})
        rng = np.random.default_rng(852)
        reference = _observe(self.varied, rng.uniform(-1, 1, 2), rng.uniform(-.5, .5, STARTS.shape))
        histories, checks = _observations(motors, zero, np.zeros_like(delays), noise, check_noise)
        np.testing.assert_array_equal(histories - noise, reference)
        np.testing.assert_array_equal(histories[:, 0] - noise[:, 0], STARTS)
        self.assertTrue(set(CHECK_COUNTS[:, 0]).isdisjoint(STARTS[:, 0]))
        late, late_checks = _observations(motors, zero, delays, noise, check_noise)
        np.testing.assert_array_equal(histories[:, :REST_READS], late[:, :REST_READS])
        self.assertFalse(np.array_equal(histories, late))
        self.assertFalse(np.array_equal(checks, late_checks))

    def test_opposite_flanks_start_at_identical_encoders_and_cross_gap(self):
        arm = Transmission(self.bench, backlash=True)
        poses = np.repeat(CHECKS[:1], 2, axis=0)
        motors, links, peaks = arm.simulate(self.varied, poses, ZERO_DEG, np.array([[1, 1], [-1, -1]]))
        np.testing.assert_array_equal(motors[0, 0], motors[1, 0])
        relative = (links - motors)[:, :, JOINTS]
        np.testing.assert_allclose(relative[:, 0], [[.5, .5], [-.5, -.5]], atol=1e-10)
        # The second elbow moves through the gap and settles against the other stop.
        self.assertTrue(np.any(np.abs(relative[1, :, 1]) < .1))
        self.assertAlmostEqual(relative[1, -1, 1], .5, delta=.01)
        self.assertTrue(np.all(peaks["play"] < .65))
        self.assertFalse(np.allclose(motors[0, 1:], motors[1, 1:]))

    def test_spring_preload_balances_gravity_and_disappears_without_load(self):
        arm = Transmission(self.bench, flex=True)
        sides = np.ones((2, 2))
        motors, links, peaks = arm.simulate(self.varied, CHECKS, ZERO_DEG, sides)
        self.assertGreater(peaks["flex"].max(), .2)
        data = mj.MjData(self.varied)
        data.qpos[:] = np.radians(links[1, 0])
        mj.mj_forward(self.varied, data)
        deflection = (links - motors)[1, 0, JOINTS]
        np.testing.assert_allclose(deflection, -.5 * data.qfrc_bias[JOINTS], atol=1e-7)
        self.varied.opt.gravity[:] = 0
        motors, links, _ = arm.simulate(self.varied, CHECKS, ZERO_DEG, sides)
        np.testing.assert_allclose(links, motors, atol=1e-10)

    def test_link_angles_reproduce_combined_model_geometry(self):
        arm = Transmission(self.bench, backlash=True, flex=True)
        sides = np.array([[-1, 1]])
        _, links, _ = arm.simulate(self.varied, CHECKS[:1], ZERO_DEG, sides)
        states = arm._release(CHECKS[0], sides[0])
        for step in (0, 36, 250):
            reference = mj.MjData(self.varied)
            actual = mj.MjData(arm.model)
            actual.qpos[:] = np.radians(states[step])
            reference.qpos[:] = np.radians(links[0, step])
            mj.mj_forward(arm.model, actual)
            mj.mj_forward(self.varied, reference)
            np.testing.assert_allclose(reference.site_xpos, actual.site_xpos, atol=1e-10)
            np.testing.assert_allclose(reference.site_xmat, actual.site_xmat, atol=1e-10)

    def test_invalid_releases_abort_without_clipping(self):
        arm = Transmission(self.bench, backlash=True)
        sides = np.ones((1, 2))
        with self.assertRaisesRegex(ValueError, "disabled"):
            arm.simulate(self.bench, CHECKS[:1], ZERO_DEG, sides)
        with self.assertRaisesRegex(ValueError, "flank"):
            arm.simulate(self.varied, CHECKS[:1], ZERO_DEG, sides * 0)
        for pose in ([0, 0, 75, 0, 0, 20], [102, 0, 0, 0, 0, 20], [np.nan] * 6):
            with self.subTest(pose=pose), self.assertRaises(ValueError):
                arm.simulate(self.varied, np.array([pose]), ZERO_DEG, sides)

    def test_paired_count_only_fit_is_repeatable_and_bench_unchanged(self):
        original = GravityFit.estimate
        calls = []

        def fit(solver, counts):
            self.assertEqual(counts.shape, (42, 91, 6))
            self.assertIn(counts.dtype.kind, "iu")
            self.assertEqual(solver._model.nq, 6)
            calls.append(counts.copy())
            return original(solver, counts)

        bench = self.bench
        before = [v.copy() for v in (bench.dof_damping, bench.dof_frictionloss,
                                      bench.opt.gravity, ZERO_DEG)]
        with patch.object(GravityFit, "estimate", fit):
            first = robustness_study(bench, trials=1, seed=101)
            repeat = robustness_study(bench, trials=1, seed=101)
        self.assertEqual(first, repeat)
        json.dumps(first, allow_nan=False)
        self.assertEqual(len(calls), 16)
        for counts in calls[1:8]:
            np.testing.assert_array_equal(counts[:, :REST_READS], calls[0][:, :REST_READS])
            self.assertFalse(np.array_equal(counts, calls[0]))
        scores = first["scores"]
        self.assertEqual(scores["baseline"]["zero_offsets"]["both_within_tolerance"], 1)
        self.assertEqual(scores["combined"]["zero_offsets"]["both_within_tolerance"], 0)
        for comparison in scores.values():
            self.assertEqual(comparison["zero_offsets"]["cases"], 1)
            self.assertEqual(comparison["held_out_link_angles"]["cases"], 200)
        self.assertEqual(bench.opt.disableflags, 0)
        self.assertEqual(bench.nq, 6)
        for old, new in zip(before, (bench.dof_damping, bench.dof_frictionloss,
                                     bench.opt.gravity, ZERO_DEG), strict=True):
            np.testing.assert_array_equal(old, new)

    def test_reject_invalid_trial_parameters(self):
        for n, seed in ((0, 2), (501, 2), (True, 1), (1, -5), (2, .5)):
            with self.assertRaises(ValueError):
                robustness_study(self.bench, n, seed)
