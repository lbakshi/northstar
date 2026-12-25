"""Offline checks for the wrist-relative direction of a possible strand."""

import json
import unittest

from adapters.skydive.retreat_geometry import RetreatGeometry


CAPTURE = 1_700_000_000_000


def paired():
    counts = [2000] * 6
    return {"id": "so101-bench-01", "state": "Holding", "busy": [],
            "faults": [False] * 6, "capture": CAPTURE, "ms": CAPTURE - 2,
            "row": [counts.copy(), counts.copy()], "bounds": [[-24, 24]] * 6}


def pan(counts):
    return [counts, 0, 0, 0, 0, 0]


class RetreatGeometryTests(unittest.TestCase):
    def setUp(self):
        self.geometry = RetreatGeometry()
        self.box = [30, 350, 100, 550]

    def test_retreat_and_opposite_approach_are_distinct(self):
        back = self.geometry.assess(paired(), pan(-16), self.box)
        toward = self.geometry.assess(paired(), pan(16), self.box)
        self.assertFalse(back["approaches"])
        self.assertGreater(back["away_mm"], 0)
        self.assertEqual(back["clearance"], "unknown")
        self.assertTrue(toward["approaches"])
        self.assertEqual(toward["clearance"], "unknown")
        json.dumps(back, allow_nan=False)

    def test_entire_distal_tool_including_both_jaws_and_camera_is_checked(self):
        names = {self.geometry.model.body(self.geometry.model.geom_bodyid[i]).name
                 for i in self.geometry.moving}
        self.assertEqual(names, {"gripper", "moving_jaw_so101_v1"})
        self.assertIn("camera-housing",
                      {self.geometry.model.geom(i).name for i in self.geometry.moving})

    def test_another_image_sector_can_reverse_the_direction(self):
        right = [700, 700, 800, 800]
        left_result = self.geometry.assess(paired(), pan(-16), right)
        right_result = self.geometry.assess(paired(), pan(16), right)
        self.assertFalse(left_result["approaches"])
        self.assertGreater(left_result["away_mm"], 0)
        self.assertTrue(right_result["approaches"])

    def test_bad_box_or_unstable_feedback_cannot_support_retreat(self):
        for bad_box in ([0, 20, 0, 80], [0, 0, 1001, 100],
                        [40, 40, True, 80], [0, 0, 100]):
            with self.subTest(box=bad_box):
                self.assertTrue(self.geometry.assess(paired(), pan(-16), bad_box)["approaches"])
        stale = paired()
        stale["ms"] -= 30
        self.assertTrue(self.geometry.assess(stale, pan(-16), self.box)["approaches"])
        displaced = paired()
        displaced["row"][0][0] -= 9
        self.assertTrue(self.geometry.assess(displaced, pan(-16), self.box)["approaches"])

    def test_jaw_command_and_travel_bound_are_vetoed(self):
        self.assertTrue(self.geometry.assess(paired(), [0] * 5 + [8], self.box)["approaches"])
        limited = paired()
        limited["bounds"][0] = [0, 8]
        self.assertTrue(self.geometry.assess(limited, pan(-16), self.box)["approaches"])
        self.assertTrue(self.geometry.assess(paired(), pan(-25), self.box)["approaches"])


if __name__ == "__main__":
    unittest.main()
