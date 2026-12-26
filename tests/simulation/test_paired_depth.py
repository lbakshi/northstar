"""Known-pose image stereo in Practice, with no scene geometry in the estimator."""

from io import BytesIO
import unittest

import numpy as np
from PIL import Image

from sim.so101.planning.bench import at_start, model_for
from sim.so101.planning.paired_depth import triangulate
from sim.so101.planning.wrist import LENS, optics


FIRST = [-28, 0, 0, 0, 0, 0]
SECOND = [-32, 0, 0, 0, 0, 0]


def pose(angles):
    return optics(at_start(model_for([]), angles).data)


def textured_view(angles, depth, *, seed=43, repeat=False):
    """Test renderer: a random printed plane at a selected first-camera depth."""
    home, base = pose(FIRST)
    eye, axes = pose(angles)
    rows, cols = np.indices((LENS.height, LENS.width))
    rays = np.stack(((cols-LENS.cx)/LENS.fx,
                     (rows-LENS.cy)/LENS.fy, np.ones_like(cols)), axis=-1) @ axes.T
    forward = base[:, 2]
    distance = (depth - (eye-home) @ forward) / (rays @ forward)
    hit = eye + distance[..., None] * rays
    local = (hit-home) @ base
    rng = np.random.default_rng(seed)
    ink = rng.integers(20, 235, (8, 8) if repeat else (1024, 1024), dtype=np.uint8)
    # The printed cells remain fixed in world space as the wrist moves.
    xy = np.floor(local[..., :2] / 1.3).astype(int) + 512
    rgb = ink[xy[..., 0] % len(ink), xy[..., 1] % len(ink)]
    stream = BytesIO()
    Image.fromarray(rgb).save(stream, "JPEG", quality=94)
    return stream.getvalue()


def view(angles, jpeg, capture):
    return dict(id=LENS.vehicle_id, capture=capture, simulation=True,
                motion_permitted=False, jpeg=jpeg, measured_deg=angles)


class PairedDepthTest(unittest.TestCase):
    def test_variable_depths_are_metric_in_first_camera(self):
        eye, axes = pose(FIRST)
        for depth in (180, 230, 320):
            with self.subTest(depth=depth):
                a = view(FIRST, textured_view(FIRST, depth), 0)
                b = view(SECOND, textured_view(SECOND, depth), 550)
                points = triangulate(a, b)
                camera_z = ((points-eye) @ axes)[:, 2]
                self.assertGreaterEqual(len(points), 8)
                self.assertLess(abs(np.median(camera_z)-depth), 10)
                self.assertGreaterEqual(np.mean(np.abs(camera_z-depth) < 10), .8)

    def test_weak_mismatched_stale_and_cancelled_pairs_are_empty(self):
        a = view(FIRST, textured_view(FIRST, 230), 0)
        b = view(SECOND, textured_view(SECOND, 230), 550)
        self.assertEqual(triangulate(a, dict(b, id="other")).shape, (0, 3))
        self.assertEqual(triangulate(a, dict(b, capture=16000)).shape, (0, 3))
        self.assertEqual(triangulate(a, dict(b, simulation=False)).shape, (0, 3))
        self.assertEqual(triangulate(a, dict(b, motion_permitted=True)).shape, (0, 3))
        self.assertEqual(triangulate(a, dict(b, jpeg=a["jpeg"])).shape, (0, 3))
        self.assertEqual(triangulate(a, dict(b, measured_deg=FIRST)).shape, (0, 3))
        self.assertEqual(triangulate(a, dict(b, capture=0)).shape, (0, 3))
        self.assertEqual(triangulate(a, b, cancelled=lambda: True).shape, (0, 3))
        flat = BytesIO()
        Image.new("L", (LENS.width, LENS.height), 128).save(flat, "JPEG")
        self.assertEqual(triangulate(dict(a, jpeg=flat.getvalue()), b).shape, (0, 3))

    def test_repeated_texture_is_ambiguous(self):
        # Camera rotation can hide the repetition along an epipolar line.
        for depth in (180, 230, 320):
            with self.subTest(depth=depth):
                a = view(FIRST, textured_view(FIRST, depth, repeat=True), 0)
                b = view(SECOND, textured_view(SECOND, depth, repeat=True), 550)
                self.assertEqual(triangulate(a, b).shape, (0, 3))


if __name__ == "__main__":
    unittest.main()
