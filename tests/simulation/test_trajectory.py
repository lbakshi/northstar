"""Trajectory evidence must cover movement without changing simulator results."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sim" / "so101"))
from practice import Arm  # noqa: E402
import trajectory  # noqa: E402


class TrajectoryTest(unittest.TestCase):
    def test_clean_move_preserves_reply_and_covers_settling(self):
        plain = Arm()
        measured = Arm()
        command = {"op": "move", "deg": {"shoulder_pan": 18, "shoulder_lift": -10}}
        expected = plain.command(command)
        actual, trace = trajectory.execute(measured, command)
        self.assertEqual(actual, expected)
        self.assertTrue(trace["verified"])
        self.assertEqual(trace["steps"], trace["phases"]["ramp"] + trace["phases"]["settling"])
        self.assertGreater(trace["phases"]["ramp"], 0)
        self.assertGreater(trace["phases"]["settling"], 0)
        self.assertEqual(trace["phases"]["endpoint"], 1)
        self.assertAlmostEqual(trace["end_time_s"], actual["time_s"], places=6)
        self.assertEqual(trace["last_sample_time_s"], trace["end_time_s"])
        self.assertLessEqual(trace["min_z_mm"], actual["tool_mm"][2] + 0.001)

    def test_transient_contact_is_retained_after_final_clear(self):
        arm = Arm()
        plain = Arm()
        blocked, _ = trajectory.execute(arm, {"op": "move", "deg": {"elbow_flex": 96}})
        self.assertEqual(blocked, plain.command({"op": "move", "deg": {"elbow_flex": 96}}))
        self.assertFalse(blocked["reached"])
        recovered, trace = trajectory.execute(arm, {"op": "move", "deg": {"elbow_flex": 0}})
        self.assertEqual(recovered, plain.command({"op": "move", "deg": {"elbow_flex": 0}}))
        self.assertEqual(recovered["contacts"], [])
        self.assertIn(["gripper", "shoulder"], trace["contacts"])
        self.assertTrue(trace["verified"])

    def test_rejection_and_reset_do_not_claim_motion(self):
        arm = Arm()
        rejected, trace = trajectory.execute(arm, {"op": "move", "deg": {"unknown": 5}})
        self.assertFalse(rejected["ok"])
        self.assertEqual(trace["steps"], 0)
        self.assertEqual(trace["end_time_s"], 0)
        reset, trace = trajectory.execute(arm, {"op": "reset"})
        self.assertTrue(reset["ok"])
        self.assertTrue(trace["verified"])
        self.assertEqual(trace["steps"], 0)
        self.assertEqual(trace["end_time_s"], 0)
        self.assertAlmostEqual(trace["min_z_mm"], reset["tool_mm"][2], delta=0.001)

    def test_warning_fails_trace_verification(self):
        arm = Arm()
        base = trajectory._warning_counts(arm.data)
        elevated = (base[0] + 1, *base[1:])
        with patch.object(trajectory, "_warning_counts", side_effect=[base, base, elevated, elevated]):
            reply, trace = trajectory.execute(arm, {"op": "observe"})
        self.assertTrue(reply["ok"])
        self.assertEqual(trace["warnings"], [0])
        self.assertFalse(trace["verified"])


if __name__ == "__main__":
    unittest.main()
