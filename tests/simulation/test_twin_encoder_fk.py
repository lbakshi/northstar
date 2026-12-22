"""The count-only estimator agrees with MuJoCo at encoded joint poses."""
import unittest

import numpy as np

from sim.so101.twin.encoder_fk import EncoderFK
from sim.so101.twin.profile import COUNT_LIMITS, bench_model, estimate_pose


class EncoderFKTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = bench_model()
        cls.estimator = EncoderFK(cls.model)

    def test_position_matches_independent_mujoco_forward_kinematics(self):
        rng = np.random.default_rng(212)
        candidates = rng.integers(COUNT_LIMITS[:, 0], COUNT_LIMITS[:, 1] + 1,
                                  size=(100, 6))
        valid = []
        for row in candidates:
            try:
                estimate_pose(self.model, row)
            except ValueError:
                continue
            valid.append(row)
        self.assertGreater(len(valid), 60)
        counts = np.asarray(valid)
        predictions = self.estimator.predict_mm(counts)
        truth = np.array([estimate_pose(self.model, row)["tool_mm"] for row in counts])
        self.assertEqual(predictions.shape, (len(counts), 3))
        np.testing.assert_allclose(predictions, truth, rtol=0, atol=1e-8)

    def test_jaw_encoder_cannot_move_fixed_gripperframe(self):
        rows = np.array([[2047, 2047, 2047, 2047, 2047, jaw]
                         for jaw in (1934, 2047, 2160, 2600)])
        predictions = self.estimator.predict_mm(rows)
        np.testing.assert_allclose(predictions, np.broadcast_to(predictions[0], (4, 3)),
                                   atol=1e-10)

    def test_rejects_bad_count_shapes_and_limits(self):
        for bad in (np.array([2047] * 6), np.zeros((2, 5), dtype=int),
                    np.full((1, 6), 2047.0), np.full((1, 6), True),
                    np.array([[0] * 6]), np.array([[4096] * 6]),
                    np.array([[2047] * 5 + [2739]])):
            with self.subTest(shape=bad.shape, dtype=bad.dtype), self.assertRaises(ValueError):
                self.estimator.predict_mm(bad)
        self.assertEqual(self.estimator.predict_mm(np.empty((0, 6), dtype=int)).shape, (0, 3))

    def test_rejects_model_angle_outside_actuator_range(self):
        model = bench_model()
        model.actuator_ctrlrange[0, 0] = -0.1
        estimator = EncoderFK(model)
        with self.assertRaisesRegex(ValueError, "model or actuator"):
            estimator.predict_mm(np.array([[1890, 2047, 2047, 2047, 2047, 2047]]))

    def test_static_geometry_snapshot_and_unsupported_axis(self):
        model = bench_model()
        estimator = EncoderFK(model)
        sample = np.array([[2047] * 6])
        before = estimator.predict_mm(sample)
        model.body_pos[model.body("upper_arm").id, 0] += .01
        np.testing.assert_array_equal(estimator.predict_mm(sample), before)
        model.jnt_axis[model.joint("shoulder_lift").id] = [1, 0, 0]
        with self.assertRaisesRegex(ValueError, "Unsupported joint layout"):
            EncoderFK(model)


if __name__ == "__main__":
    unittest.main()
