"""The explorer only gets one current image and its map. Truth is for scoring."""
from dataclasses import replace
import json
import unittest

import cv2 as cv
import numpy as np

from coordination.astra.exploration import Explorer, coverage, STEPS, GOAL, CORE_GOAL
from coordination.astra.visual_map import VisualMap
from interfaces.observations.camera import Exposure
from sim.workspace.exploration_scene import LENS, Scene, LIMIT, STEP, TRAVEL
from sim.workspace.explore import explore, score, replay, DEFAULT_BUDGET


def jpeg(image):
    return cv.imencode(".jpg", image)[1].tobytes()


BLANK = jpeg(np.zeros((LENS.height, LENS.width), np.uint8))


class ExplorationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = Scene(5)
        cls.requests = []

        def capture(x, y):
            cls.requests.append((x, y))
            return cls.scene.jpeg(x, y)

        cls.frames = explore(capture)

    def test_one_exposure_per_choice_from_empty_map(self):
        first, last = self.frames[0], self.frames[-1]
        self.assertEqual(first["status"], "first_view")
        self.assertEqual(first["points"], [])
        self.assertEqual(first["survey"]["cells"], 0)
        self.assertLessEqual(len(self.frames), DEFAULT_BUDGET)
        x = y = 0
        for frame, request in zip(self.frames, self.requests, strict=True):
            self.assertEqual(request, (x*STEP, y*STEP))
            self.assertLessEqual(max(abs(x), abs(y)), TRAVEL)
            self.assertFalse(frame["motion_permitted"])
            self.assertEqual(frame["time_source"], "synthetic")
            self.assertEqual(frame["survey"]["slide_steps"], [x, y])
            if frame is not last:
                dx, dy = STEPS[frame["survey"]["direction"]]
                x, y = x+dx, y+dy
        self.assertIsNone(last["survey"]["direction"])
        self.assertEqual(last["survey"]["reason"], "coverage_reached")
        self.assertGreaterEqual(last["survey"]["cells"], GOAL)
        self.assertGreaterEqual(last["survey"]["core"], CORE_GOAL)
        self.assertFalse(last["pending_change"])
        self.assertGreater(last["survey"]["cells"], self.frames[1]["survey"]["cells"])
        self.assertTrue(set(last["landmark_ids"]) & set(self.frames[-2]["landmark_ids"]))

    def test_layout_repeats_without_reusing_a_map(self):
        again = explore(Scene(5).jpeg)
        self.assertEqual(again[0]["points"], [])
        self.assertEqual(again[0]["at_ms"], 0)
        self.assertEqual([f["survey"] for f in self.frames], [f["survey"] for f in again])
        self.assertNotEqual(Scene(6).jpeg(0, 0), self.scene.jpeg(0, 0))
        with self.assertRaises(ValueError):
            self.scene.jpeg(LIMIT+STEP, 0)

    def test_image_detail_decides_first_direction(self):
        image = np.zeros((LENS.height, LENS.width), np.uint8)
        image[:, :150] = np.random.default_rng(7).integers(0, 256, (LENS.height, 150), np.uint8)
        for pixels, expected in [(image, "left"), (image[:, ::-1], "right")]:
            frames = explore(lambda x, y: jpeg(pixels), budget=2)
            self.assertEqual(frames[0]["survey"]["direction"], expected)
            self.assertFalse(frames[-1]["points"])
            self.assertEqual(frames[-1]["survey"]["reason"], "budget_exhausted")

    def test_same_camera_with_different_unmapped_edges_changes_next_move(self):
        # Keep the pixels and estimated pose fixed. Only the gaps in memory change.
        frame = Exposure(LENS, 250, "synthetic", self.scene.jpeg(0, 0))
        for gap, expected in [(0, "left"), (5, "right")]:
            points = []
            # Two samples per cell give partial support everywhere except the gap.
            for row in range(6):
                for col in range(6):
                    if col == gap:
                        continue
                    for offset in (-20, 20):
                        u, v = (col-.5)*200 + offset, (row-.5)*150
                        points.append([(u-LENS.cx)*6/LENS.fx, (v-LENS.cy)*6/LENS.fy, 6])
            state = dict(self.frames[1], points=points, pixels=[[400, 300, 0]],
                         sector=None, pose=np.eye(3, 4).tolist())
            choice = Explorer(TRAVEL, 4).choose(frame, state)
            self.assertEqual(choice.direction, expected)

    def test_blank_start_and_failed_crossing(self):
        blank = explore(lambda x, y: BLANK)
        self.assertEqual(len(blank), 1)
        self.assertEqual(blank[0]["survey"]["reason"], "no_visual_anchor")
        self.assertIsNone(score(self.scene, blank)["median_surface_error"])
        first = self.scene.jpeg(0, 0)
        images = iter([first, BLANK, first, first])
        frames = explore(lambda x, y: next(images), budget=4)
        self.assertEqual(frames[1]["survey"]["reason"], "recover_overlap")
        self.assertEqual(frames[2]["survey"]["slide_steps"], [0, 0])
        self.assertNotEqual(frames[2]["survey"]["direction"], frames[0]["survey"]["direction"])
        self.assertEqual(frames[-1]["survey"]["reason"], "budget_exhausted")
        self.assertFalse(frames[-1]["points"])

    def test_no_fake_coverage_from_duplicates_or_unconfirmed_changes(self):
        points = [[0, 0, 1]]*10 + [[0, 0, -1], [100, 0, 1]]
        self.assertEqual(coverage(points, LENS).sum(), 1)
        last = self.frames[-1]
        frame = Exposure(LENS, last["at_ms"], "synthetic", self.scene.jpeg(0, 0))
        result = Explorer(TRAVEL, 2).choose(frame, dict(last, pending_change=True))
        self.assertEqual(result.reason, "recheck_change")
        self.assertIsNotNone(result.direction)
        reset = Explorer(TRAVEL, 2).choose(frame, dict(last, epoch=1))
        self.assertEqual((reset.reason, reset.direction), ("map_reset", None))

    def test_budget_and_synthetic_observation_boundary(self):
        for budget in (0, -1, 41, True):
            with self.assertRaises(ValueError):
                explore(self.scene.jpeg, budget)
        frame = Exposure(LENS, 0, "synthetic", self.scene.jpeg(0, 0))
        state = VisualMap().observe(frame)
        policy = Explorer(TRAVEL, 3)
        for bad in (replace(frame, time_source="capture"), replace(frame, at_ms=1)):
            with self.assertRaises(ValueError):
                policy.choose(bad, state)
        policy.choose(frame, state)
        with self.assertRaises(ValueError):
            policy.choose(frame, state)

    def test_geometry_only_scored_after_stop(self):
        with self.assertRaises(ValueError):
            score(self.scene, self.frames[:2])
        result = score(self.scene, self.frames)
        self.assertGreater(result["points"], 100)
        self.assertLess(result["median_surface_error"], .2)
        self.assertLess(result["p90_surface_error"], .5)
        # The back wall ends at x=6.5 and y=5. A point beyond it has nonzero error.
        distances = self.scene.distance([[0, 0, 7], [7.5, 0, 7], [7.5, 6, 8]])
        np.testing.assert_allclose(distances, [0, 1, np.sqrt(3)])

    def test_replay_contains_decisions_and_the_final_stop(self):
        html = replay(5, self.frames, score(self.scene, self.frames))
        self.assertTrue("virtual exploration · seed 5" in html)
        snapshots, _ = json.JSONDecoder().raw_decode(html.split("const demo = ", 1)[1])
        self.assertEqual(len(snapshots), len(self.frames))
        for state, snapshot in zip(self.frames[:-1], snapshots[:-1], strict=True):
            self.assertTrue(snapshot["view_advice"].startswith("Move " + state["survey"]["direction"]))
            self.assertNotIn("After stopping", snapshot["view_advice"])
        self.assertIn("After stopping", snapshots[-1]["view_advice"])
        self.assertIn("Stop · The angular coverage target is met.", snapshots[-1]["view_advice"])
