"""Exercise camera disagreement with actual rendered images and no supplied poses."""
from dataclasses import replace
import json
import unittest

import numpy as np

from coordination.astra.camera_review import ALTERNATE_MS, CameraReview
from coordination.astra.exploration import Explorer
from coordination.astra.visual_map import VisualMap, MAX_GAP_MS
from interfaces.observations.camera import Camera, Exposure
from sim.workspace.camera_survey import PROFILE_PATH, challenge
from sim.workspace.exploration_scene import Scene
from sim.workspace.explore import replay


def events(state):
    return [e["event"] for e in state["review"]["events"]]


class CameraReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = json.loads(PROFILE_PATH.read_text())
        cls.scene = Scene(0)
        cls.shifted = cls.scene.shifted(*cls.profile["check"]["shift_xy"])
        cls.wrist = Camera(**cls.profile["wrist"])
        cls.guest = Camera(**cls.profile["sources"]["overhead"]["camera"])
        cls.runs = {name: challenge(cls.scene, cls.profile, name)
                    for name in ("stable", "wrist_error", "extra_error", "scene_change")}

    def start(self):
        self.world = VisualMap(review=CameraReview(), per_camera_history=True)
        self.observe(self.wrist, 0, (0, 0, 0))
        return self.observe(self.wrist, 250, (.5, 0, 0))

    def observe(self, camera, ms, xyz, moved=False):
        image = (self.shifted if moved else self.scene).view(camera, xyz)
        return self.world.observe(Exposure(camera, ms, "synthetic", image))

    def test_same_initial_conflict_different_evidence(self):
        stable, stable_report = self.runs["stable"]
        glitch, glitch_report = self.runs["extra_error"]
        changed, changed_report = self.runs["scene_change"]
        self.assertFalse(stable_report["review_events"])
        self.assertEqual(stable[:2], glitch[:2])
        question = glitch[2]["extra_views"][0]["snapshot"]
        self.assertEqual(question, changed[2]["extra_views"][0]["snapshot"])
        self.assertEqual(events(question), ["check_requested"])
        self.assertEqual(question["points"], glitch[1]["points"])
        self.assertEqual(question["landmark_ids"], glitch[1]["landmark_ids"])
        self.assertGreater(min(question["ages_ms"]), 0)
        self.assertFalse(question["motion_permitted"])
        self.assertEqual(glitch[2]["survey"]["reason"], "recheck_change")
        self.assertIn("prior_confirmed", events(glitch[3]))
        self.assertIn("change_confirmed", events(changed[3]))
        questioned = set(question["review"]["target_ids"])
        self.assertTrue(questioned.issubset(glitch[3]["landmark_ids"]))
        retired = set(question["landmark_ids"]) - set(changed[3]["landmark_ids"])
        self.assertGreaterEqual(len(retired), 6)
        self.assertTrue(retired.issubset(questioned))
        self.assertFalse(any(e["event"] == "change_confirmed" for e in glitch_report["review_events"]))
        self.assertFalse(any(c["status"] == "limited" for c in changed_report["cameras"]))
        self.assertEqual(changed_report["unresolved"], 0)

    def test_both_roles_can_be_challenged_and_recover(self):
        for name, reporter in [("wrist_error", "wrist"), ("extra_error", "fpv")]:
            frames, report = self.runs[name]
            evidence = report["review_events"]
            self.assertEqual([e["event"] for e in evidence],
                             ["check_requested", "prior_confirmed", "recovering", "restored"])
            self.assertEqual({e["camera_id"] for e in evidence}, {reporter})
            self.assertNotEqual(evidence[1]["observer"][1], reporter)
            self.assertTrue(all(c["status"] == "usable" for c in report["cameras"]))
            self.assertEqual(report["reason"], "coverage_reached")
            self.assertFalse(any(s["motion_permitted"] for s in frames))

    def test_new_id_same_position_and_same_time_cannot_settle_a_dispute(self):
        initial = self.start()
        question = self.observe(self.guest, 500, (0, -.45, 0), True)
        simultaneous = self.observe(self.wrist, 500, (.5, .5, 0))
        another = replace(self.guest, vehicle_id="third")
        duplicate_angle = self.observe(another, 650, (0, -.45, 0))
        for state in (question, simultaneous, duplicate_angle):
            self.assertTrue(state["pending_change"])
            self.assertEqual(state["points"], initial["points"])
        prior = self.observe(self.wrist, 750, (.5, .5, 0))
        self.assertEqual(events(prior), ["prior_confirmed"])
        first = self.observe(self.guest, 1000, (-.3, -.2, 0))
        repeated = self.observe(self.guest, 1250, (-.3, -.2, 0))
        self.assertEqual(events(first), ["recovering"])
        self.assertFalse(events(repeated))
        self.assertEqual(repeated["review"]["status"], "limited")
        self.assertEqual(repeated["points"], prior["points"])
        restored = self.observe(self.guest, 1500, (.3, -.4, 0))
        self.assertEqual(events(restored), ["restored"])

    def test_solo_recheck_can_settle_geometry_without_self_rating(self):
        self.start()
        self.observe(self.wrist, 500, (0, -.45, 0), True)
        check = self.observe(self.wrist, 750, (.5, .5, 0))
        self.assertEqual(events(check), ["prior_confirmed"])
        self.assertFalse(check["pending_change"])
        self.assertEqual(check["review"]["status"], "usable")

    def test_another_camera_without_a_useful_baseline_does_not_restart_the_wait(self):
        self.start()
        self.observe(self.guest, 500, (0, -.45, 0), True)
        early = self.observe(self.guest, 750, (-.3, -.2, 0))
        self.assertTrue(early["pending_change"])
        same_position = self.observe(self.wrist, 500+ALTERNATE_MS, (0, -.45, 0))
        self.assertTrue(same_position["pending_change"])
        later = self.observe(self.guest, 750+ALTERNATE_MS, (.3, -.4, 0))
        self.assertEqual(events(later), ["prior_confirmed"])
        self.assertEqual(later["review"]["status"], "usable")

    def test_reset_discards_review_and_rejects_live_input(self):
        self.start()
        self.observe(self.guest, 500, (0, -.45, 0), True)
        reset = self.observe(self.wrist, 501+MAX_GAP_MS, (.5, .5, 0))
        self.assertEqual(reset["epoch"], 1)
        self.assertFalse(reset["pending_change"])
        self.assertFalse(reset["review"]["cameras"])
        with self.assertRaisesRegex(ValueError, "simulation only"):
            self.world.observe(Exposure(self.wrist, 10000, "capture", self.scene.jpeg(.5, 0)))

    def test_two_uncertain_cameras_cannot_disqualify_each_other(self):
        # Both cameras see motion, but on this layout a pose error makes the
        # wrist appear to support earlier positions for a subset of points.
        frames, report = challenge(Scene(254893745), self.profile, "scene_change", budget=4)
        self.assertEqual([c["status"] for c in frames[2]["review"]["cameras"]],
                         ["checking", "checking"])
        self.assertFalse(any(c["status"] == "limited" for c in report["cameras"]))
        self.assertFalse(any(e["event"] == "prior_confirmed" for e in report["review_events"]))
        self.assertGreater(report["unresolved"], 0)
        self.assertEqual(report["reason"], "budget_exhausted")

    def test_projected_dispute_overrides_full_coverage_and_directs_next_view(self):
        state = self.runs["stable"][0][-1]
        frame = Exposure(self.wrist, state["at_ms"], "synthetic", self.scene.jpeg(0, 0))
        for sign, expected in ((1, "right"), (-1, "left")):
            review = dict(state["review"], targets=[[sign*4, 0, 8]]*6, center=[0, 0, 0])
            disputed = dict(state, pose=np.eye(3, 4).tolist(), pending_change=True, review=review)
            choice = Explorer(3, 3).choose(frame, disputed)
            self.assertEqual((choice.reason, choice.direction), ("recheck_change", expected))
            self.assertEqual(Explorer(3, 1).choose(frame, disputed).reason, "budget_exhausted")
        limited = dict(state, review=dict(state["review"], status="limited"))
        self.assertEqual(Explorer(3, 3).choose(frame, limited).reason, "recheck_camera")

    def test_replay_shows_only_the_evidence_available_then(self):
        frames, report = self.runs["extra_error"]
        html = replay(0, frames, report)
        views, _ = json.JSONDecoder().raw_decode(html.split("const demo = ", 1)[1])
        self.assertEqual(len(views), report["images"])
        self.assertFalse(views[0]["points"])
        self.assertEqual(len(views[1]["review"]["cameras"]), 1)
        self.assertEqual(views[2]["review"]["status"], "checking")
        self.assertGreater(len(views[3]["review"]["target_pixels"]), 5)
        self.assertNotEqual(views[2]["review"]["target_pixels"], views[3]["review"]["target_pixels"])
        self.assertNotIn("target_pixels", views[4]["review"])
        self.assertEqual(views[4]["review"]["cameras"][1]["status"], "limited")
        self.assertIn("restored", events(views[7]))
