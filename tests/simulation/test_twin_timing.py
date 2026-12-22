"""Timestamp errors must change only how dense simulated joint motion is observed."""

import unittest

import numpy as np

from sim.so101.twin.gravity_fit import MOVING_READS, STEPS_PER_READ
from sim.so101.twin.timing import sample_motion


class TimingTests(unittest.TestCase):
    def setUp(self):
        steps = np.arange(MOVING_READS * STEPS_PER_READ + 1, dtype=float)
        self.angles = np.stack((steps[:, None] * np.arange(1, 7),
                                100 + steps[:, None] * np.arange(1, 7)), axis=0)
        self.delays = np.zeros((2, MOVING_READS))

    def test_nominal_times_match_existing_sampling(self):
        np.testing.assert_array_equal(sample_motion(self.angles, self.delays),
                                      self.angles[:, STEPS_PER_READ::STEPS_PER_READ])

    def test_fixed_and_fractional_delays_interpolate_all_joints(self):
        original = self.angles.copy()
        delays = self.delays.copy()
        delays[0] = 3.0
        delays[1] = 5.0
        sampled = sample_motion(self.angles, delays)
        expected_steps = np.arange(1, MOVING_READS + 1) * STEPS_PER_READ
        np.testing.assert_allclose(sampled[0],
                                   (expected_steps[:, None] - 1.5) * np.arange(1, 7))
        np.testing.assert_allclose(sampled[1],
                                   100 + (expected_steps[:, None] - 2.5) * np.arange(1, 7))
        np.testing.assert_array_equal(self.angles, original)
        np.testing.assert_array_equal(self.delays, np.zeros_like(self.delays))

    def test_varying_delay_per_observation(self):
        delays = self.delays.copy()
        delays[0, ::2] = 2
        delays[1, 1::2] = 4
        sampled = sample_motion(self.angles, delays)
        self.assertEqual(sampled.shape, (2, MOVING_READS, 6))
        self.assertEqual(sampled[0, 0, 0], 4)
        self.assertEqual(sampled[0, 1, 0], 10)
        self.assertEqual(sampled[1, 1, 0], 108)

    def test_invalid_shapes_values_and_timestamps(self):
        bad_delays = [self.delays[:1], np.full_like(self.delays, np.nan),
                      np.full_like(self.delays, 11), np.full_like(self.delays, -1)]
        reordered = self.delays.copy()
        reordered[:, 1] = 11
        bad_delays.append(reordered)
        for delays in bad_delays:
            with self.subTest(delays=delays.shape, first=delays[0, 0]):
                with self.assertRaises(ValueError):
                    sample_motion(self.angles, delays)
        for angles in (self.angles[:, :-1], self.angles[:, :, :5],
                       np.full_like(self.angles, np.inf), self.angles[:0]):
            with self.assertRaises(ValueError):
                sample_motion(angles, self.delays)


if __name__ == "__main__":
    unittest.main()
