"""Integration tests for intermittent camera images during an autonomous wrist survey."""
from dataclasses import replace
import json
import unittest

import cv2 as cv
import numpy as np

from coordination.astra.visual_map import VisualMap, REFERENCE_LIMIT
from interfaces.observations.camera import Camera, Exposure
from sim.workspace.camera_survey import PROFILE_PATH, survey
from sim.workspace.exploration_scene import LENS, Scene
from sim.workspace.explore import explore, replay, score


def encode(image):
    return cv.imencode(".jpg", image)[1].tobytes()


BLANK = encode(np.zeros((600, 800), np.uint8))


class CameraSurveyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = Scene(0)
        cls.profile = json.loads(PROFILE_PATH.read_text())
        cls.wrist = survey(cls.scene, cls.profile, [])
        cls.mixed = survey(cls.scene, cls.profile, cls.profile["setups"]["mixed"])

    def test_same_empty_start_and_wrist_baseline(self):
        solo = score(self.scene, self.wrist)
        mixed = score(self.scene, self.mixed)
        self.assertEqual(solo["reason"], "coverage_reached")
        self.assertEqual(solo["images"], solo["observations"])
        self.assertEqual(solo["registered"], 0)
        self.assertEqual(self.wrist[0]["points"], [])
        self.assertTrue(self.wrist[:2] == self.mixed[:2])
        self.assertEqual(self.mixed[1]["status"], "mapped")
        self.assertEqual(mixed["reason"], "coverage_reached")
        self.assertLess(mixed["median_surface_error"], .2)
        self.assertGreater(mixed["registered"], 0)
        self.assertEqual(mixed["images"], len(self.mixed)+len(mixed["optional_views"]))
        self.assertTrue(all(f["camera_id"] == "wrist" for f in self.mixed))

    def test_intermittent_angles_extend_one_wrist_map(self):
        extras = [(tick, r) for tick, f in enumerate(self.mixed, 1) for r in f.get("extra_views", [])]
        self.assertEqual({r["camera_id"] for _, r in extras}, {"fpv", "west", "east"})
        self.assertEqual([i for i, r in extras if r["camera_id"] == "fpv"][:2], [3, 5])
        for tick, record in extras:
            view = record["snapshot"]
            self.assertEqual(view["origin"], self.mixed[0]["origin"])
            self.assertEqual(view["epoch"], 0)
            self.assertFalse(view["motion_permitted"])
            self.assertEqual(view["status"], "mapped")
            self.assertTrue(set(view["landmark_ids"]) & set(self.mixed[tick-2]["landmark_ids"]))
        first = extras[0][1]
        added = set(first["snapshot"]["landmark_ids"]) - set(self.mixed[1]["landmark_ids"])
        self.assertEqual(len(added), first["new_points"])
        self.assertTrue(added & set(self.mixed[2]["landmark_ids"]))

    def test_angled_wrist_can_continue_after_an_unannounced_camera_leaves(self):
        wrist = Camera(**self.profile["wrist"])
        guest = replace(wrist, vehicle_id="temporary", camera_id="side", fx=690, fy=690)

        def capture(x, y):
            # Slight orientation changes as the wrist moves. The policy gets no angles.
            return self.scene.view(wrist, (x, y, 0), yaw_deg=2*x, pitch_deg=-3*y)

        def arrivals(tick, ms):
            if tick == 3:
                jpeg = self.scene.view(guest, (.5, .6, -.2), -6, -5, 8)
                yield Exposure(guest, ms-75, "synthetic", jpeg)

        frames = explore(capture, lens=wrist, optional=arrivals)
        self.assertEqual(frames[2]["extra_views"][0]["status"], "mapped")
        self.assertGreater(len(frames), 3)
        self.assertFalse(any("extra_views" in f for f in frames[3:]))
        self.assertEqual(frames[-1]["status"], "mapped")
        self.assertEqual(frames[-1]["origin"], frames[0]["origin"])
        self.assertTrue(set(frames[-1]["landmark_ids"]) & set(frames[2]["landmark_ids"]))

    def test_unusable_extras_leave_wrist_free_to_continue(self):
        other = replace(LENS, vehicle_id="unscheduled", camera_id="other")
        noise = encode(np.random.default_rng(11).integers(0, 256, (600, 800), np.uint8))

        def bad_images(tick, ms):
            if tick != 3:
                return []
            frame = Exposure(other, ms, "synthetic", noise)
            return [frame, frame, replace(frame, at_ms=ms-250), replace(frame, at_ms=ms+1),
                    replace(frame, camera=LENS), replace(frame, time_source="capture"),
                    replace(frame, camera=replace(other, camera_id="blank"), jpeg=BLANK),
                    replace(frame, camera=replace(other, camera_id="broken"), jpeg=b"\xff\xd8\xff\xd9")]

        expected = explore(self.scene.jpeg)
        actual = explore(self.scene.jpeg, optional=bad_images)
        self.assertEqual([f["survey"] for f in expected], [f["survey"] for f in actual])
        np.testing.assert_allclose(actual[-1]["points"], expected[-1]["points"])
        statuses = [r["status"] for r in actual[2]["extra_views"]]
        self.assertCountEqual(statuses, ["ignored"]*5 + ["unregistered", "need_features", "invalid_image"])

    def test_wrist_tracking_loss_rejects_the_extra_batch(self):
        lens = replace(LENS, vehicle_id="room")
        photo = self.scene.view(lens, (-.6, .4, 0))
        calls = []

        def capture(x, y):
            calls.append((x, y))
            return BLANK if len(calls) == 3 else self.scene.jpeg(x, y)

        def arrivals(tick, ms):
            return [Exposure(lens, ms, "synthetic", photo)] if tick == 3 else []

        frames = explore(capture, budget=4, optional=arrivals)
        failed = frames[2]
        self.assertEqual(failed["extra_views"][0]["status"], "rolled_back")
        self.assertEqual(failed["landmark_ids"], frames[1]["landmark_ids"])
        self.assertEqual(failed["survey"]["reason"], "recover_overlap")
        self.assertEqual(calls[1], calls[3])
        self.assertEqual(frames[3]["status"], "mapped")

    def test_arbitrary_ids_and_counts_keep_each_sources_history_bounded(self):
        world = VisualMap(per_camera_history=True)
        carrier = replace(LENS, vehicle_id="mothership", camera_id="wrist")
        for i in range(2):
            world.observe(Exposure(carrier, i*250, "synthetic", self.scene.jpeg(.5*i, 0)))
        ids = set()
        for i in range(6):
            lens = replace(LENS, vehicle_id=f"scout-{i}", camera_id="survey")
            image = self.scene.view(lens, (.3-.2*i, .4, 0), yaw_deg=i)
            result = world.observe(Exposure(lens, 500, "synthetic", image))
            self.assertEqual(result["status"], "mapped")
            ids.add((lens.vehicle_id, lens.camera_id))
        self.assertTrue(ids.issubset({ref.source for ref in world.references}))
        for i in range(7):
            image = self.scene.jpeg(.5, -.25)
            result = world.observe(Exposure(carrier, 1600+1100*i, "synthetic", image))
            self.assertEqual(result["origin"]["vehicle_id"], "mothership")
        self.assertEqual(sum(ref.source[0] == "mothership" for ref in world.references),
                         REFERENCE_LIMIT)

    def test_stationary_wrist_needs_a_separated_view_for_depth(self):
        # Exercise the mapper directly, independently of the moving survey's wrist baseline.
        world = VisualMap(per_camera_history=True)
        wrist = Camera(**self.profile["wrist"])
        fixed = Camera(**self.profile["sources"]["west"]["camera"])
        center = (0, 0, 0)
        still = Exposure(wrist, 0, "synthetic", self.scene.view(wrist, center))
        origin = world.observe(still)["origin"]
        repeated = world.observe(replace(still, at_ms=250))
        rotation = world.observe(Exposure(fixed, 500, "synthetic", self.scene.view(fixed, center, 9, -2)))
        for state in (repeated, rotation):
            self.assertEqual(state["status"], "need_parallax")
            self.assertFalse(state["points"])
        separated = self.scene.view(fixed, (-1.15, .15, .1), 9, -2)
        pair = world.observe(Exposure(fixed, 750, "synthetic", separated))
        self.assertEqual(pair["status"], "mapped")
        self.assertGreater(len(pair["points"]), 100)
        returned = world.observe(replace(still, at_ms=1000))
        self.assertEqual(returned["origin"], origin)
        self.assertEqual(returned["status"], "mapped")
        self.assertEqual(returned["units"], "initial_baseline")

    def test_fixed_repeat_and_changed_lens(self):
        lens = replace(LENS, vehicle_id="tripod")
        jpeg = self.scene.view(lens, (.3, -.6, 0), pitch_deg=6)

        def arrivals(tick, ms):
            frame = Exposure(lens, ms, "synthetic", jpeg)
            return [frame] if tick == 3 else [replace(frame, camera=replace(lens, fx=750), at_ms=ms-5), frame]

        frames = explore(self.scene.jpeg, budget=4, optional=arrivals)
        records = frames[3]["extra_views"]
        self.assertEqual([r["status"] for r in records], ["calibration_changed", "mapped"])
        self.assertEqual(records[1]["new_points"], 0)

    def test_distinct_roles_and_unambiguous_clocks(self):
        with self.assertRaisesRegex(ValueError, "Duplicate camera"):
            survey(self.scene, self.profile, ["west", "west"])
        profile = json.loads(PROFILE_PATH.read_text())
        profile["sources"]["west"]["views"][0]["before"] = [3, 3]
        with self.assertRaisesRegex(ValueError, "unique"):
            survey(self.scene, profile, ["west"])

    def test_replay_pairs_each_view_with_its_own_image_and_label(self):
        report = score(self.scene, self.mixed)
        html = replay(0, self.mixed, report)
        views, _ = json.JSONDecoder().raw_decode(html.split("const demo = ", 1)[1])
        self.assertEqual(len(views), report["images"])
        self.assertEqual([f["camera_id"] for f in views[:5]], ["wrist", "wrist", "fpv", "west", "wrist"])
        self.assertTrue(views[2]["view_advice"].startswith("Optional camera"))
        self.assertTrue(views[-1]["view_advice"].startswith("Stop"))
        self.assertFalse(any("extra_views" in f for f in views))
