"""Pixel geometry checks use numeric fixtures and never touch images or devices."""

import json
import subprocess
import sys
from unittest import TestCase

from interfaces.observations.so101_box import measure


BASE = dict(arm_id="so101-bench-01", captured_ms=12, size_px=[100, 100],
            tips_px=[[30, 50], [70, 50]],
            lid_px=[[40, 40], [60, 40], [60, 60], [40, 60]])


class BoxMeasurements(TestCase):
    def test_projected_alignment_and_bracketing(self):
        result = measure(BASE)
        self.assertEqual(result["angle_error_deg"], -90)
        self.assertEqual(result["center_error_px"], [0, 0])
        self.assertEqual(result["span_px"], 40)
        self.assertTrue(result["brackets_projection"])
        self.assertFalse(result["motion_permitted"])
        shifted = dict(BASE, tips_px=[[15, 35], [35, 35]])
        self.assertEqual(measure(shifted)["center_error_px"], [25, 15])
        self.assertFalse(measure(shifted)["brackets_projection"])

    def test_rotated_corners_and_opposite_tip_order(self):
        rotated = dict(BASE, lid_px=[[50, 25], [75, 50], [50, 75], [25, 50]])
        self.assertEqual(measure(rotated)["angle_error_deg"], -45)
        reversed_tips = dict(rotated, tips_px=list(reversed(BASE["tips_px"])))
        self.assertEqual(measure(reversed_tips)["angle_error_deg"], -45)

    def test_bad_identity_timestamp_shape_and_geometry(self):
        changes = (dict(arm_id="other"), dict(captured_ms=-1), dict(captured_ms=True),
                   dict(size_px=[100, 0]), dict(size_px=[10**500, 100]),
                   dict(tips_px=[[10**500, 50], [70, 50]]), dict(tips_px=[[0, 50], [70, 50]]),
                   dict(tips_px=[[30, 50], [30, 50]]), dict(lid_px=[[40, 40]] * 4),
                   dict(lid_px=[[40, 40], [60, 60], [60, 40], [40, 60]]),
                   dict(lid_px=[[40, 40], [60, 40], [60, 40.001], [40, 60]]),
                   dict(lid_px=[[40, 40], [60, 40], [60, 40.1], [40, 60]]),
                   dict(extra=True))
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                measure(BASE | change)

    def test_stdin_cli_rejects_duplicate_fields(self):
        cmd = [sys.executable, "-B", "-m", "interfaces.observations.so101_box"]
        good = subprocess.run(cmd, input=json.dumps(BASE), text=True, capture_output=True, check=True)
        self.assertFalse(json.loads(good.stdout)["motion_permitted"])
        bad = subprocess.run(cmd, input='{"arm_id":"a","arm_id":"b"}', text=True, capture_output=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("Duplicate", bad.stderr)
