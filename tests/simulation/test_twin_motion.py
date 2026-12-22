"""Simulation-only checks for the synthetic fixed-tool motion study."""

import json
import unittest

import numpy as np

from sim.so101.twin.motion import _progress, compare_motion
from sim.so101.twin.profile import bench_model, bounds_deg


class TwinMotionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        model = bench_model()
        cls.study = compare_motion(model, bounds_deg(model))

    def test_optimized_path_reduces_measured_drift_with_shared_endpoints(self):
        study = self.study
        self.assertEqual(study["selected"], "optimized")
        direct = study["baseline"]
        chosen = next(c["metrics"] for c in study["candidates"]
                      if c["gain"] == study["selected_gain"] and c["timing"] == study["selected_timing"])
        self.assertLess(chosen["max_tool_drift_mm"], direct["max_tool_drift_mm"])
        self.assertLessEqual(chosen["total_joint_travel_deg"], 1.3 * direct["total_joint_travel_deg"])
        self.assertLessEqual(chosen["absolute_actuator_work_j"], 1.5 * direct["absolute_actuator_work_j"])
        self.assertLessEqual(chosen["peak_actuator_torque_nm"], 1.25 * direct["peak_actuator_torque_nm"])
        self.assertTrue(chosen["settled"] and chosen["inside_limits"])
        self.assertLess(chosen["max_tool_drift_mm"], 1)
        budget = min((c for c in study["candidates"]
                      if c["accepted"] and c["metrics"]["max_tool_drift_mm"] <= 5),
                     key=lambda c: c["metrics"]["absolute_actuator_work_j"])
        self.assertEqual(budget["gain"], study["lowest_work_gain_within_5mm"])
        self.assertEqual(budget["timing"], study["lowest_work_timing_within_5mm"])
        self.assertLess(budget["metrics"]["absolute_actuator_work_j"], direct["absolute_actuator_work_j"])
        self.assertLess(budget["metrics"]["peak_actuator_torque_nm"], direct["peak_actuator_torque_nm"])
        np.testing.assert_allclose(np.array(study["lowest_work_path_deg"])[[0, -1]],
                                   study["endpoint_joint_deg"], atol=0.001)
        self.assertLess(budget["metrics"]["total_joint_travel_deg"], chosen["total_joint_travel_deg"])
        self.assertEqual(chosen["duration_s"], direct["duration_s"])
        self.assertEqual(chosen["final_tool_mm"], direct["final_tool_mm"])
        self.assertEqual(chosen["final_joint_deg"], direct["final_joint_deg"])
        self.assertEqual(chosen["bench_contact_samples"], direct["bench_contact_samples"])
        self.assertEqual(chosen["bench_contact_samples"], 0)
        self.assertEqual(chosen["contact_samples"], 0)
        self.assertGreater(chosen["min_tool_height_mm"], 0)
        self.assertGreater(direct["peak_actuator_torque_nm"], 0)
        self.assertEqual(len(chosen["joint_travel_deg"]), 6)
        self.assertEqual(json.loads(json.dumps(study, allow_nan=False))["selected"], "optimized")
        path = np.asarray(study["selected_path_deg"])
        self.assertEqual(path.shape, (41, 6))
        np.testing.assert_allclose(path[[0, -1]], study["endpoint_joint_deg"], atol=0.001)
        limits = bounds_deg(bench_model())
        self.assertTrue(np.all(path >= limits[:, 0] - 1e-6))
        self.assertTrue(np.all(path <= limits[:, 1] + 1e-6))

    def test_timing_preserves_endpoints_and_does_not_reverse(self):
        for timing in ("smoothstep", "trapezoid"):
            values = np.array([_progress(t, timing) for t in np.linspace(0, 1, 1001)])
            np.testing.assert_allclose(values[[0, 500, -1]], [0, .5, 1])
            self.assertTrue(np.all(np.diff(values) > 0))
            np.testing.assert_allclose(values + values[::-1], 1)

    def test_endpoints_are_inside_intersected_limits(self):
        limits = bounds_deg(bench_model())
        endpoints = np.asarray(self.study["endpoint_joint_deg"])
        self.assertTrue(np.all(endpoints >= limits[:, 0] - 0.001))
        self.assertTrue(np.all(endpoints <= limits[:, 1] + 0.001))
        np.testing.assert_allclose(endpoints[:, 3:], [[-28, 35, 22], [28, -35, 8]], atol=0.001)

    def test_rejects_invalid_or_infeasible_limits(self):
        model = bench_model()
        limits = bounds_deg(model)
        bad = limits.copy()
        bad[0, 1] = bad[0, 0]
        with self.assertRaisesRegex(ValueError, "increasing"):
            compare_motion(model, bad)
        narrow = limits.copy()
        narrow[3] = [-10, 10]
        with self.assertRaisesRegex(ValueError, "wrist endpoints"):
            compare_motion(model, narrow)
        impossible = limits.copy()
        impossible[:3] = [[60, 61], [60, 61], [60, 61]]
        with self.assertRaisesRegex(ValueError, "infeasible"):
            compare_motion(model, impossible)


if __name__ == "__main__":
    unittest.main()
