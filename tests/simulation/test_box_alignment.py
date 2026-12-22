"""Synthetic feedback must improve before more simulated wrist commands."""

from unittest import TestCase
from unittest.mock import patch

from sim.so101 import box_alignment as box


class AlignmentTests(TestCase):
    def test_corrects_both_directions_from_new_projection(self):
        for target in (-3.1, 3.1):
            result = box.rehearse(target)
            self.assertEqual(result["result"], "aligned-in-image")
            self.assertTrue(result["simulation"])
            self.assertFalse(result["motion_permitted"])
            views = result["observations"]
            self.assertEqual(len(views), 3)
            self.assertEqual(len(result["steps"]), 2)
            for a, b in zip(views, views[1:]):
                self.assertLess(a["captured_ms"], b["captured_ms"])
                self.assertGreater(abs(a["angle_error_deg"]), abs(b["angle_error_deg"]))
            self.assertLessEqual(abs(views[-1]["angle_error_deg"]), .25)
            self.assertAlmostEqual(result["steps"][1]["delta_deg"], views[1]["angle_error_deg"])
            for step in result["steps"]:
                self.assertEqual(step["release"], "verified-off")
                self.assertEqual(step["reason"], "settled")

    def test_no_automatic_closure_or_reach_when_alignment_is_impossible(self):
        for angle, offset, reason in ((0, 0, "aligned-in-image"), (1.5, 5, "needs-repositioning"),
                                      (.6, 0, "outside-step-range"), (8, 0, "outside-step-range")):
            result = box.rehearse(angle, shift_px=offset)
            self.assertEqual(result["result"], reason)
            self.assertFalse(result["steps"])

    def test_wrong_sign_controller_failure_and_repeat_view_each_stop_the_loop(self):
        wrong = box.rehearse(direction=-1)
        self.assertEqual(wrong["result"], "no-improvement")
        blocked = box.rehearse(deadband_counts=80)
        self.assertEqual(blocked["result"], "controller-stopped")
        project = box._frame
        with patch.object(box, "_frame", side_effect=lambda *args: dict(project(*args), captured_ms=0)):
            stale = box.rehearse()
        self.assertEqual(stale["result"], "stale-view")
        for run in (wrong, blocked, stale):
            self.assertEqual(len(run["steps"]), 1)
