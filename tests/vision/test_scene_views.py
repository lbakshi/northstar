"""Virtual camera geometry for optional observation sources."""
from dataclasses import replace
import unittest

import cv2 as cv
import numpy as np

from interfaces.observations.camera import Camera
from sim.workspace.exploration_scene import LENS, LIMIT, Scene


class SceneViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = Scene(5)
        cls.image = cls.decode(cls.scene.jpeg(0, 0))
        cls.sift = cv.SIFT_create(nfeatures=1000)
        cls.keys, cls.descriptors = cls.sift.detectAndCompute(cls.image, None)

    @staticmethod
    def decode(data):
        return cv.imdecode(np.frombuffer(data, np.uint8), cv.IMREAD_COLOR)

    def matches(self, data):
        keys, descriptors = self.sift.detectAndCompute(self.decode(data), None)
        pairs = cv.BFMatcher().knnMatch(self.descriptors, descriptors, k=2)
        return np.array([(self.keys[m.queryIdx].pt, keys[m.trainIdx].pt)
                         for m, n in pairs if m.distance < .7*n.distance])

    def test_default_pinhole_keeps_legacy_bytes_and_travel_limits(self):
        for x, y in ((0, 0), (.5, -.5), (LIMIT, LIMIT)):
            with self.subTest(x=x, y=y):
                self.assertEqual(self.scene.view(LENS, (x, y, 0)), self.scene.jpeg(x, y))
        with self.assertRaisesRegex(ValueError, "outside the virtual survey"):
            self.scene.jpeg(LIMIT + .5, 0)
        self.assertEqual(self.decode(self.scene.view(LENS, (LIMIT+.5, 0, 0))).shape,
                         (LENS.height, LENS.width, 3))

    def test_translation_and_rotation_move_matched_features_as_expected(self):
        for xyz, angles, axis, minimum in [
            ((.5, 0, 0), (0, 0, 0), 0, 45),
            ((0, .5, 0), (0, 0, 0), 1, 45),
            ((0, 0, 0), (8, 0, 0), 0, 75),
            ((0, 0, 0), (0, 8, 0), 1, 75),
        ]:
            with self.subTest(xyz=xyz, angles=angles):
                correspondences = self.matches(self.scene.view(LENS, xyz, *angles))
                self.assertGreater(len(correspondences), 200)
                movement = np.median(correspondences[:, 1] - correspondences[:, 0], axis=0)
                self.assertLess(movement[axis], -minimum)
                self.assertLess(abs(movement[1-axis]), 10)

    def test_different_lenses_change_image_size_and_project_consistently(self):
        for lens in (
            Camera("drone-1", "fpv", "narrow", 640, 480, 520, 520, 320, 240),
            Camera("fixed-2", "room", "wide", 800, 600, 320, 320, 400, 300),
        ):
            with self.subTest(camera=lens.camera_id):
                image = self.scene.view(lens, (0, 0, 0))
                self.assertEqual(self.decode(image).shape[:2], (lens.height, lens.width))
                matches = self.matches(image)
                self.assertGreater(len(matches), 100)
                original = matches[:, 0]
                expected = np.column_stack((lens.cx + lens.fx*(original[:, 0]-LENS.cx)/LENS.fx,
                                            lens.cy + lens.fy*(original[:, 1]-LENS.cy)/LENS.fy))
                self.assertLess(np.median(np.linalg.norm(matches[:, 1]-expected, axis=1)), 1.5)

    def test_fixed_and_moving_camera_views_are_repeatable(self):
        camera = Camera("room-1", "corner", "angled", 800, 600, 650, 650, 400, 300)
        first = self.scene.view(camera, (1.0, -.7, .3), yaw_deg=10, pitch_deg=-8, roll_deg=5)
        self.assertEqual(first, self.scene.view(camera, (1.0, -.7, .3), 10, -8, 5))
        self.assertNotEqual(first, self.scene.view(camera, (1.5, -.7, .3), 10, -8, 5))
        self.assertNotEqual(first, self.scene.view(camera, (1.0, -.7, .3), 12, -8, 5))
        self.assertNotEqual(first, self.scene.view(camera, (1.0, -.7, .3), 10, -8, -5))
        self.assertEqual(first, self.scene.view(replace(camera, vehicle_id="scout-3"),
                                                (1.0, -.7, .3), 10, -8, 5))
        self.assertGreater(len(self.matches(first)), 100)

    def test_wide_rotated_lens_cannot_show_surfaces_behind_camera(self):
        wide = Camera("scout-1", "wide", "wide", 800, 600, 150, 150, 400, 300)
        image = self.decode(self.scene.view(wide, (0, 0, 0), yaw_deg=30))
        # At this FOV, far-right rays point backward. They remain the backdrop.
        np.testing.assert_allclose(image[260:340, 730:790].mean(axis=(0, 1)),
                                   (24, 32, 39), atol=2)
        self.assertGreater(float(image[:, :500].std()), 10)

    def test_shifted_panel_is_an_independent_scene(self):
        original = self.scene.jpeg(0, 0)
        variant = self.scene.shifted(1.2, -.3)
        again = self.scene.shifted(1.2, -.3)
        self.assertIsNot(variant, self.scene)
        self.assertEqual(self.scene.jpeg(0, 0), original)
        self.assertNotEqual(variant.jpeg(0, 0), original)
        self.assertEqual(variant.jpeg(0, 0), again.jpeg(0, 0))
        target = min(self.scene._surfaces[1:],
                     key=lambda surface: (surface.x / surface.z)**2 +
                     (surface.y / surface.z)**2)
        changed = [index for index, (before, after) in enumerate(
            zip(self.scene._surfaces, variant._surfaces, strict=True)) if before is not after]
        self.assertEqual(len(changed), 1)
        before = self.scene._surfaces[changed[0]]
        after = variant._surfaces[changed[0]]
        self.assertIs(before, target)
        self.assertIs(after.image, before.image)
        self.assertEqual((after.x, after.y, after.z), (before.x + 1.2, before.y - .3, before.z))

    def test_shifted_scene_scoring_uses_current_surfaces(self):
        target = min(self.scene._surfaces[1:],
                     key=lambda surface: (surface.x / surface.z)**2 +
                     (surface.y / surface.z)**2)
        variant = self.scene.shifted(1.2, -.3)
        old_center = [[target.x, target.y, target.z]]
        new_center = [[target.x + 1.2, target.y - .3, target.z]]
        self.assertAlmostEqual(float(self.scene.distance(old_center)[0]), 0)
        self.assertGreater(float(self.scene.distance(new_center)[0]), .2)
        self.assertAlmostEqual(float(variant.distance(new_center)[0]), 0)
        self.assertGreater(float(variant.distance(old_center)[0]), .2)
        for bad in ((float('nan'), 0), (0, float('inf')), (True, 0)):
            with self.subTest(delta=bad), self.assertRaises(ValueError):
                self.scene.shifted(*bad)

    def test_invalid_pose_and_unsupported_distortion(self):
        with self.assertRaisesRegex(ValueError, "undistorted"):
            self.scene.view(replace(LENS, distortion=(.1, 0, 0, 0, 0)), (0, 0, 0))
        for pose in ((float("nan"), 0, 0), (5, 0, 0), (0, 0), (True, 0, 0)):
            with self.subTest(pose=pose), self.assertRaises(ValueError):
                self.scene.view(LENS, pose)
        for angle in (float("inf"), 31):
            with self.subTest(angle=angle), self.assertRaises(ValueError):
                self.scene.view(LENS, (0, 0, 0), yaw_deg=angle)
