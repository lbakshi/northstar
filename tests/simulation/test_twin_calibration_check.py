"""Held-out reach scoring for frozen encoder calibration estimates."""
import json
import unittest
from unittest.mock import patch

import numpy as np

from sim.so101.twin.calibration_check import TARGETS_MM, validate_reaches
from sim.so101.twin.encoder_fk import EncoderFK
from sim.so101.twin.profile import bench_model


class CalibrationCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = bench_model()

    def test_exact_offset_reduces_gripper_error_on_new_reaches(self):
        truth = np.array([[1., 1.], [-1., 1.], [.7, -.4]])
        score = validate_reaches(self.model, truth, truth)
        self.assertEqual(score["trials"], 3)
        self.assertEqual(len(score["targets_xyz_mm"]), 3)
        self.assertEqual(score["targets_xyz_mm"], [list(t) for t in TARGETS_MM])
        self.assertEqual(score["before"]["count"], 3 * 3 * score["samples_per_target"])
        self.assertLess(score["after"]["p95_mm"], score["before"]["p95_mm"])
        self.assertLess(score["after"]["worst_mm"], .65)
        self.assertTrue(score["simulation"])
        json.dumps(score, allow_nan=False)

    def test_zero_correction_is_noop(self):
        truth = [[.7, -.3]]
        score = validate_reaches(self.model, truth, [[0, 0]])
        self.assertEqual(score["before"], score["after"])

    def test_invalid_inputs_and_model_state_fail(self):
        for truth, estimate in (([], []), ([[1]], [[1]]), ([[0, 0]], [[1]]),
                                ([[np.nan, 0]], [[0, 0]]), ([[0, 0]], [[np.inf, 0]])):
            with self.subTest(truth=truth, estimate=estimate), self.assertRaises(ValueError):
                validate_reaches(self.model, truth, estimate)
        model = bench_model()
        model.opt.timestep = .01
        with self.assertRaisesRegex(ValueError, "2 ms"):
            validate_reaches(model, [[0, 0]], [[0, 0]])
        with self.assertRaisesRegex(ValueError, "two finite"):
            EncoderFK(self.model, [0])

    def test_predictor_receives_only_integer_count_batches(self):
        original = EncoderFK.predict_mm
        calls = []

        def inspect(estimator, counts):
            values = np.asarray(counts)
            self.assertEqual(values.shape[1], 6)
            self.assertIn(values.dtype.kind, "iu")
            calls.append(values.copy())
            return original(estimator, counts)

        with patch.object(EncoderFK, "predict_mm", inspect):
            validate_reaches(self.model, [[.3, -.4]], [[.3, -.4]])
        self.assertEqual(len(calls), 6)
        for baseline, corrected in zip(calls[::2], calls[1::2], strict=True):
            np.testing.assert_array_equal(baseline, corrected)
