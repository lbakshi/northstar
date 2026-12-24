"""Pure range and fault checks. No bus, motor or simulator required."""
import unittest
from adapters.hardware import so101, so101_control as control
from interfaces.commands.so101 import Request

TEST = Request("gripper", "stop-test", 1.5)


class Limits(unittest.TestCase):
    def test_release_gap_is_still_a_failure(self):
        arm = so101.reference()
        record = control.capture(arm, TEST, simulation=False)
        session = control.MeasuredGripper(None, arm, TEST, record)
        with self.assertRaises(control.Halt):
            session._gap_error("gripper", 1378, 1383, "preflight")
        session.phase = "release"
        session._gap_error("gripper", 1378, 1383, "preflight")
        self.assertEqual(record["release_gap_counts"], 5)
        self.assertEqual(record["outcome"], "failed")
        self.assertNotEqual(record["release"], "verified-off")


class GripperPacing(unittest.TestCase):
    def setUp(self):
        arm = so101.reference()
        self.session = control.MeasuredGripper(None, arm, TEST, control.capture(arm, TEST, simulation=False))

    def test_observed_limit_and_timeout(self):
        session = self.session
        session.position = 1378
        self.assertTrue(session._wait_for_feedback(1383, 1384, 0))
        self.assertTrue(session._wait_for_feedback(1383, 1383, .040))
        self.assertTrue(session._wait_for_feedback(1383, 1384, .099))
        with self.assertRaises(control.Halt):
            session._wait_for_feedback(1383, 1384, .100)

    def test_wait_and_resume_both_directions(self):
        for sign in (-1, 1):
            session = self.session
            session.position = 2000
            self.assertTrue(session._wait_for_feedback(2000 + 5*sign, 2000 + 6*sign, 0))
            session.position += sign
            self.assertTrue(session._wait_for_feedback(2000 + 5*sign, 2000 + 6*sign, .015))
            session.position += 2*sign
            self.assertFalse(session._wait_for_feedback(2000 + 5*sign, 2000 + 6*sign, .045))
            self.assertIsNone(session.wait_started)

    def test_delayed_jaw_cannot_accumulate_five_counts(self):
        r = self.session
        r.position = 1516
        self.assertFalse(r._wait_for_feedback(1518, 1519, 0))
        self.assertTrue(r._wait_for_feedback(1519, 1520, .012))
        self.assertTrue(r._wait_for_feedback(1519, 1520, .060))
        r.position = 1518
        r.motor_busy = True
        self.assertTrue(r._wait_for_feedback(1519, 1520, .072))
        r.motor_busy = False
        self.assertFalse(r._wait_for_feedback(1519, 1520, .084))

    def test_two_count_increment_waits_before_exceeding_lead(self):
        r = self.session
        r.position = 1516
        self.assertTrue(r._wait_for_feedback(1518, 1520, 0))
        with self.assertRaises(control.Halt):
            r._wait_for_feedback(1518, 1520, .100)

    def test_never_defer_a_limit_violation(self):
        self.session.position = 1378
        for previous, goal in ((1384, 1385), (1381, 1384)):
            with self.assertRaises(control.Halt):
                self.session._wait_for_feedback(previous, goal, 0)


class BusyGripper(unittest.TestCase):
    def test_last_two_physical_increments(self):
        arm = so101.reference()
        r = control.MeasuredGripper(None, arm, TEST, control.capture(arm, TEST, simulation=False))
        r.motor_busy = True
        r.position = 1381
        self.assertTrue(r._wait_for_feedback(1385, 1386, 0))
        r.position = 1383
        self.assertTrue(r._wait_for_feedback(1386, 1387, .04))
        with self.assertRaises(control.Halt):
            r._wait_for_feedback(1386, 1387, .101)

    def test_rest_does_not_bypass_lag(self):
        arm = so101.reference()
        r = control.MeasuredGripper(None, arm, TEST, control.capture(arm, TEST, simulation=False))
        r.motor_busy = True
        r.position = 1381
        self.assertTrue(r._wait_for_feedback(1386, 1387, 0))
        r.motor_busy = False
        self.assertTrue(r._wait_for_feedback(1386, 1387, .02))
        r.position = 1382
        self.assertTrue(r._wait_for_feedback(1386, 1387, .03))
        r.position = 1384
        self.assertFalse(r._wait_for_feedback(1386, 1387, .06))
