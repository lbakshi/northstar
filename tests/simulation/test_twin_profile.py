"""The archived observations constrain the count frame, not absolute link angles."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

from sim.so101.practice import Arm
from sim.so101.twin.profile import (
    PROFILE, ZERO_DEG, audit_archive, bench_model, bounds_deg, estimate_pose,
    model_angles_deg, original_to_saved,
)


class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = bench_model()

    def test_original_wrap_and_signed_offsets(self):
        readings = [3712, 3699, 438, 936, 3582, 246]
        self.assertEqual(original_to_saved(readings).tolist(), [2126, 911, 3147, 2776, 1062, 1854])
        readings[-1] = 3826
        self.assertEqual(original_to_saved(readings)[-1], 1854 - 516)

    def test_provisional_zero_and_forward_kinematics(self):
        np.testing.assert_equal(model_angles_deg(self.model, [2047]*6), ZERO_DEG)
        q = PROFILE["pre_stop_scenarios"][0]["pre_stop_counts"]
        p = estimate_pose(self.model, q)
        self.assertEqual(p["saved_counts"], q)
        np.testing.assert_allclose(p["tool_mm"], [241.237, 100.059, 81.336], atol=.001)
        self.assertAlmostEqual(np.linalg.norm(p["tool_quat_wxyz"]), 1)
        self.assertEqual(p["contacts"], 0)
        # Converting the original frame once reaches the same pose.
        orig = [(c + v["homing_offset"] - 85) % 4096 for c, v in zip(q, PROFILE["saved"].values())]
        self.assertEqual(estimate_pose(self.model, orig, original=True)["tool_mm"], p["tool_mm"])

    def test_no_clipping_or_double_application(self):
        for bad in ([2047]*5, [0]*6, [2047]*5+[4096], [2047]*5+[-1],
                    [True]+[2047]*5, [2047.5]*6, [2047]*5+[2739]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                estimate_pose(self.model, bad)
        limits = bounds_deg(self.model)
        self.assertAlmostEqual(limits[0, 1], 101.25)  # saved limit narrower than model
        self.assertLess(limits[5, 1], 100)  # jaw model narrower than saved limit
        self.assertGreater(limits[5, 1], 99.9)
        for zero in ([0] * 5, [0] * 5 + [np.nan]):
            with self.assertRaisesRegex(ValueError, "midpoint"):
                model_angles_deg(self.model, [2047] * 6, zero)

    def test_cli_reports_simulation_and_rejects_invalid_poses(self):
        cmd = [sys.executable, "-B", "-m", "sim.so101.twin", "pose"]
        root = Path(__file__).resolve().parents[2]
        good = subprocess.run(cmd + ["2047"] * 6, text=True, cwd=root,
                              capture_output=True, check=True, timeout=30)
        report = json.loads(good.stdout)
        self.assertTrue(report["simulation"])
        self.assertEqual(report["profile_id"], PROFILE["version"])
        self.assertFalse(report["physical_alignment_verified"])
        self.assertEqual(report["pose"]["estimated_deg"], ZERO_DEG.tolist())
        profile = subprocess.run(cmd[:-1] + ["profile"], text=True, cwd=root,
                                 capture_output=True, check=True, timeout=30)
        details = json.loads(profile.stdout)
        self.assertEqual(details["profile_id"], details["profile"]["calibration"]["version"])
        bad = subprocess.run(cmd + ["0"] * 6, text=True, cwd=root, capture_output=True, timeout=30)
        self.assertEqual(bad.returncode, 2)
        self.assertIn("Outside the shared", bad.stderr)
        self.assertFalse(bad.stdout)

    def test_added_plane_is_private_and_preserves_mismatch(self):
        practice = Arm()
        with self.assertRaises(KeyError):
            practice.model.geom("bench")
        result = estimate_pose(self.model, [1778, 1971, 2609, 2735, 978, 2090])
        self.assertLess(result["tool_mm"][2], 0)
        self.assertGreater(result["contacts"], 0)

    def test_archive_audit_and_corrupt_records(self):
        with tempfile.TemporaryDirectory() as folder:
            d = Path(folder)
            saved = PROFILE["saved"]
            orig = {k: dict(v, homing_offset=85, range_min=0, range_max=4095)
                    for k, v in saved.items()}
            (d / "northstar.json").write_text(json.dumps(saved))
            (d / "original-calibration.json").write_text(json.dumps(orig))
            # Synthetic monotone sweep across all six wraps.
            start = np.array([861, 864, 939, 864, 110, 1322])
            end = np.array([3233, 3230, 3155, 3231, 3984, 2773])
            raw = (np.linspace(start, end, 5).round() + [v["homing_offset"] for v in saved.values()] - 85) % 4096
            trace = np.column_stack((np.arange(5), raw))
            path = d / "manual-travel.csv"
            np.savetxt(path, trace, delimiter=",")
            audit = audit_archive(d)
            self.assertEqual(audit["count_readings"], 30)
            self.assertEqual(audit["original_wraps"], [1]*6)
            self.assertEqual(audit["margins_counts"][4], [57, 57])
            for i, j, value in [(1, 0, 0), (2, 2, 2.5), (3, 1, np.nan), (0, 1, raw[0, 0]+1)]:
                changed = trace.copy()
                changed[i, j] = value
                np.savetxt(path, changed, delimiter=",")
                with self.assertRaises(ValueError):
                    audit_archive(d)
            (d / "northstar.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "differs"):
                audit_archive(d)
