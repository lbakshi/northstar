"""Check the separation between encoder input, MuJoCo truth and reach targets."""
import json
import unittest
from unittest.mock import patch

import numpy as np

from sim.so101.twin import heights
from sim.so101.twin.encoder_fk import EncoderFK
from sim.so101.twin.motion import reach_and_rotate
from sim.so101.twin.profile import CENTER, TICKS, ZERO_DEG, bench_model, bounds_deg


class HeightStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = bench_model()
        cls.bounds = bounds_deg(cls.model)
        cls.predictor = EncoderFK(cls.model)

    def test_hidden_alignment_is_constant_and_changes_only_two_sensors(self):
        step = 360 / TICKS
        joints = np.radians([ZERO_DEG, ZERO_DEG + 10 * step])
        offsets = np.array([[0, 0], [step, -2 * step]])
        readings = heights._readings(joints, offsets)
        self.assertEqual(readings.shape, (2, 2, 6))
        np.testing.assert_array_equal(readings[0], [[CENTER] * 6, [CENTER + 10] * 6])
        np.testing.assert_array_equal(readings[1] - readings[0], [[0, -1, 2, 0, 0, 0]] * 2)

    def test_same_counts_allow_distinct_positions(self):
        example = heights._ambiguity(self.model, self.predictor, np.full(6, CENTER))
        self.assertGreater(example["separation_mm"], 22)
        for shift, point in zip(example["shoulder_elbow_deg"], example["possible_positions_mm"]):
            angles = ZERO_DEG.copy()
            angles[1:3] += shift
            counts = heights._readings(np.radians([angles]), [shift])[0]
            np.testing.assert_array_equal(counts[0], example["counts"])
            np.testing.assert_allclose(self.predictor.predict_mm(counts)[0], example["predicted_mm"])
            self.assertGreater(np.linalg.norm(np.subtract(point, example["predicted_mm"])), 10)

    def test_scoring_distinguishes_moving_settled_and_whole_path(self):
        errors = np.zeros((2, 2, 6, 3))
        errors[0, 0, 0] = [0, 0, 20]   # approach only
        errors[0, 0, 2] = [3, 4, 0]    # exactly at tolerance on arrival
        errors[1, 1, 4] = [4, 4, 0]    # one wrist sample exceeds tolerance
        results, pairs = heights._score(errors)
        self.assertEqual(results["approach"]["worst_mm"], 20)
        self.assertEqual(results["settled"]["worst_mm"], 5)
        self.assertEqual(results["at_height"]["count"], 16)
        self.assertEqual(results["at_height"]["within_5mm_count"], 15)
        self.assertEqual(results["at_height"]["p95_abs_z_mm"], 0)
        self.assertEqual(results["sampled_paths_always_within_5mm"], 3)
        np.testing.assert_array_equal(pairs, [True, False])

    def test_continuous_reach_and_rejection_of_invalid_motion(self):
        target = (310, 0, 250)
        approach, wrist = reach_and_rotate(self.model, self.bounds, target)
        for i in (1, 2):
            np.testing.assert_array_equal(approach[i][-1], wrist[i][0])
        for key, bad in (("contact_samples", 1), ("inside_limits", False), ("settled", False)):
            phase = (dict(wrist[0], **{key: bad}), *wrist[1:])
            with patch.object(heights, "reach_and_rotate", return_value=(approach, phase)):
                with self.assertRaisesRegex(ValueError, "Invalid or unsettled"):
                    heights._trace(self.model, self.bounds, target)

    def test_paired_low_high_sweep_and_reproducibility(self):
        # Run the real offset grid with a smaller target set for the unit suite.
        with patch.object(heights, "HEIGHTS_MM", (100, 400)), patch.object(heights, "XY_MM", ((310, 0),)):
            study = heights.height_study(self.model)
            self.assertEqual(study, heights.height_study(self.model))
            other = heights.height_study(self.model, seed=102)
        json.dumps(study, allow_nan=False)
        self.assertEqual(study["reach_count"], 2)
        low, high = study["by_height"]
        for panel in (low, high):
            self.assertEqual(panel["tracking"]["paths_within_5mm"], 1)
            pred = panel["prediction"]
            self.assertLess(pred["aligned"]["at_height"]["worst_mm"], 1)
            self.assertEqual(pred["both_100"]["sampled_paths"], 441)
            self.assertEqual(pred["both_100"]["at_height"]["count"], 42 * 441)
            self.assertEqual(pred["both_100"]["approach"]["count"], 40 * 441)
            self.assertEqual(pred["both_100"]["settled"]["count"], 2 * 441)
            self.assertLess(pred["both_025"]["at_height"]["p95_mm"],
                            pred["both_100"]["at_height"]["p95_mm"])
        totals = study["all_at_height_samples"]
        self.assertEqual(totals["both_100"]["count"], 2 * 42 * 441)
        self.assertEqual(totals["both_025"]["offset_pairs_always_within_5mm"], 441)
        self.assertLess(totals["both_100"]["offset_pairs_always_within_5mm"], 441)
        self.assertEqual(totals["both_100"], other["all_at_height_samples"]["both_100"])
        self.assertNotEqual(totals["both_100_noise"], other["all_at_height_samples"]["both_100_noise"])

    def test_rejects_invalid_seed_and_timebase(self):
        for seed in (-1, False, 3.5):
            with self.assertRaisesRegex(ValueError, "seed"):
                heights.height_study(self.model, seed)
        model = bench_model()
        model.opt.timestep = .01
        with self.assertRaisesRegex(ValueError, "2 ms"):
            heights.height_study(model)
