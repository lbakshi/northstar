"""Input and result contract for the simulation-only wrist viewpoint policy."""
from dataclasses import replace
import json
import unittest

from sim.so101.planning.bench import Post, at_start, model_for
from sim.so101.planning.viewpoints import WristViewpoints
from sim.so101.planning.wrist import LENS, WRIST, capture


class WristViewpointContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        x, y = WRIST["layouts_xy_mm"]["wrist"]
        post = Post(x, y, WRIST["post_radius_mm"], WRIST["post_height_mm"])
        arm = at_start(model_for([post]), WRIST["start_deg"])
        cls.frame = capture(arm.model, arm.data)
        cls.measured = list(WRIST["start_deg"])

    @classmethod
    def surface(cls):
        return dict(simulation=True, motion_permitted=False,
                    vehicle_id=LENS.vehicle_id, camera_id=LENS.camera_id,
                    calibration=LENS.calibration, at_ms=cls.frame.at_ms,
                    epoch=0, origin=dict(vehicle_id=LENS.vehicle_id,
                                         camera_id=LENS.camera_id, at_ms=cls.frame.at_ms),
                    frame="first_camera_right_down_forward",
                    units="initial_baseline", pose=None, status="first_view",
                    reason="One image cannot establish surfaces", landmark_count=0,
                    pending_change=False, disputed=False, stale=False,
                    disputed_count=0, stale_count=0, patch_count=0,
                    patches_b64="")

    def observe(self, policy, *, frame=None, measured=None, at_ms=None, surface=None):
        return policy.observe(self.frame if frame is None else frame,
                              self.measured if measured is None else measured,
                              self.frame.at_ms if at_ms is None else at_ms,
                              surface=surface)

    def test_budget_requires_integer_between_one_and_forty(self):
        for budget in (True, False, 0, -1, 41, 1.0, "4", None):
            with self.subTest(budget=budget), self.assertRaises(ValueError):
                WristViewpoints(budget=budget)

    def test_single_image_budget_returns_json_safe_advisory_result(self):
        result = self.observe(WristViewpoints(budget=1))
        self.assertIsNone(result["viewpoint_deg"])
        self.assertEqual(result["route_deg"], [])
        self.assertEqual(result["observations"], 1)
        self.assertEqual(result["budget"], 1)
        self.assertEqual(result["measured_deg"], self.measured)
        self.assertEqual(result["at_ms"], self.frame.at_ms)
        self.assertEqual(result["vehicle_id"], LENS.vehicle_id)
        self.assertEqual(result["camera_id"], LENS.camera_id)
        self.assertEqual(result["calibration"], LENS.calibration)
        self.assertTrue(result["simulation"])
        self.assertFalse(result["motion_permitted"])
        self.assertIsInstance(result["reason"], str)
        json.dumps(result, allow_nan=False)

    def test_unpaired_or_non_synthetic_frame_does_not_use_allowance(self):
        policy = WristViewpoints(budget=1)
        invalid = (
            dict(frame=replace(self.frame, camera=replace(LENS, camera_id="other"))),
            dict(frame=replace(self.frame, camera=replace(LENS, fx=LENS.fx + 1))),
            dict(frame=replace(self.frame, time_source="capture")),
            dict(frame=replace(self.frame, at_ms=self.frame.at_ms + 1)),
            dict(at_ms=self.frame.at_ms + 1),
            dict(at_ms=True),
        )
        for case in invalid:
            with self.subTest(case=case), self.assertRaises(ValueError):
                self.observe(policy, **case)
        self.assertEqual(self.observe(policy)["observations"], 1)
        with self.assertRaises(ValueError):
            self.observe(policy)  # The same timestamp cannot count twice.

    def test_malformed_or_nonfinite_measured_pose_does_not_use_allowance(self):
        policy = WristViewpoints(budget=1)
        for measured in ([], self.measured[:-1], self.measured + [0],
                         "0,0,0,0,0,0", [True, *self.measured[1:]],
                         [float("nan"), *self.measured[1:]],
                         [float("inf"), *self.measured[1:]],
                         ["bad", *self.measured[1:]]):
            with self.subTest(measured=measured), self.assertRaises(ValueError):
                self.observe(policy, measured=measured)
        self.assertEqual(self.observe(policy)["observations"], 1)

    def test_surface_must_match_frame_identity_time_authority_and_units(self):
        policy = WristViewpoints(budget=1)
        valid = self.surface()
        changes = dict(vehicle_id="other", camera_id="other", calibration="other",
                       at_ms=self.frame.at_ms + 1, simulation=False,
                       motion_permitted=True, units="mm", frame="world")
        for field, value in changes.items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.observe(policy, surface=dict(valid, **{field: value}))
        self.assertEqual(self.observe(policy, surface=valid)["observations"], 1)


if __name__ == "__main__":
    unittest.main()
