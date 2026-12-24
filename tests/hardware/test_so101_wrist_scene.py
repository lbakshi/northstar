import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from adapters.hardware import so101, so101_wrist_scene as scene
from sim.so101.serial_bus import Bus, _set_word


class WristTests(unittest.TestCase):
    def setUp(self):
        self.arm = so101.reference()
        self.state = scene.Scene(self.arm)
        self.bus = Bus(self.arm)

    def test_reference_and_jaw(self):
        counts = dict.fromkeys(so101.JOINTS, 2047)
        pose = self.state.model.pose(counts)
        self.assertAlmostEqual(pose["fixed_tip_mm"][2], 252.11, places=2)
        rot = np.array(pose["camera_to_base"])
        np.testing.assert_allclose(rot.T@rot, np.eye(3), atol=1e-10)
        self.assertAlmostEqual(np.linalg.det(rot), 1)
        pose2 = self.state.model.pose(dict(counts, gripper=1700))
        self.assertEqual(pose["eye_mm"], pose2["eye_mm"])
        self.assertNotEqual(pose["moving_tip_mm"], pose2["moving_tip_mm"])

    def test_two_bearings(self):
        p = dict(eye_mm=[0,0,0], camera_to_base=np.eye(3))
        q = dict(p, eye_mm=[50,0,0])
        a = scene.ray(p, *scene.CENTER)
        b = scene.ray(q, *(scene.CENTER-[scene.FOCAL/5, 0]))
        self.assertIsNone(scene.triangulate([a, a]))
        self.assertIsNone(scene.triangulate([a, scene.ray(q, *scene.CENTER)]))
        np.testing.assert_allclose(scene.triangulate([a, b]), [0,0,250], atol=1e-8)
        self.assertIsNone(scene.triangulate([a, scene.ray(q, 550, 300)]))
        self.assertIsNone(scene.triangulate([a, scene.ray(q, 230, 400)]))

    def test_projection_round_trip_and_behind(self):
        pose = self.state.model.pose(dict.fromkeys(so101.JOINTS, 2047))
        origin, direction = scene.ray(pose, 277, 430)
        p = scene.project(pose, origin + 100*direction)
        self.assertTrue(p["in_frame"])
        np.testing.assert_allclose(p["pixel"], [277, 430])
        self.assertIsNone(scene.project(pose, origin - 100*direction)["pixel"])
        with self.assertRaises(ValueError):
            scene.project(pose, [0, np.nan, 1])

    def test_live_corner_residuals(self):
        for reg in (42, 56):
            _set_word(self.bus.images[6], reg, 1600)
        def capture(args, **kwargs):
            Path(args[-1]).write_bytes(b"stub")
        with tempfile.TemporaryDirectory() as tmp, patch.object(scene.subprocess, "run", capture):
            f = self.state.observe(self.bus, Path(tmp)/"new.jpg")
            left = f["projection"]["fixed"]["pixel"]
            right = f["projection"]["moving"]["pixel"]
            np.testing.assert_allclose(left, [326.78, 406.02], atol=.01)
            np.testing.assert_allclose(right, [510.78, 398.43], atol=.01)
            result = self.state.check_jaws(1, left, [right[0]+12, right[1]-4])
            self.assertAlmostEqual(result["gap_error_px"], 12)
            self.assertFalse(result["motion_permitted"])
            self.assertFalse(result["calibrated"])
            with self.assertRaises(ValueError):
                self.state.check_jaws(0, left, right)
            with self.assertRaises(ValueError):
                self.state.check_jaws(1, left, [800, 200])
            self.assertTrue(all(p[4] == 2 for p in self.bus.packets))

    def test_new_frames_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp)/"test.jpg"
            with self.assertRaises(ValueError):
                self.state.mark(0, "stand", 10, 20)
            def capture(args, **kwargs):
                Path(args[-1]).write_bytes(b"stub")
            with patch.object(scene.subprocess, "run", capture):
                self.state.observe(self.bus, image)
                for x in (100, 105):
                    mark = self.state.mark(1, "stand", x, 220)
                    self.assertEqual(mark["views"], 1)
                self.state.observe(self.bus, Path(tmp)/"second.jpg")
                self.assertIsNone(self.state.mark(2, "stand", 105, 220)["estimated_xyz_mm"])
                with self.assertRaises(ValueError):
                    self.state.mark(1, "stand", 105, 220)
                with self.assertRaises(ValueError):
                    self.state.mark(2, "stand", -1, 220)
            self.assertTrue(all(p[4] == 2 for p in self.bus.packets))

    def test_drift_invalidates(self):
        def drift(*args, **kwargs):
            _set_word(self.bus.images[4], 56, 2048)
        with patch.object(scene.subprocess, "run", drift), self.assertRaises(ValueError):
            self.state.observe(self.bus, Path("unused"))
        self.assertIsNone(self.state.frame)
