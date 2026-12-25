"""Practice snapshots use a single synthetic camera and never authorize movement."""
from base64 import b64decode, b64encode
from dataclasses import asdict, replace
import json
import subprocess
import sys
import unittest

import cv2 as cv
import numpy as np

from interfaces.observations.camera import Camera, Exposure
from sim.workspace.camera_scene import jpeg
from sim.workspace.reconstruction.practice import PracticeSurfaces, exposure


LENS = Camera("practice", "wrist", "test lens", 800, 600, 650, 650, 400, 300)


def image(at_ms, x=0, **options):
    return Exposure(LENS, at_ms, "synthetic", jpeg(x, **options))


def record(frame):
    return dict(camera=asdict(frame.camera), at_ms=frame.at_ms, time_source=frame.time_source,
                jpeg_base64=b64encode(frame.jpeg).decode("ascii"))


class PracticeSnapshots(unittest.TestCase):
    def test_json_lines_match_direct_updates_and_preserve_camera_identity(self):
        frames = [image(0), image(250, .45)]
        run = PracticeSurfaces()
        snapshots = [run.update(frame) for frame in frames]
        result = subprocess.run([sys.executable, "-B", "-m", "sim.workspace.reconstruction.practice"],
                                input="".join(json.dumps(record(f)) + "\n" for f in frames),
                                text=True, capture_output=True, check=True, timeout=30)
        self.assertEqual([json.loads(line) for line in result.stdout.splitlines()], snapshots)
        first, second = snapshots
        self.assertEqual(first["patches_b64"], "")
        self.assertIsNone(first["pose"])
        self.assertIn("One image", first["reason"])
        self.assertEqual(second["origin"], dict(vehicle_id="practice", camera_id="wrist", at_ms=0))
        self.assertEqual(second["frame"], "first_camera_right_down_forward")
        self.assertEqual(second["units"], "initial_baseline")
        self.assertEqual(second["calibration"], LENS.calibration)
        self.assertEqual(np.shape(second["pose"]), (3, 4))
        self.assertGreater(second["patch_count"], 0)
        self.assertEqual(len(b64decode(second["patches_b64"])), 40 * second["patch_count"])
        for snap in snapshots:
            self.assertTrue(snap["simulation"])
            self.assertFalse(snap["motion_permitted"])
            self.assertFalse(snap["stale"] or snap["disputed"] or snap["pending_change"])

    def test_rejects_unpaired_inputs_before_advancing(self):
        run = PracticeSurfaces()
        first = image(0)
        for source in ("capture", "receipt"):
            with self.assertRaises(ValueError):
                run.update(replace(first, time_source=source))
        with self.assertRaises(TypeError):
            exposure(**record(first), depth_mm=10)
        run.update(first)
        with self.assertRaises(ValueError):
            run.update(first)
        for lens in (replace(LENS, fx=660), replace(LENS, camera_id="other")):
            with self.assertRaises(ValueError):
                run.update(replace(first, at_ms=10, camera=lens))
        self.assertEqual(run.update(image(10))["patch_count"], 0)

    def test_lost_view_ages_support_and_long_gap_clears_epoch(self):
        run = PracticeSurfaces()
        run.update(image(0))
        prior = run.update(image(250, .45))
        blank = cv.imencode(".jpg", np.zeros((600, 800), np.uint8))[1].tobytes()
        lost = replace(image(500), jpeg=blank)
        held = run.update(lost)
        self.assertEqual(held["patches_b64"], prior["patches_b64"])
        self.assertIn("texture", held["reason"])
        stale = run.update(replace(lost, at_ms=3600))
        self.assertTrue(stale["stale"])
        self.assertEqual(stale["stale_count"], prior["patch_count"])
        self.assertEqual(stale["patches_b64"], "")
        fresh = run.update(image(6000))
        self.assertGreater(fresh["epoch"], prior["epoch"])
        self.assertEqual(fresh["origin"]["at_ms"], 6000)
        self.assertFalse(fresh["stale"])
        self.assertEqual(fresh["patch_count"], 0)

    def test_disputed_patches_are_withheld_until_another_view(self):
        run = PracticeSurfaces()
        run.update(image(0))
        run.update(image(250, .45))
        prior = run.update(image(500, .7))
        held = run.update(image(750, .7, plate_shift=.25))
        self.assertTrue(held["pending_change"] and held["disputed"])
        self.assertGreater(held["disputed_count"], 0)
        self.assertGreater(held["patch_count"], 0)
        self.assertEqual(held["patch_count"] + held["disputed_count"], prior["patch_count"])
        self.assertEqual(len(b64decode(held["patches_b64"])), held["patch_count"] * 40)
        checked = run.update(image(1000, .95, plate_shift=.25))
        self.assertFalse(checked["pending_change"] or checked["disputed"])
        self.assertFalse(checked["motion_permitted"])
