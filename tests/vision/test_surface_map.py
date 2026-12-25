"""Image-only mapping tests. No renderer geometry enters the estimator."""
from dataclasses import replace
import unittest

import cv2 as cv
import numpy as np

from adapters.vision.observer import paired
from coordination.astra.surface_map import SurfaceMap, observation
from coordination.astra.visual_map import VisualMap
from interfaces.observations.camera import Camera, Exposure
from sim.workspace.camera_rehearsal import rehearse
from sim.workspace.camera_scene import jpeg


LENS = Camera("body", "eye", "pinhole", 800, 600, 650, 650, 400, 300)


def image(world, at, x=0, *, camera=LENS, data=None, **options):
    return paired(world, Exposure(camera, at, "synthetic", data or jpeg(x, **options)))


class SurfaceMapTests(unittest.TestCase):
    def setUp(self):
        self.world = VisualMap()
        self.model = SurfaceMap()

    def start(self):
        self.model.update(LENS, image(self.world, 0))
        return self.model.update(LENS, image(self.world, 250, .45))

    def test_blank_one_repeated_and_rotated_images_are_not_depth(self):
        blank = cv.imencode(".jpg", np.zeros((600, 800), np.uint8))[1].tobytes()
        for frame in (image(self.world, 0, data=blank), image(self.world, 20),
                      image(self.world, 40), image(self.world, 60, yaw_deg=5)):
            delta = self.model.update(LENS, frame)
            self.assertTrue(delta.reason)
            self.assertEqual(len(delta.add), 0)
            self.assertEqual(len(self.model.patches), 0)
        delta = self.model.update(LENS, image(self.world, 80, .45))
        self.assertGreater(len(delta.add), 20000)
        self.assertTrue(np.all(delta.add[:, 2] > 0))
        self.assertGreater(np.ptp(delta.add[:, 9:]), 100)
        self.assertTrue((self.model.support == 2).all())
        self.assertEqual(delta.sources, (("body", "eye", 20), ("body", "eye", 80)))

    def test_allowlist_identity_age_and_origin(self):
        first = image(self.world, 0)
        with self.assertRaises(ValueError):
            SurfaceMap().update(LENS, dict(first, origin=dict(first["origin"], at_ms=10)))
        self.model.update(LENS, first)
        frame = image(self.world, 250, .45)
        with self.assertRaises(ValueError):
            self.model.update(replace(LENS, camera_id="different"), frame)
        with self.assertRaises(ValueError):
            self.model.update(LENS, dict(frame, time_source="capture"))
        hidden = dict(frame, truth=object(), survey={"slide_steps": [99, 42]}, extra_views=[object()])
        self.assertEqual(observation(hidden), observation(frame))
        self.assertFalse(len(self.model.update(LENS, dict(hidden, ages_ms=[1]*len(frame["points"]))).add))

    def test_lost_duplicate_late_and_epoch_change(self):
        start = self.start()
        other = replace(LENS, vehicle_id="returning")
        duplicate = image(self.world, 500, .45, camera=other)
        self.assertFalse(len(self.model.update(other, duplicate).add))
        self.assertTrue((self.model.support == 2).all())
        with self.assertRaises(ValueError):
            self.model.update(other, duplicate)
        blank = cv.imencode(".jpg", np.zeros((600, 800), np.uint8))[1].tobytes()
        lost = image(self.world, 3600, data=blank)
        self.model.update(LENS, lost)
        np.testing.assert_array_equal(self.model.patches, start.add)
        self.assertTrue(self.model.stale.all())
        self.assertFalse(len(self.model.supported))
        reset = image(self.world, 6000)
        self.assertEqual(reset["epoch"], 1)
        self.model.update(LENS, reset)
        self.assertEqual(len(self.model.views), 1)
        self.assertEqual(self.model.serial, 0)
        self.assertFalse(self.model.sources or self.model.pending or len(self.model.patches))
        with self.assertRaises(ValueError):
            self.model.update(other, dict(duplicate, at_ms=6100))
        self.assertGreater(len(self.model.update(LENS, image(self.world, 6200, .45)).add), 10000)

    def test_reordered_row_indices_and_ignored_metadata_do_not_affect_results(self):
        first, second = image(self.world, 0), image(self.world, 200, .45)
        n = len(second["points"])
        reordered = dict(second, pixels=[[x, y, n-i-1] for x, y, i in second["pixels"]])
        for key in ("points", "ages_ms", "landmark_ids"):
            reordered[key] = second[key][::-1]
        results = []
        for frame in (second, reordered):
            model = SurfaceMap()
            model.update(LENS, first)
            results.append(model.update(LENS, frame).add)
        self.assertGreater(len(results[0]), 1000)
        np.testing.assert_array_equal(*results)

    def test_without_review_hold_the_whole_update_until_the_map_recovers(self):
        states = []
        for frame in rehearse():
            focal = 620 if frame["camera_id"] == "FPV" else 650
            camera = Camera(frame["vehicle_id"], frame["camera_id"], frame["calibration"],
                            800, 600, focal, focal, 400, 300)
            states.append(self.model.update(camera, frame))
        self.assertGreater(len(states[4].disputed), 100)
        self.assertEqual(len(states[4].add) + len(states[4].remove), 0)
        self.assertGreater(len(states[5].add), 100)
        np.testing.assert_array_equal(states[4].disputed, states[5].remove)
        self.assertFalse(np.isin(self.model.ids, states[5].remove).any())
        self.assertTrue((self.model.support > 2).any())
