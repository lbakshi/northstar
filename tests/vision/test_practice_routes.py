"""Synthetic SO-101 wrist exposures crossing into the independent vision worker."""
import base64
from dataclasses import replace
import json
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

import cv2 as cv
import numpy as np

from sim.workspace.reconstruction.practice import PracticeSurfaces, exposure
from sim.workspace.camera_scene import jpeg


ROOT = Path(__file__).resolve().parents[2]
SIM_PYTHON = ROOT / "sim/so101/Saved/venv/bin/python"
PRODUCER = ROOT / "sim/workspace/reconstruction/practice_frames.py"


def produced(scene):
    if not SIM_PYTHON.is_file():
        raise unittest.SkipTest("Isolated SO-101 simulation interpreter is unavailable")
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp, "reference.json")
        cmd = [str(SIM_PYTHON), "-B", str(PRODUCER), scene, "--reference", str(path)]
        if scene == "wrist":
            cmd.extend(["--every-ms", "80"])
        result = subprocess.run(cmd, cwd=ROOT, env=dict(os.environ, PYTHONPATH=str(ROOT)),
                                text=True, capture_output=True, check=True, timeout=180)
        report = json.loads(path.read_text())
    report["frames"] = [json.loads(line) for line in result.stdout.splitlines()]
    return report


def decode(item):
    return exposure(**item)


def geometry(snapshot):
    payload = base64.b64decode(snapshot["patches_b64"], validate=True)
    dtype = np.dtype([("surface", "<f4", (9,)), ("color", "u1", (4,))])
    assert len(payload) == snapshot["patch_count"] * dtype.itemsize
    return np.frombuffer(payload, dtype=dtype)


class PracticeRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wrist = produced("wrist")
        cls.occluded = produced("wrist-occluded")
        # Subsample the same capture for the earlier 160 ms replay, retaining
        # planner decisions and the last exposure regardless of cadence.
        required = set(cls.wrist["decisions"]) | {cls.wrist["frames"][-1]["at_ms"]}
        cls.original = [f for f in cls.wrist["frames"] if f["at_ms"] in required or f["at_ms"] % 160 == 0]

    def test_decision_pair_emerges_from_observed_images(self):
        frames = [item for item in self.wrist["frames"] if item["at_ms"] in self.wrist["decisions"]]
        self.assertEqual(self.wrist["reason"], "reached")
        self.assertEqual([item["at_ms"] for item in frames], [0, 602])
        surfaces = PracticeSurfaces()
        first, second = [surfaces.update(decode(item)) for item in frames]
        self.assertTrue(first["simulation"])
        self.assertFalse(first["motion_permitted"])
        self.assertEqual(first["status"], "first_view")
        self.assertEqual(first["patch_count"], 0)
        self.assertEqual(first["patches_b64"], "")
        self.assertIn("depth", first["reason"].lower())
        self.assertEqual(second["at_ms"], 602)
        self.assertEqual(second["epoch"], first["epoch"])
        self.assertEqual(second["origin"], first["origin"])
        self.assertEqual(second["frame"], "first_camera_right_down_forward")
        self.assertEqual(second["units"], "initial_baseline")
        self.assertGreater(second["landmark_count"], 0)
        self.assertGreater(second["patch_count"], 1000)
        self.assertFalse(second["motion_permitted"])
        self.assertFalse(second["disputed"])
        self.assertFalse(second["stale"])
        self.assertEqual(np.asarray(second["pose"]).shape, (3, 4))
        patches = geometry(second)
        self.assertTrue(np.isfinite(patches["surface"]).all())
        self.assertTrue((patches["surface"][:, 2] > 0).all())
        self.assertTrue((np.linalg.norm(patches["surface"][:, 3:6], axis=1) > 0).all())
        self.assertTrue((np.linalg.norm(patches["surface"][:, 6:9], axis=1) > 0).all())
        self.assertTrue((patches["color"][:, 3] == 255).all())
        # Reproject into both original images with only the estimated poses.
        # A flat sprite or arbitrary colored samples would not explain both views.
        xyz = patches["surface"][:, :3]
        rgb = patches["color"][:, :3].astype(float)
        self.assertGreater(((rgb[:, 0] > 185) & (rgb[:, 1] < 95) & (rgb[:, 2] < 90)).sum(), 100)
        for item, pose in zip(frames, (np.eye(3, 4), np.asarray(second["pose"])), strict=True):
            frame = decode(item)
            lens = frame.camera
            local = xyz @ pose[:, :3].T + pose[:, 3]
            self.assertTrue((local[:, 2] > 0).all())
            uv = local[:, :2] / local[:, 2:] * (lens.fx, lens.fy) + (lens.cx, lens.cy)
            self.assertTrue(((uv >= 0) & (uv < (lens.width, lens.height))).all())
            image = cv.imdecode(np.frombuffer(frame.jpeg, np.uint8), cv.IMREAD_COLOR)
            samples = cv.remap(image, uv[:, None, :].astype(np.float32), None, cv.INTER_LINEAR)
            error = np.abs(samples[:, 0, ::-1] - rgb).max(axis=1)
            self.assertGreater((error < 35).mean(), .98)

    def test_intermediate_exposures_keep_a_causal_surface_snapshot(self):
        frames = [item for item in self.original if item["at_ms"] <= 602]
        self.assertEqual([item["at_ms"] for item in frames], [0, 160, 320, 480, 602])
        surfaces = PracticeSurfaces()
        snapshots = [surfaces.update(decode(item)) for item in frames]
        self.assertEqual(snapshots[0]["patch_count"], 0)
        self.assertTrue(all(not item["motion_permitted"] for item in snapshots))
        self.assertEqual([item["at_ms"] for item in snapshots], [0, 160, 320, 480, 602])
        self.assertTrue(any(item["patch_count"] > 0 for item in snapshots[1:]))
        self.assertGreater(snapshots[-1]["patch_count"], 0)
        self.assertEqual({item["origin"]["at_ms"] for item in snapshots}, {0})

    def test_final_leg_stays_in_the_first_map_and_adds_depth(self):
        frames = self.original
        self.assertEqual([item["at_ms"] for item in frames],
                         [0, 160, 320, 480, 602, 640, 800, 960, 1120, 1202])
        mapper = PracticeSurfaces()
        results = [mapper.update(decode(item)) for item in frames]
        # Only the evaluator sees the simulated reference, after the last update.
        by_time = {view["at_ms"]: view for view in self.wrist["views"]}
        views = [by_time[s["at_ms"]] for s in results]
        eyes = np.array([view["eye_mm"] for view in views])
        initial = np.array(views[0]["axes"])
        centers = (eyes - eyes[0]) @ initial / np.linalg.norm(eyes[1] - eyes[0])
        for snap, view, center in zip(results[1:], views[1:], centers[1:], strict=True):
            with self.subTest(ms=view["at_ms"]):
                self.assertEqual(snap["at_ms"], view["at_ms"])
                self.assertEqual(snap["status"], "mapped")
                self.assertEqual(snap["epoch"], results[0]["epoch"])
                self.assertEqual(snap["origin"], results[0]["origin"])
                self.assertFalse(snap["motion_permitted"] or snap["disputed"] or snap["stale"])
                pose = np.asarray(snap["pose"])
                rotation = np.array(view["axes"]).T @ initial
                angle = np.arccos(np.clip((np.trace(rotation.T @ pose[:, :3]) - 1) / 2, -1, 1))
                self.assertLess(np.degrees(angle), 3)
                self.assertLess(np.linalg.norm(-pose[:, :3].T @ pose[:, 3] - center), .4)
        for step in (6, 7):
            self.assertGreater(results[step]["patch_count"], results[step-1]["patch_count"] + 500)
        self.assertGreater(results[-1]["patch_count"], results[7]["patch_count"])

    def test_full_capture_retains_endpoint_and_rejects_duplicate_depth(self):
        frames = self.wrist["frames"]
        self.assertEqual([f["at_ms"] for f in frames], sorted([*range(0, 1201, 80), 602, 1202]))
        mapper = PracticeSurfaces()
        results = [mapper.update(decode(frame)) for frame in frames]
        self.assertTrue(all(item["pose"] and item["epoch"] == 0 for item in results[1:]))
        self.assertGreater(results[-1]["patch_count"], results[10]["patch_count"])
        self.assertEqual(frames[-1]["jpeg_base64"], frames[-2]["jpeg_base64"])
        self.assertEqual(results[-1]["patches_b64"], results[-2]["patches_b64"])

    def test_unrelated_image_cannot_supply_the_missing_pose(self):
        mapper = PracticeSurfaces()
        for item in self.original[:6]:
            prior = mapper.update(decode(item))
        next_frame = decode(self.original[6])
        lost = mapper.update(replace(next_frame, at_ms=720, jpeg=jpeg(0)))
        self.assertEqual(lost["status"], "unregistered")
        self.assertIsNone(lost["pose"])
        self.assertEqual(lost["patches_b64"], prior["patches_b64"])
        recovered = mapper.update(next_frame)
        self.assertEqual(recovered["origin"], prior["origin"])
        self.assertGreater(recovered["patch_count"], prior["patch_count"])

    def test_occluded_marker_still_stops_without_claiming_clearance(self):
        self.assertEqual(self.occluded["reason"], "need_observation")
        self.assertFalse(self.occluded["motion_permitted"])
        frames = self.occluded["frames"]
        self.assertEqual([item["at_ms"] for item in frames], [0, 602])
        surfaces = PracticeSurfaces()
        snapshots = [surfaces.update(decode(item)) for item in frames]
        self.assertEqual(snapshots[0]["patch_count"], 0)
        self.assertTrue(all(item["simulation"] and not item["motion_permitted"] for item in snapshots))
        self.assertTrue(all(item["units"] == "initial_baseline" for item in snapshots))
        self.assertGreater(snapshots[-1]["patch_count"], 0)


if __name__ == "__main__":
    unittest.main()
