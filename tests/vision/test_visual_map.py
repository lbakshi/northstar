"""Numerical acceptance tests. Only the test evaluator reads scene geometry."""
from dataclasses import replace
import json
import unittest

import cv2 as cv
import numpy as np

from coordination.astra.visual_map import VisualMap, MAX_GAP_MS, view_plan
from interfaces.observations.camera import Camera, Exposure
from sim.workspace.camera_rehearsal import rehearse
from sim.workspace.camera_scene import jpeg, SURFACES


LENS = Camera("wrist-body", "eye", "fixture-v1", 800, 600, 650, 650, 400, 300)


def exposure(ms, x=0, **options):
    return Exposure(LENS, ms, "synthetic", jpeg(x, **options))


def encoded(image):
    return cv.imencode(".jpg", image)[1].tobytes()


class VisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames = rehearse()

    def test_initial_depth_from_pixels_alone(self):
        first, turn, result = self.frames[:3]
        self.assertEqual((first["status"], turn["status"]), ("first_view","need_parallax"))
        self.assertFalse(first["points"] or turn["points"])
        self.assertEqual(result["units"], "initial_baseline")
        self.assertEqual(result["status"], "mapped")
        self.assertGreater(len(result["pixels"]), 100)
        self.assertLess(result["error_px"], 1)
        # Only the evaluator knows the actual baseline. Test four distinct surfaces.
        xyz = np.array(result["points"])[:, :3] * .45
        xy = xyz[:, :2]/xyz[:, 2:]
        for depth, x, y, w, h, name, _ in SURFACES[1:]:
            with self.subTest(surface=name):
                inside = (abs(xy[:, 0]*depth-x)<w*.4) & (abs(xy[:, 1]*depth-y)<h*.4)
                self.assertGreaterEqual(inside.sum(), 3)
                self.assertAlmostEqual(np.median(xyz[inside, 2]), depth, delta=.12)

    def test_scout_registers_in_the_wrist_frame_without_scale_reset(self):
        for frame, x in zip(self.frames[2:], [.45, .7, .7, .95, .45], strict=True):
            pose = np.array(frame["pose"])
            center = -pose[:,:3].T @ pose[:,3]
            np.testing.assert_allclose(center, [x/.45, 0, 0], atol=.08)
            self.assertEqual(frame["epoch"], 0)
            self.assertEqual(len(frame["landmark_ids"]), len(frame["ages_ms"]))
            self.assertFalse(frame["motion_permitted"])
            self.assertTrue(all(frame["ages_ms"][k] == 0 for _,_,k in frame["pixels"]))
            json.dumps(frame, allow_nan=False)
        self.assertEqual(self.frames[5]["vehicle_id"], "sim-scout")
        self.assertTrue(set(self.frames[2]["landmark_ids"]) & set(self.frames[5]["landmark_ids"]))

    def test_shift_retires_disputed_points_but_keeps_stable_memory(self):
        before, shifted, recovered = self.frames[3:6]
        self.assertEqual(before["action"], "reuse")
        self.assertEqual((shifted["sector"], shifted["action"]), ("lower right", "recheck"))
        self.assertGreater(shifted["rejected"], 20)
        self.assertGreater(len(set(shifted["landmark_ids"]) & set(before["landmark_ids"])), 100)
        self.assertGreater(len(set(before["landmark_ids"]) - set(shifted["landmark_ids"])), 20)
        self.assertTrue(any(age > 0 for age in shifted["ages_ms"]))
        self.assertFalse(recovered["pending_change"])
        self.assertEqual(recovered["action"], "reuse")

    def test_same_view_cannot_confirm_a_dispute(self):
        world = VisualMap()
        for i, x in enumerate((0,.45,.7)):
            world.observe(exposure(i,x))
        changed = exposure(3,.7,plate_shift=.25)
        world.observe(changed)
        self.assertTrue(world.observe(replace(changed, at_ms=4))["pending_change"])

    def test_cannot_get_depth_from_stationary_or_nearly_stationary_views(self):
        world = VisualMap()
        first = exposure(0)
        world.observe(first)
        for frame in [replace(first, at_ms=10), exposure(20,.02), exposure(30,yaw_deg=4)]:
            state = world.observe(frame)
            self.assertIsNone(state["pose"])
            self.assertEqual(state["points"], [])
            self.assertEqual(state["action"], "reobserve")

    def test_unregistered_and_blank_views_do_not_claim_current_points(self):
        world = VisualMap()
        world.observe(exposure(0))
        mapped = world.observe(exposure(100,.45))
        noise = np.random.default_rng(3).integers(0,256,(600,800),dtype=np.uint8)
        for n, image in enumerate((noise, np.zeros_like(noise))):
            state = world.observe(Exposure(LENS, 200+n, "synthetic", encoded(image)))
            self.assertEqual(state["status"], ("unregistered","need_features")[n])
            self.assertEqual(state["points"], mapped["points"])
            self.assertIsNone(state["pose"])
            self.assertEqual(state["pixels"], [])
            self.assertEqual(state["action"], "reobserve")
        recovered = world.observe(exposure(400,.7))
        self.assertEqual(recovered["status"], "mapped")
        reset = world.observe(exposure(401+MAX_GAP_MS,.7))
        self.assertEqual((reset["epoch"],reset["status"],reset["points"]), (1,"first_view",[]))

    def test_bad_lens_identity_dimensions_clock_and_image_rejected(self):
        world = VisualMap()
        first = exposure(100)
        world.observe(first)
        for change in (dict(fx=float("nan")), dict(width=0), dict(camera_id=""),
                       dict(distortion=[0]), dict(cy=601), dict(fy=False)):
            with self.assertRaises(ValueError):
                replace(LENS, **change)
        for change in (dict(at_ms=100), dict(at_ms=99), dict(at_ms=True),
                       dict(jpeg=b"bad"),dict(jpeg=bytes.fromhex("ffd800ffd9")),
                       dict(camera=replace(LENS, fx=700)),
                       dict(camera=replace(LENS, width=640, camera_id="other"))):
            with self.assertRaises(ValueError):
                world.observe(replace(first, **(dict(at_ms=110)|change)))
        self.assertEqual(world.observe(exposure(110,.45))["status"], "mapped")

    def test_long_stationary_stream_renews_evidence_without_resetting_map(self):
        world = VisualMap()
        world.observe(exposure(0))
        view = exposure(200, .45)
        initial = world.observe(view)
        for t in range(2200, 20201, 2000):
            state = world.observe(replace(view, at_ms=t))
            self.assertEqual(state["status"], "mapped")
            self.assertEqual(state["origin"], initial["origin"])
            self.assertEqual(state["epoch"], 0)
            self.assertLessEqual(len(world.references), 5)
            self.assertLessEqual(max(state["ages_ms"]), 15000)
        self.assertEqual(state["action"], "reuse")
        self.assertTrue(set(initial["landmark_ids"]) & set(state["landmark_ids"]))

    def test_weak_sector_gets_a_targeted_request(self):
        state = dict(self.frames[2])
        state["pixels"] = [p for p in state["pixels"] if p[0]<400 or p[1]>=300]
        plan = view_plan(state, 800, 600)
        self.assertEqual((plan["action"], plan["sector"]), ("reobserve","upper right"))
