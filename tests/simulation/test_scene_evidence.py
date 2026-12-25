"""Synthetic local support checks; no saved camera images or live arm."""

import unittest

from adapters.skydive.scene_evidence import evidence


class ProjectedView:
    def project(self, xyz_mm):
        x, y, z = xyz_mm
        if x < 0:
            return None
        return 80 + x, 60 + y, z


def row(x, y, z=400, color=(120, 120, 120)):
    return [x, y, z, *color, 1000]


class SceneEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.view = ProjectedView()

    def test_four_local_coplanar_points_support_patch_and_neutral_group(self):
        rows = [row(0, 0), row(12, 0), row(0, 12), row(12, 12)]
        result = evidence(self.view, rows)
        self.assertTrue(result["patches"])
        self.assertTrue(all(set(patch) <= set(range(4)) for patch in result["patches"]))
        self.assertEqual(result["objects"], [{"kind": "neutral", "indices": [0, 1, 2, 3]}])

    def test_three_points_or_unsupported_fourth_make_no_patch(self):
        triangle = [row(0, 0), row(12, 0), row(0, 12)]
        self.assertEqual(evidence(self.view, triangle)["patches"], [])
        # Fourth image neighbor lies well away from the first three in depth.
        self.assertEqual(evidence(self.view, triangle + [row(12, 12, 440)])["patches"], [])
        # A nearby fourth observation must also support the same plane.
        self.assertEqual(evidence(self.view, triangle + [row(12, 12, 420)])["patches"], [])

    def test_gaps_and_outside_points_do_not_bridge(self):
        rows = [row(0, 0), row(12, 0), row(0, 12), row(12, 12),
                row(100, 0), row(112, 0), row(100, 12), row(112, 12),
                row(-12, 0)]
        result = evidence(self.view, rows)
        self.assertTrue(result["patches"])
        self.assertTrue(all(set(patch) <= set(range(4)) or
                            set(patch) <= set(range(4, 8)) for patch in result["patches"]))
        self.assertTrue(all(8 not in group["indices"] for group in result["objects"]))

    def test_appearance_and_input_limit(self):
        red = [row(x, y, color=(220, 20, 20)) for x, y in ((0, 0), (12, 0), (0, 12), (12, 12))]
        blue = [row(x, y, color=(20, 20, 220)) for x, y in ((24, 0), (36, 0), (24, 12), (36, 12))]
        result = evidence(self.view, red + blue)
        self.assertEqual([set(group["indices"]) for group in result["objects"]],
                         [set(range(4)), set(range(4, 8))])
        self.assertEqual([group["kind"] for group in result["objects"]], ["red", "blue"])
        rows = [row(-1, 0)] * 160 + red
        self.assertEqual(evidence(self.view, rows), {"patches": [], "objects": []})


if __name__ == "__main__":
    unittest.main()
