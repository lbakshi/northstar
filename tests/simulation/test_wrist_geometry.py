"""Offline contract checks for nominal wrist stereo; no physical captures."""

from io import BytesIO
import unittest

import numpy as np
from PIL import Image

from adapters.skydive.wrist_geometry import HEIGHT, WIDTH, View, WristGeometry, _features, triangulate_pair
from sim.so101.twin.profile import PROFILE


class WristGeometryTest(unittest.TestCase):
    def test_rgb_weighting_matches_browser_without_uint8_overflow(self):
        rgb = np.random.default_rng(2).integers(0, 256, (HEIGHT, WIDTH, 3), np.uint8)
        view = View(1, np.zeros(3), np.eye(3), rgb, np.zeros(6))
        pixels, patches, _ = _features(view)
        self.assertTrue(len(pixels))
        x, y = map(int, pixels[0])
        expected = np.array([(3*int(r)+6*int(g)+int(b)+5)//10
                             for r,g,b in rgb[y-2:y+3,x-2:x+3].reshape(-1,3)])
        np.testing.assert_allclose(patches[0], expected - expected.mean())

    def test_measured_pair_and_visibility(self):
        image = Image.fromarray(np.zeros((120, 160, 3), np.uint8))
        stream = BytesIO()
        image.save(stream, "JPEG")
        sample = {"id": PROFILE["arm_id"], "capture": 0, "ms": 0,
                  "row": [PROFILE["recorded_rest_counts"]], "jpeg": stream.getvalue()}
        view = WristGeometry().view(sample)
        self.assertEqual(view.capture, 0)
        self.assertEqual(view.rgb.shape, (HEIGHT, WIDTH, 3))
        self.assertEqual(view.rgb.dtype, np.uint8)
        target = view.eye + 400 * view.axes[:, 2]
        self.assertAlmostEqual(view.project(target)[0], 79.5)
        self.assertAlmostEqual(view.project(target)[1], 59.5)
        self.assertAlmostEqual(view.project(target)[2], 400)
        self.assertIsNone(view.project(view.eye - 100 * view.axes[:, 2]))
        with self.assertRaises(ValueError):
            WristGeometry().view({**sample, "ms": 300})
        with self.assertRaises(ValueError):
            WristGeometry().view({**sample, "id": "wrong-arm"})

    def test_stationary_and_weak_parallax_add_nothing(self):
        rgb = np.random.default_rng(7).integers(0, 255, (HEIGHT, WIDTH, 3), np.uint8)
        axes = np.eye(3)
        one = View(0, np.zeros(3), axes, rgb, np.zeros(6))
        stationary = View(1000, np.zeros(3), axes, rgb, np.zeros(6))
        small = View(1000, np.array([11.9, 0., 0.]), axes, rgb, np.zeros(6))
        self.assertEqual(triangulate_pair(one, stationary), [])
        self.assertEqual(triangulate_pair(one, small), [])

    def test_textured_plane_has_distributed_supported_points(self):
        # A 30 mm lateral move at 400 mm depth translates by about 12 px.
        rng = np.random.default_rng(77)
        gray = rng.integers(0, 255, (HEIGHT, WIDTH), np.uint8)
        rgb = np.repeat(gray[:, :, None], 3, axis=2)
        shifted = np.zeros_like(rgb)
        shifted[:, :-12] = rgb[:, 12:]
        axes = np.eye(3)
        one = View(0, np.zeros(3), axes, rgb, np.zeros(6))
        two = View(1000, np.array([30., 0., 0.]), axes, shifted, np.zeros(6))
        points = triangulate_pair(one, two)
        self.assertGreaterEqual(len(points), 8)
        for xyz, color in points:
            self.assertEqual(len(color), 3)
            self.assertAlmostEqual(xyz[2], 400, delta=40)
            self.assertIsNotNone(one.project(xyz))
            self.assertIsNotNone(two.project(xyz))


if __name__ == "__main__":
    unittest.main()
