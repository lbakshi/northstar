"""Ground-truth checks for the disconnected Practice tree fixture."""

import hashlib
import unittest

import numpy as np
from PIL import Image
from io import BytesIO

from sim.so101.planning.bench import PROFILE, at_start, model_for
from sim.so101.planning.tree_target import TreeTarget
from sim.so101.planning.wrist import LENS


class TreeTargetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.target = TreeTarget()
        cls.start = PROFILE["scenes"]["direct"]["start_deg"]
        cls.arm = at_start(model_for([]), cls.start)

    def test_reference_image_and_score_are_repeatable(self):
        jpeg, score = self.target.render(self.arm.model, self.arm.data)
        repeated, again = self.target.render(self.arm.model, self.arm.data)
        self.assertEqual(jpeg, repeated)
        self.assertEqual(score, again)
        self.assertEqual(hashlib.sha256(jpeg).hexdigest(),
                         "ee65bc2b0dcc9175ed4ed166de520f4ad47cd0e80f7c529d802dd03540283313")
        with Image.open(BytesIO(jpeg)) as image:
            self.assertEqual(image.size, (LENS.width, LENS.height))
        self.assertAlmostEqual(score["inside"], .7700220321039228)
        self.assertEqual(score["hidden"], 0)
        np.testing.assert_allclose(score["edges"], [-133, -73, 309, 278], atol=1e-9)

    def test_moved_measured_view_changes_projection_and_gap(self):
        moved = at_start(model_for([]), [self.start[0] + 2, *self.start[1:]])
        first_jpeg, first_score = self.target.render(self.arm.model, self.arm.data)
        moved_jpeg, moved_score = self.target.render(moved.model, moved.data)
        self.assertNotEqual(first_jpeg, moved_jpeg)
        self.assertLess(moved_score["inside"], first_score["inside"])
        self.assertAlmostEqual(moved_score["inside"], .5929497267446852)
        self.assertEqual(moved_score["hidden"], 0)
        self.assertLess(self.target.gap_mm(moved.model, moved.data),
                        self.target.gap_mm(self.arm.model, self.arm.data))

    def test_base_frame_signed_distances_and_whole_arm_bound(self):
        eye = self.target.reference_eye
        forward = self.target.reference_axes[:, 2]
        points = np.stack((eye, eye + forward * 230, eye + forward * 240))
        np.testing.assert_allclose(self.target.distance_mm(points), [230, 0, -10], atol=1e-10)
        with self.assertRaises(ValueError):
            self.target.distance_mm(np.zeros(3))
        physical = self.arm.model.geom_bodyid != 0
        centers = self.arm.data.geom_xpos[physical] * 1000
        conservative = self.target.distance_mm(centers) - self.arm.model.geom_rbound[physical] * 1000
        self.assertAlmostEqual(self.target.gap_mm(self.arm.model, self.arm.data),
                               float(conservative.min()))
        self.assertGreater(self.target.gap_mm(self.arm.model, self.arm.data),
                           PROFILE["clearance_mm"])


if __name__ == "__main__":
    unittest.main()
