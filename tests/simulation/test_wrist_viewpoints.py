"""Evaluate proposed observations in an independent, unpadded SO-101 simulation."""
from base64 import b64encode
from dataclasses import replace
import json
import unittest
from unittest.mock import patch

import numpy as np

from sim.so101.planning import run_scene
from sim.so101.planning.bench import Bench, Post, at_start, execute, model_for
from sim.so101.planning.viewpoints import WristViewpoints
from sim.so101.planning.wrist import LENS, WRIST, capture, locate


def fixture(name, angles=None, at_ms=0):
    post = Post(*WRIST["layouts_xy_mm"][name], WRIST["post_radius_mm"], WRIST["post_height_mm"])
    arm = at_start(model_for([post]), WRIST["start_deg"] if angles is None else angles)
    arm.data.time = at_ms / 1000
    return arm


def support(frame, side=0, scale=1, conflict=False):
    # One projected patch per cell on the chosen side. No bench coordinates.
    xy = (np.indices((9, 12))[::-1].reshape(2, -1).T + .5) * (LENS.width, LENS.height) / (12, 9)
    xy = xy[(xy[:, 0]-LENS.cx)*side >= 0]
    patches = np.zeros((len(xy), 10), "<f4")
    patches[:, :2] = (xy - (LENS.cx, LENS.cy)) / (LENS.fx, LENS.fy)
    patches[:, 2] = 1
    patches[:, :3] *= scale
    return dict(simulation=True, motion_permitted=False, at_ms=frame.at_ms,
                camera_id=LENS.camera_id, calibration=LENS.calibration, vehicle_id=LENS.vehicle_id,
                units="initial_baseline", frame="first_camera_right_down_forward",
                pose=np.eye(3, 4).tolist(), pending_change=conflict, disputed=conflict, stale=False,
                patch_count=len(xy), patches_b64=b64encode(patches.tobytes()).decode("ascii"))


class WristViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        arm = fixture("wrist")
        cls.frame = capture(arm.model, arm.data)
        cls.start = np.degrees(arm.data.qpos).tolist()
        cls.exposures = []
        cls.stopped = run_scene("wrist-occluded", on_frame=cls.exposures.append)

    def verify_view(self, arm, proposal):
        self.assertFalse(proposal["motion_permitted"])
        self.assertEqual(proposal["route_deg"], [proposal["measured_deg"], proposal["viewpoint_deg"]])
        self.assertEqual(proposal["viewpoint_deg"][-1], proposal["measured_deg"][-1])
        json.dumps(proposal, allow_nan=False)
        before = proposal["at_ms"]
        report = execute(arm, proposal["route_deg"])
        self.assertEqual((report["reason"], report["contacts"]), ("reached", []))
        frame = capture(arm.model, arm.data)
        measured = np.degrees(arm.data.qpos).tolist()
        self.assertGreater(frame.at_ms, before)
        self.assertEqual(frame.at_ms, report["legs"][0]["at_ms"])
        np.testing.assert_allclose(measured, proposal["viewpoint_deg"], atol=.25)
        return frame, measured

    def test_partial_cap_gets_an_independent_view_without_resuming_task(self):
        self.assertEqual(self.stopped["reason"], "need_observation")
        self.assertEqual(len(self.stopped["execution"]["legs"]), 1)
        policy = WristViewpoints(budget=3)
        for frame, view in zip(self.exposures, self.stopped["views"], strict=True):
            proposal = policy.observe(frame, view["measured_deg"], view["at_ms"])
        self.assertEqual(proposal["reason"], "reveal_marker")
        with self.assertRaises(ValueError):
            locate(frame, view["measured_deg"], view["at_ms"])
        self.assertNotEqual(proposal["viewpoint_deg"], WRIST["goal_deg"])
        arm = fixture("wrist-occluded", view["measured_deg"], view["at_ms"])
        fresh, q = self.verify_view(arm, proposal)
        post = locate(fresh, q, fresh.at_ms)
        np.testing.assert_allclose([post.x_mm, post.y_mm], WRIST["layouts_xy_mm"]["wrist-occluded"], atol=.5)
        checked = policy.observe(fresh, q, fresh.at_ms)
        self.assertEqual((checked["reason"], checked["viewpoint_deg"]), ("view_checked", None))
        self.assertEqual(checked["observations"], 3)

    def test_relative_gaps_change_the_choice_but_their_scale_does_not(self):
        def suggest(**options):
            return WristViewpoints().observe(self.frame, self.start, 0, support(self.frame, **options))
        left, right = suggest(side=-1), suggest(side=1)
        self.assertEqual(left["reason"], "missing_surface")
        self.assertNotEqual(left["viewpoint_deg"], right["viewpoint_deg"])
        self.assertEqual(suggest(side=1, scale=1024), right)
        self.assertEqual(suggest()["reason"], "view_checked")
        check = suggest(conflict=True)
        self.assertEqual(check["reason"], "check_disagreement")
        for view in (left, right, check):
            fresh, q = self.verify_view(fixture("wrist"), view)
            locate(fresh, q, fresh.at_ms)

    def test_unknown_or_shifted_obstacles_cannot_authorize_an_observation(self):
        hidden = fixture("wrist-hidden")
        missing = capture(hidden.model, hidden.data)
        partial = self.exposures[-1]
        for frame, q in [(missing, self.start), (partial, self.stopped["views"][-1]["measured_deg"])]:
            with patch("sim.so101.planning.viewpoints.plan") as planner:
                result = WristViewpoints().observe(frame, q, frame.at_ms, support(frame))
                self.assertEqual(result["reason"], "need_observation")
                self.assertIsNone(result["viewpoint_deg"])
                self.assertIsNone(result["uncertainty_mm"])
                planner.assert_not_called()
        policy = WristViewpoints()
        policy.observe(self.frame, self.start, 0)
        moved = fixture("wrist-clear", at_ms=200)
        frame = capture(moved.model, moved.data)
        changed = policy.observe(frame, self.start, 200, support(frame, conflict=True))
        self.assertEqual((changed["reason"], changed["route_deg"]), ("scene_changed", []))
        # The observed part of this cap is 8 mm away from the stored estimate.
        # Even a strong relative surface snapshot cannot make the prior safe.
        other = WristViewpoints()
        other.observe(self.frame, self.start, 0)
        q = self.stopped["views"][-1]["measured_deg"]
        uncertain = other.observe(partial, q, partial.at_ms, support(partial))
        self.assertEqual((uncertain["reason"], uncertain["viewpoint_deg"]), ("need_observation", None))

    def test_repeat_and_persistent_conflict_do_not_extend_a_budget(self):
        policy = WristViewpoints(budget=3)
        policy.observe(self.frame, self.start, 0)
        repeated = policy.observe(replace(self.frame, at_ms=200), self.start, 200)
        self.assertEqual(repeated["reason"], "missing_surface")
        frame = replace(self.frame, at_ms=400)
        stop = policy.observe(frame, self.start, 400, support(frame, conflict=True))
        self.assertEqual((stop["reason"], stop["observations"], stop["budget"]), ("budget_exhausted", 3, 3))
        self.assertEqual(stop["route_deg"], [])
        with self.assertRaises(ValueError):
            policy.observe(replace(frame, at_ms=600), self.start, 600)

    def test_obstruction_and_failed_dynamic_preflight_never_offer_a_route(self):
        with patch.object(Bench, "clear", return_value=False):
            blocked = WristViewpoints().observe(self.frame, self.start, 0)
        self.assertEqual((blocked["reason"], blocked["viewpoint_deg"]), ("clearance_unresolved", None))
        with patch("sim.so101.planning.viewpoints.plan", return_value={"reason": "preflight_failed"}) as plan:
            stopped = WristViewpoints().observe(self.frame, self.start, 0)
        self.assertEqual((stopped["reason"], stopped["route_deg"]), ("no_checked_view", []))
        self.assertGreater(plan.call_count, 0)
        self.assertLessEqual(plan.call_count, 6)
        for call in plan.call_args_list:
            self.assertEqual(call.kwargs["max_nodes"], 0)
            observed = call.args[2][0]
            self.assertEqual(observed.radius_mm, WRIST["post_radius_mm"] + WRIST["uncertainty_mm"])
