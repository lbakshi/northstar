"""Pure range and fault checks. No bus, motor or simulator required."""
import unittest
from adapters.hardware import so101, so101_control as control, so101_pi as pi


class Limits(unittest.TestCase):
    def test_signed_envelopes(self):
        joint = so101.reference()["joints"]["gripper"]
        for degrees in (-12, -10, -1, 1, 10, 12):
            offset = pi.travel_counts(degrees)
            points = pi.waypoints(2000, offset, joint)
            self.assertEqual(points[-1], 2000 + offset)
            self.assertLessEqual(abs(offset) * 360 / 4096, abs(degrees))
            for a, b in zip([2000] + points, points):
                self.assertGreater((b - a) * degrees, 0)
                self.assertLessEqual(abs(b - a), 20)

    def test_out_of_range(self):
        joint = so101.reference()["joints"]["gripper"]
        for v in (float("nan"), float("inf"), 0, -13, 12.1):
            with self.assertRaises(ValueError):
                pi.travel_counts(v)
        with self.assertRaises(control.Halt):
            pi.waypoints(1378, pi.travel_counts(-10), joint)

    def test_release_gap_is_still_a_failure(self):
        arm = so101.reference()
        record = control.capture(arm, pi.TEST, simulation=False)
        session = pi.ColdGripper(None, arm, record)
        with self.assertRaises(control.Halt):
            session._gap_error("gripper", 1378, 1383, "preflight")
        session.phase = "release"
        session._gap_error("gripper", 1378, 1383, "preflight")
        self.assertEqual(record["release_gap_counts"], 5)
        self.assertEqual(record["outcome"], "failed")
        self.assertNotEqual(record["release"], "verified-off")
