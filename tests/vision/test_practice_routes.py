"""Synthetic SO-101 wrist exposures crossing into the independent vision worker."""
import base64
import json
from pathlib import Path
import subprocess
import unittest

import cv2 as cv
import numpy as np

from sim.workspace.reconstruction.practice import PracticeSurfaces, exposure


ROOT = Path(__file__).resolve().parents[2]
SIM_PYTHON = ROOT / "sim/so101/Saved/venv/bin/python"
PRODUCER = """
import base64
from dataclasses import asdict
import json
import sys
from sim.so101.planning import run_scene
from sim.so101.planning.wrist import capture

scene = sys.argv[1]
decision = []
additional = []
times = {160, 320, 480} if scene == 'wrist' else set()

def sample(model, data, phase):
    ms = round(data.time * 1000)
    if ms in times:
        additional.append(capture(model, data))
        times.remove(ms)

report = run_scene(scene, on_frame=decision.append, sample=sample)
def record(frame, kind):
    return dict(camera=asdict(frame.camera), at_ms=frame.at_ms,
                time_source=frame.time_source,
                jpeg_base64=base64.b64encode(frame.jpeg).decode('ascii'), kind=kind)

frames = [record(frame, 'decision') for frame in decision]
frames += [record(frame, 'additional') for frame in additional]
print(json.dumps(dict(reason=report['reason'], motion_permitted=report['motion_permitted'],
                      frames=sorted(frames, key=lambda item: item['at_ms']))))
"""


def produced(scene):
    if not SIM_PYTHON.is_file():
        raise unittest.SkipTest("Isolated SO-101 simulation interpreter is unavailable")
    result = subprocess.run([str(SIM_PYTHON), "-B", "-c", PRODUCER, scene], cwd=ROOT,
                            text=True, capture_output=True, check=True, timeout=45)
    return json.loads(result.stdout)


def decode(item):
    return exposure(**{k: item[k] for k in ("camera", "at_ms", "time_source", "jpeg_base64")})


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

    def test_decision_pair_emerges_from_observed_images(self):
        frames = [item for item in self.wrist["frames"] if item["kind"] == "decision"]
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
        frames = self.wrist["frames"]
        self.assertEqual([item["at_ms"] for item in frames], [0, 160, 320, 480, 602])
        surfaces = PracticeSurfaces()
        snapshots = [surfaces.update(decode(item)) for item in frames]
        self.assertEqual(snapshots[0]["patch_count"], 0)
        self.assertTrue(all(not item["motion_permitted"] for item in snapshots))
        self.assertEqual([item["at_ms"] for item in snapshots], [0, 160, 320, 480, 602])
        self.assertTrue(any(item["patch_count"] > 0 for item in snapshots[1:]))
        self.assertGreater(snapshots[-1]["patch_count"], 0)
        self.assertEqual({item["origin"]["at_ms"] for item in snapshots}, {0})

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
