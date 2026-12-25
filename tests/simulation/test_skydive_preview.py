"""Skydive Practice consumes simulated decisions and measured rollout samples."""

import base64
import json
import subprocess
import sys
import unittest

from sim.so101.planning.skydive import preview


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
        for frame in report["images"]:
            prefix = "data:image/jpeg;base64,"
            self.assertTrue(frame["image"].startswith(prefix))
            self.assertTrue(base64.b64decode(frame["image"][len(prefix):]).startswith(b"\xff\xd8"))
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
        self.assertEqual(hidden["posts"], [])
        self.assertIsNone(hidden["direct_obstruction"])
        self.assertEqual(len(hidden["joints"]), 6)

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
