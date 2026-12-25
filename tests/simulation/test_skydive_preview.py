"""Skydive Practice consumes simulated decisions and measured rollout samples."""

import base64
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from sim.so101.planning.skydive import SURFACE_PYTHON, preview


class SkydivePreviewTests(unittest.TestCase):
    def test_obstructed_route_has_measured_twin_samples(self):
        report = preview({"scene": "crossing"})
        self.assertEqual(report["reason"], "reached")
        self.assertTrue(report["simulation"])
        self.assertFalse(report["motion_permitted"])
        self.assertIn(("lower_arm", "post-0"), report["direct_obstruction"]["pairs"])
        self.assertGreater(len(report["route_deg"]), 2)
        self.assertGreater(report["search_samples"], 0)
        self.assertGreater(len(report["samples"]), 25)
        times = [frame["at_ms"] for frame in report["samples"]]
        self.assertEqual(times, sorted(set(times)))
        self.assertEqual(times[0], 0)
        self.assertEqual(times[-1], round(report["execution"]["time_s"]*1000))
        self.assertTrue(all(len(frame["measured_deg"]) == 6 and
                            len(frame["tool_mm"]) == 3 for frame in report["samples"]))
        self.assertEqual(report["samples"][-1]["phase"], "endpoint")
        self.assertEqual(report["images"], [])

    def test_wrist_frames_match_real_decision_times(self):
        report = preview({"scene": "wrist"})
        self.assertEqual(report["reason"], "reached")
        self.assertEqual([f["at_ms"] for f in report["images"]],
                         [view["at_ms"] for view in report["views"]])
        self.assertEqual(report["images"][0]["at_ms"], 0)
        self.assertGreater(len(report["samples"]), 10)
        self.assertEqual(report["samples"][-1]["at_ms"],
                         round(report["execution"]["time_s"]*1000))
        for frame, view in zip(report["images"], report["views"]):
            prefix = "data:image/jpeg;base64,"
            self.assertTrue(frame["image"].startswith(prefix))
            self.assertTrue(base64.b64decode(frame["image"][len(prefix):]).startswith(b"\xff\xd8"))
            self.assertEqual(frame["measured_deg"], view["measured_deg"])
            self.assertIsNone(frame["viewpoint_error"])
            decision = frame["viewpoint"]
            self.assertEqual(decision["at_ms"], frame["at_ms"])
            self.assertEqual(decision["measured_deg"], view["measured_deg"])
            self.assertTrue(decision["simulation"])
            self.assertFalse(decision["motion_permitted"])
            if frame["surface_error"] is None:
                surface = frame["surface"]
                self.assertEqual(surface["at_ms"], frame["at_ms"])
                self.assertEqual(surface["camera_id"], decision["camera_id"])
                self.assertEqual(surface["calibration"], decision["calibration"])
                self.assertEqual(surface["units"], "initial_baseline")
                self.assertFalse(surface["motion_permitted"])
            else:
                self.assertIsNone(frame["surface"])
        self.assertEqual([f["phase"] for f in report["samples"] if f["phase"] == "recheck"],
                         ["recheck"])

    def test_refusals_have_no_measured_motion(self):
        blocked = preview({"scene": "blocked"})
        self.assertEqual(blocked["reason"], "blocked_goal")
        self.assertFalse(blocked["samples"])
        self.assertIsNone(blocked["execution"])
        hidden = preview({"scene": "wrist-hidden"})
        self.assertEqual(hidden["reason"], "need_observation")
        self.assertFalse(hidden["samples"])
        self.assertEqual(len(hidden["images"]), 1)
        self.assertEqual(hidden["images"][0]["measured_deg"], hidden["views"][0]["measured_deg"])
        self.assertEqual(hidden["images"][0]["viewpoint"]["reason"], "need_observation")
        self.assertEqual(hidden["posts"], [])
        self.assertIsNone(hidden["direct_obstruction"])
        self.assertEqual(len(hidden["joints"]), 6)

    @unittest.skipUnless(SURFACE_PYTHON.is_file(), "Install the separate vision environment")
    def test_occluded_wrist_keeps_decision_times_and_advisory_route(self):
        report = preview({"scene": "wrist-occluded"})
        self.assertEqual(report["reason"], "need_observation")
        self.assertEqual([image["at_ms"] for image in report["images"]], [0, 602])
        self.assertEqual([image["viewpoint"]["reason"] for image in report["images"]],
                         ["missing_surface", "reveal_marker"])
        self.assertFalse(report["images"][1]["viewpoint"]["motion_permitted"])
        self.assertGreater(report["images"][1]["surface"]["patch_count"], 0)
        self.assertEqual(report["samples"][-1]["at_ms"], 602)
        self.assertEqual(report["samples"][-1]["phase"], "recheck")

    def test_missing_or_timed_out_surface_keeps_camera_and_route(self):
        for setting in ("missing", "timeout"):
            with self.subTest(setting=setting):
                if setting == "missing":
                    patched = patch("sim.so101.planning.skydive.SURFACE_PYTHON",
                                    Path("/nonexistent/vision/python"))
                else:
                    patched = patch("sim.so101.planning.skydive._read_snapshot",
                                    side_effect=TimeoutError())
                with patched:
                    report = preview({"scene": "wrist-hidden"})
                self.assertEqual(report["reason"], "need_observation")
                self.assertFalse(report["samples"])
                self.assertEqual(len(report["images"]), 1)
                self.assertIsNone(report["images"][0]["surface"])
                self.assertEqual(report["images"][0]["surface_error"],
                                 "Surface reconstruction unavailable")
                self.assertEqual(report["images"][0]["viewpoint"]["reason"],
                                 "need_observation")

    def test_unpaired_viewpoint_reply_cannot_be_shown(self):
        with patch("sim.so101.planning.viewpoints.WristViewpoints.observe",
                   return_value={"at_ms": 999, "simulation": True,
                                 "motion_permitted": False}):
            report = preview({"scene": "wrist-hidden"})
        self.assertEqual(report["reason"], "need_observation")
        self.assertIsNone(report["images"][0]["viewpoint"])
        self.assertEqual(report["images"][0]["viewpoint_error"],
                         "Viewpoint suggestion unavailable")

    def test_goal_counts_are_converted_without_clipping(self):
        counts = [2047, 2047, 2104, 2047, 2047, 1512]
        report = preview({"scene": "direct", "goal_counts": counts})
        self.assertEqual(report["reason"], "reached")
        self.assertAlmostEqual(report["goal_deg"][0], 0)
        self.assertEqual(report["start_deg"][0], -28)
        self.assertEqual(report["route_deg"][-1], tuple(report["goal_deg"]))
        for request in (
            {"scene": "wrist", "goal_counts": counts},
            {"scene": "direct", "goal_counts": None},
            {"scene": "direct", "goal_counts": [True]*6},
            {"scene": "direct", "goal_counts": counts[:-1]},
            {"scene": "direct", "goal_counts": [9000]*6},
            {"scene": "other"},
            {"scene": "direct", "action": "move"},
        ):
            with self.subTest(request=request), self.assertRaises(ValueError):
                preview(request)

    def test_one_json_cli_contract(self):
        command = [sys.executable, "-B", "-m", "sim.so101.planning.skydive"]
        for payload, code, key in (
            ('{"scene":"blocked"}', 0, "reason"),
            ('{"scene":"direct","goal_counts":[1]}', 2, "error"),
            ('{"scene":"direct","action":"move"}', 2, "error"),
            ('{"scene":"direct","goal_counts":null}', 2, "error"),
            ('{"scene":NaN}', 2, "error"),
        ):
            with self.subTest(payload=payload):
                process = subprocess.run(command, input=payload, text=True,
                                         capture_output=True, timeout=20)
                self.assertEqual(process.returncode, code, process.stderr)
                report = json.loads(process.stdout)
                self.assertIn(key, report)
                self.assertFalse(process.stderr)


if __name__ == "__main__":
    unittest.main()
