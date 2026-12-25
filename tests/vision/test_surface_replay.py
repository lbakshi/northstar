"""End-to-end offline survey checks. Only scoring sees simulator geometry."""
import base64
import json
import unittest

import numpy as np

from interfaces.observations.camera import Camera
from sim.workspace.camera_survey import PROFILE_PATH, challenge, survey
from sim.workspace.exploration_scene import Scene, STEP
from sim.workspace.reconstruction import observations, reconstruct, replay
from sim.workspace.reconstruction.__main__ import run
from sim.workspace.reconstruction.evaluate import evaluate, _metrics
from sim.workspace.reconstruction.scene import Tabletop


def unpack(frame):
    raw = np.frombuffer(base64.b64decode(frame["add"]), "<f4").reshape(-1, 10)
    return raw[:, :9]


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = json.loads(PROFILE_PATH.read_text())
        cls.lens = Camera(**cls.profile["wrist"])
        cls.scene = Tabletop(1)
        cls.solo = survey(cls.scene, cls.profile, [], budget=4)
        cls.model, cls.views, _ = reconstruct(cls.profile, cls.solo)

    def test_single_view_no_score_and_no_future_metadata(self):
        first = run(1, "wrist", self.profile, 1)
        self.assertFalse(first["available"])
        self.assertEqual(first["supported_patches"], 0)
        self.assertIsNone(first["surface"]["p90_surface_error"])
        with self.assertRaises(ValueError):
            evaluate(self.scene, self.lens, self.solo[:2], self.model.patches)
        html = replay(1, "wrist", self.views)
        saved, _ = json.JSONDecoder().raw_decode(html.split("const run = ", 1)[1])
        self.assertNotIn("slide_steps", html)
        self.assertNotIn("<script src", html)
        self.assertNotIn("reference_depth", html)
        self.assertEqual(saved["frames"][0]["add"], "")
        self.assertEqual(saved["frames"][1]["image"], self.solo[1]["image"])
        self.assertEqual(saved["frames"][1]["add"], self.views[1]["add"])

    def test_held_out_volume_and_gap_errors(self):
        result = evaluate(self.scene, self.lens, self.solo, self.model.supported)
        surface = result["surface"]
        self.assertGreater(surface["coverage_fraction"], .5)
        self.assertGreater(surface["accurate_coverage_fraction"], 8*result["sparse"]["coverage_fraction"])
        self.assertLess(surface["median_surface_error"], .12)
        self.assertLess(surface["median_color_error"], 15)
        self.assertGreater(surface["gap_pixels"], 100)
        self.assertLess(surface["false_gap_fraction"], .1)
        for key in ("2", "3"):
            face = surface["per_face"][key]
            self.assertGreater(face["coverage_fraction"], .55)
            self.assertLess(face["median_surface_error"], .1)
        self.assertGreater(self.model.retained_bytes(), self.model.patches.nbytes)
        self.assertTrue(np.all(self.model.patches[:, 2] > 0))
        # Even the sum of both tangent lengths is small relative to the depth.
        # There are no shared triangles linking the back wall to the box.
        patches = self.model.patches
        reach = np.linalg.norm(patches[:, 3:6], axis=1) + np.linalg.norm(patches[:, 6:9], axis=1)
        self.assertTrue(np.all(reach < .05 * patches[:, 2]))

    def test_back_object_waits_for_two_views_around_the_edge(self):
        # Project additions only after capture. Identify the part of the second
        # object occluded by the box side at the first viewpoint.
        c = self.lens
        first = self.scene.reference(c, (0, 0, 0))
        xy = np.array(self.solo[-1]["survey"]["slide_steps"]) * STEP
        last = self.scene.reference(c, (*xy, 0))
        counts = []
        for frame in self.views:
            p = unpack(frame)[:, :3] * STEP

            def hits(reference, offset, face):
                uv = np.rint((p[:, :2]-offset)/p[:, 2:] * (c.fx, c.fy) + (c.cx, c.cy)).astype(int)
                inside = (uv >= 0).all(axis=1) & (uv < (c.width, c.height)).all(axis=1)
                x, y = uv.clip([0, 0], [c.width-1, c.height-1]).T
                return inside & (reference[2][y, x] == face), p[:, 2] - reference[1][y, x]

            blocked, behind = hits(first, (0, 0), 3)
            visible, error = hits(last, xy, 5)
            counts.append(int(np.sum(blocked & (behind > .5) & visible & (abs(error) < .14))))
        self.assertEqual(counts[:3], [0, 0, 0])
        self.assertGreater(counts[3], 200)
        self.assertEqual(self.views[3]["cue"], "Around an edge")

    def test_optional_views_arrive_in_order_and_do_not_rewrite_the_prefix(self):
        mixed = survey(self.scene, self.profile, self.profile["setups"]["mixed"], budget=4)
        mixed[2]["extra_views"].insert(0, dict(status="rolled_back", snapshot={"bad": True}))
        mixed[2]["extra_views"].append(dict(status="ignored", snapshot={"bad": True}))
        model, views, _ = reconstruct(self.profile, mixed)
        self.assertEqual(views[:2], self.views[:2])
        inputs = list(observations(self.profile, mixed))
        self.assertEqual([v["image"] for v in views], [f["image"] for _, f, _ in inputs])
        self.assertEqual([v["camera_id"] for v in views[2:5]], ["fpv", "west", "wrist"])
        self.assertEqual({v["epoch"] for v in views}, {0})
        self.assertTrue(views[2]["add"] and views[-1]["add"])
        np.testing.assert_array_equal(model.patches[:len(unpack(views[1])), :9], unpack(views[1]))
        self.assertNotEqual(self.views[2]["image"], views[2]["image"])

    def test_same_conflict_fault_keeps_memory_real_shift_revises_it(self):
        def check(case):
            frames, _ = challenge(Scene(0), self.profile, case)
            model, views, _ = reconstruct(self.profile, frames)
            return model, views

        stable, fault = check("extra_error")
        revised, change = check("scene_change")
        self.assertEqual(fault[:3], change[:3])
        self.assertGreater(len(fault[2]["disputed"]), 1000)
        self.assertLess(len(fault[2]["disputed"]), len(unpack(fault[1]))*.6)
        self.assertFalse(fault[2]["add"] or change[2]["add"])
        self.assertFalse(any(v["remove"] for v in fault))
        self.assertFalse(fault[4]["disputed"])
        self.assertIn("restricted", fault[5]["reason"].lower())
        self.assertFalse(fault[5]["add"])
        self.assertTrue(fault[7]["add"])
        self.assertEqual(stable.serial, len(stable.patches))
        correction = next(v for v in change if v["remove"])
        self.assertTrue(correction["add"])
        self.assertTrue(set(fault[2]["disputed"]).issubset(correction["remove"]))
        self.assertFalse(np.isin(revised.ids, correction["remove"]).any())
        before = unpack(change[1])
        unchanged = revised.ids < len(before)
        self.assertGreater(unchanged.sum(), len(before)*.4)
        np.testing.assert_array_equal(revised.patches[unchanged, :9], before[revised.ids[unchanged]])

    def test_evaluator_separates_false_area_from_missing_and_inaccurate_area(self):
        truth = np.float32([[1, 1, 0, 1]])
        measured = np.float32([[1, np.inf, 2, 3]])
        rgb = np.zeros((1, 4, 3), np.uint8)
        score = _metrics(measured, rgb, rgb, truth, truth.astype(int), self.lens)
        self.assertEqual(score["supported_pixels"], 2)
        self.assertEqual(score["median_surface_error"], 1)
        self.assertGreater(score["false_surface_area"], 0)
        self.assertEqual(score["false_gap_fraction"], 1)
        self.assertAlmostEqual(score["accurate_coverage_fraction"], 1/3)
