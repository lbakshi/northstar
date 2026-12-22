"""Regression tests for paired, unpowered and powered bench simulations."""
import json
import unittest

import numpy as np

from sim.so101.twin.profile import PROFILE, bench_model
from sim.so101.twin.stops import compare_stops


class TwinStopsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = bench_model()
        cls.friction = cls.model.dof_frictionloss.copy()
        cls.study = compare_stops(cls.model)

    def test_every_input_is_paired_and_dynamics_remain_private(self):
        rows = self.study["trials"]
        self.assertEqual(len(rows), 54)
        self.assertEqual(len({(r["scenario"], r["elbow_center_deg"], r["friction_scale"],
                               r["initial_speed_deg_s"]) for r in rows}), 54)
        for row in rows:
            self.assertEqual(set(row["results"]), {"torque_off", "ramp_hold", "hold_then_off",
                                                    "catch_50ms", "catch_150ms", "catch_250ms"})
        self.assertEqual(self.model.opt.disableflags, 0)
        np.testing.assert_array_equal(self.model.dof_frictionloss, self.friction)
        json.dumps(self.study, allow_nan=False)

    def test_recorded_counts_are_distinct_from_simulated_inputs(self):
        for h, delta in zip(self.study["history"], [37.178, 12.041], strict=True):
            self.assertAlmostEqual(h["recorded_joint_delta_deg"], delta, places=3)
            index = PROFILE["saved"][h["joint"]]["id"] - 1
            self.assertNotEqual(h["pre_stop_counts"][index], h["trigger_count"])
        sensitivity = self.study["recorded_rest_alignment"]
        np.testing.assert_allclose([row["tool_z_mm"] for row in sensitivity],
                                   [4.109, -4.454, -11.219], atol=.001)
        self.assertTrue(all(row["contacts"] > 0 for row in sensitivity))

    def test_immediate_and_later_power_loss_end_in_contact(self):
        subset = self.study["zero_speed_torque_off"]
        self.assertEqual(subset["bench_contacts"], 18)
        np.testing.assert_allclose(subset["bench_time_range_s"], [.43, .72], atol=.01)
        for row in self.study["trials"]:
            off = row["results"]["torque_off"]
            delayed = row["results"]["hold_then_off"]
            self.assertEqual(off["peak_actuator_nm"], 0)
            self.assertEqual(off["peak_support_nm"], 0)
            self.assertGreater(delayed["peak_actuator_nm"], 0)
            self.assertGreater(delayed["bench_contact_s"], self.study["conditions"]["delayed_release_s"])
            self.assertGreater(delayed["bench_contact_s"], off["bench_contact_s"])
            for result in (off, delayed):
                self.assertFalse(result["passed"])
                self.assertEqual(result["first_contact"], "bench")
                self.assertEqual(result["monitored_s"], result["bench_contact_s"])
                self.assertIsNone(result["terminal_peak_speed_deg_s"])

    def test_hold_and_catch_are_separate_mechanisms(self):
        summary = self.study["summary"]
        for row in self.study["trials"]:
            hold = row["results"]["ramp_hold"]
            self.assertTrue(hold["passed"])
            self.assertIsNone(hold["first_contact"])
            self.assertLessEqual(hold["terminal_peak_speed_deg_s"], 1)
            self.assertLessEqual(hold["max_joint_change_deg"], 5)
            self.assertEqual(hold["monitored_s"], 1.5)
            self.assertGreater(hold["peak_actuator_nm"], 0)
            self.assertEqual(hold["peak_support_nm"], 0)
            for name in ("catch_50ms", "catch_150ms", "catch_250ms"):
                catch = row["results"][name]
                self.assertEqual(catch["peak_actuator_nm"], 0)
                self.assertGreater(catch["peak_support_nm"], 0)
                self.assertLessEqual(catch["peak_support_nm"], self.study["conditions"]["catch_cap_nm"])
        self.assertEqual(summary["catch_50ms"]["passed"], 54)
        self.assertGreater(summary["catch_250ms"]["max_joint_change_deg"], 5)
        self.assertEqual(summary["catch_250ms"]["bench_contacts"], 0)
        self.assertLess(summary["catch_250ms"]["passed"], 54)
        self.assertGreater(summary["catch_250ms"]["max_tool_drop_mm"],
                           summary["catch_50ms"]["max_tool_drop_mm"])

    def test_rejects_changed_timebase(self):
        model = bench_model()
        model.opt.timestep = .01
        with self.assertRaisesRegex(ValueError, "2 ms"):
            compare_stops(model)
