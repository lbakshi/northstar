"""Additional viewpoints must add evidence and obey any caller-supplied limit."""
from dataclasses import replace
import json
import unittest

import numpy as np

from coordination.astra.camera_review import Conflict
from coordination.astra.exploration import DEFAULT_BUDGET, MAX_IMAGES, Explorer
from coordination.astra.visual_map import Keyframe, _track
from interfaces.observations.camera import Camera, Exposure
from sim.workspace.camera_survey import challenge, PROFILE_PATH
from sim.workspace.exploration_scene import Scene


def keyframe(x, at_ms, xyz):
    pose = np.eye(3, 4)
    pose[0, 3] = -x
    rays = (xyz[:, :2] - [x, 0])/xyz[:, 2:]
    return Keyframe(rays*700, rays, None, 700, at_ms, ("slide", "camera"), pose,
                    dict(enumerate(range(len(xyz)))))


class CameraAngleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = json.loads(PROFILE_PATH.read_text())
        lens = Camera(**cls.profile["wrist"])
        cls.frame = Exposure(lens, 500, "synthetic", Scene(0).view(lens, (0, 0, 0)))

    def test_new_angle_checks_other_groups_and_reserves_stable_features(self):
        # The oldest group stays central. Only the second group's location
        # changes between runs. The same pixels must yield opposite steps.
        for sign, direction in [(-1, "left"), (1, "right")]:
            points = [[0, 0, 8]]*6 + [[4*sign, 0, 8]]*6 + [[0, 0, 9]]*20
            groups = [dict(target_ids=list(range(i, i+6)), center=[0, 0, 0], required=6)
                      for i in (0, 6)]
            state = dict(time_source="synthetic", motion_permitted=False, at_ms=500,
                         vehicle_id=self.frame.camera.vehicle_id, camera_id=self.frame.camera.camera_id,
                         points=points, pixels=[[0, 0, i] for i in range(len(points))],
                         landmark_ids=list(range(len(points))), status="mapped", epoch=0,
                         sector=None, pose=np.eye(3, 4).tolist(), pending_change=True,
                         review=dict(groups=groups, targets=points[:6], center=[0, 0, 0]))
            policy = Explorer(3, None)
            choice = policy.choose(self.frame, state)
            self.assertEqual((choice.direction, choice.predicted_groups), (direction, 2))
            self.assertEqual(choice.stable_matches, 20)
            self.assertEqual(choice.image_limit, DEFAULT_BUDGET)
            # A missing subsequent view never earns another image.
            miss = policy.choose(replace(self.frame, at_ms=750),
                                 dict(state, at_ms=750, status="unregistered"))
            self.assertEqual((miss.reason, miss.image_limit), ("recover_overlap", DEFAULT_BUDGET))

    def test_three_view_support_rejects_a_repeat_and_inconsistent_depth(self):
        xyz = np.array([[.2, 0, 8.]])
        issue = Conflict(keyframe(0, 0, xyz), {0: (10, xyz[0])})
        shifted = [(10, 0, xyz[0], 0.)]
        self.assertFalse(issue.third_view(keyframe(1, 250, xyz), shifted))
        self.assertFalse(issue.third_view(keyframe(1, 500, xyz), shifted))
        self.assertFalse(issue.third_view(keyframe(2, 750, xyz), [(10, 0, xyz[0]*2, 0.)]))
        self.assertEqual(issue.third_view(keyframe(2, 1000, xyz), shifted), shifted)
        self.assertEqual(len(issue.witnesses), 1)

    def test_moving_patch_does_not_define_camera_motion(self):
        rng = np.random.default_rng(7)
        xyz = rng.uniform([-3, -2, 6], [3, 2, 9], (200, 3))
        # Most features are on a small moving patch, the rest span the image.
        xyz[:120, :2] *= .08
        moved = xyz.copy()
        moved[:120, 0] += .55
        first = keyframe(0, 0, xyz)
        second = keyframe(1, 250, moved)
        pose, matches, _, rejected = _track(first, second, list(first.tracks.items()),
                                             {i: (p,) for i, p in enumerate(xyz)}, set())
        np.testing.assert_allclose(pose, second.pose, atol=.01)
        self.assertEqual(set(matches), set(range(120, 200)))
        self.assertEqual(len(rejected), 120)

    def test_late_progress_needs_a_new_record_and_an_unseen_destination(self):
        points = [[x/10, .2, 8] for x in range(1, 13)]
        state = dict(time_source="synthetic", motion_permitted=False, at_ms=500,
                     vehicle_id=self.frame.camera.vehicle_id, camera_id=self.frame.camera.camera_id,
                     points=points, pixels=[[0, 0, i] for i in range(len(points))],
                     status="mapped", epoch=0, sector=None, pose=np.eye(3, 4).tolist(),
                     pending_change=False, review={})
        for limit, blocked in [(DEFAULT_BUDGET+1, False), (MAX_IMAGES, False), (DEFAULT_BUDGET+1, True)]:
            policy = Explorer(3, None)
            policy.budget = limit
            policy.check_positions.add((1, 0))
            policy.visits[(1, 0)] = limit-1
            if blocked:
                policy.visits[(1, 0)] -= 3
                policy.visits.update([(-1, 0), (0, 1), (0, -1)])
            choice = policy.choose(self.frame, state)
            if blocked or limit == MAX_IMAGES:
                self.assertEqual(choice.reason, "budget_exhausted")
                self.assertEqual(choice.image_limit, limit)
                continue
            self.assertTrue(choice.continued_for_progress)
            self.assertNotEqual(choice.direction, "right")
            self.assertEqual(choice.image_limit, limit+1)
            # An unchanged map earns no further time, even with angles left.
            stopped = policy.choose(replace(self.frame, at_ms=750), dict(state, at_ms=750))
            self.assertEqual((stopped.reason, stopped.image_limit), ("budget_exhausted", limit+1))

    def test_automatic_rechecks_finish_with_no_change_to_an_explicit_budget(self):
        scene = Scene(254893749)
        limited, hard = challenge(scene, self.profile, "scene_change", DEFAULT_BUDGET)
        extended, auto = challenge(scene, self.profile, "scene_change")
        self.assertEqual(hard["reason"], "budget_exhausted")
        self.assertEqual(hard["observations"], DEFAULT_BUDGET)
        self.assertEqual(hard["image_limit"], DEFAULT_BUDGET)
        self.assertFalse(hard["automatic"])
        self.assertTrue(auto["automatic"])
        self.assertEqual(extended[0]["points"], [])
        self.assertEqual(limited[0]["image"], extended[0]["image"])
        self.assertEqual(auto["reason"], "coverage_reached")
        self.assertGreater(auto["observations"], DEFAULT_BUDGET)
        self.assertLessEqual(auto["observations"], auto["image_limit"])
        self.assertLessEqual(auto["image_limit"], MAX_IMAGES)
        self.assertEqual((auto["unresolved"], auto["cells_needed"], auto["core_needed"]), (0, 0, 0))
        earned = set()
        for previous, current in zip(extended, extended[1:]):
            if previous["survey"]["reason"] == "recheck_change" and current["status"] == "mapped":
                earned.add(tuple(current["survey"]["slide_steps"]))
            self.assertLessEqual(current["survey"]["image_limit"], DEFAULT_BUDGET + len(earned))
            self.assertFalse(current["motion_permitted"])
