"""Image-only obstacle localization with the simulated wrist on the moving arm."""
from dataclasses import replace
from io import BytesIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from sim.so101.planning import run_scene
from sim.so101.planning.bench import Post, at_start, model_for, rollout
from sim.so101.planning.replay import WristReplay
from sim.so101.planning.wrist import LENS, WRIST, capture, locate, optics


class WristPlanningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames = []
        cls.rechecks = []

        def sample(model, data, phase):
            if phase == "recheck":
                cls.rechecks.append(round(data.time*1000))

        cls.crossing = run_scene("wrist", on_frame=cls.frames.append, sample=sample)

    def test_mount_matches_nominal_wrist_axes_and_measured_pose(self):
        model = model_for([])
        for pose in (WRIST["start_deg"], WRIST["goal_deg"]):
            data = at_start(model, pose).data
            eye, axes = optics(data)
            gripper = data.body("gripper")
            rotation = gripper.xmat.reshape(3, 3)
            np.testing.assert_allclose(rotation.T @ (eye - gripper.xpos*1000),
                                       [2.5, 65.745, -3.732], atol=1e-6)
            c, s = np.cos(np.radians(25)), np.sin(np.radians(25))
            np.testing.assert_allclose(rotation.T @ axes, [[1, 0, 0], [0, -c, -s], [0, s, -c]],
                                       atol=1e-6)

    def test_fresh_frames_drive_a_verified_detour(self):
        report = self.crossing
        self.assertEqual(report["reason"], "reached")
        self.assertFalse(report["motion_permitted"])
        self.assertLess(report["first_error_mm"], .5)
        self.assertIn(("gripper", "post-0"), report["direct_obstruction"]["pairs"])
        self.assertEqual(report["execution"]["contacts"], [])
        legs = report["execution"]["legs"]
        self.assertGreater(len(legs), 1)
        self.assertEqual([frame.at_ms for frame in self.frames],
                         [0] + [leg["at_ms"] for leg in legs[:-1]])
        self.assertEqual(self.rechecks, [frame.at_ms for frame in self.frames[1:]])
        self.assertNotEqual(self.frames[0].jpeg, self.frames[1].jpeg)
        for frame, view in zip(self.frames, report["views"], strict=True):
            self.assertEqual(frame.camera, LENS)
            self.assertEqual(frame.time_source, "synthetic")
            self.assertEqual(view["at_ms"], frame.at_ms)
            with Image.open(BytesIO(frame.jpeg)) as img:
                self.assertEqual(img.size, (800, 600))
            estimate = view["estimate"]
            self.assertAlmostEqual(estimate["x_mm"], 240, delta=.5)
            self.assertAlmostEqual(estimate["y_mm"], 43, delta=.5)
        np.testing.assert_allclose(report["views"][1]["measured_deg"], legs[0]["measured_deg"], atol=1e-5)
        self.assertGreater(report["posts"][0]["radius_mm"], WRIST["post_radius_mm"])
        # The unpadded world also detects an actual strike on the straight path.
        actual = model_for([Post(240, 43, 10, 70)])
        direct = rollout(actual, [WRIST["start_deg"], WRIST["goal_deg"]])
        self.assertEqual(direct["reason"], "contact")

    def test_layout_changes_path_and_only_pixels_supply_position(self):
        frames = []
        clear = run_scene("wrist-clear", on_frame=frames.append)
        self.assertEqual(clear["reason"], "reached")
        self.assertEqual(len(clear["route_deg"]), 2)
        self.assertLess(clear["first_error_mm"], .5)
        # Mislead the planner with the other layout's JPEG. Hidden geometry
        # cannot repair the estimate. The separate execution must flag contact.
        with patch("sim.so101.planning.wrist.capture", return_value=frames[0]):
            wrong = run_scene("wrist")
        self.assertEqual(wrong["route_deg"], clear["route_deg"])
        self.assertEqual(wrong["reason"], "contact")
        self.assertFalse(wrong["execution"]["legs"])

    def test_partial_marker_stops_after_the_first_leg(self):
        report = run_scene("wrist-occluded")
        self.assertEqual(report["reason"], "need_observation")
        self.assertEqual(len(report["execution"]["legs"]), 1)
        self.assertIn("Incomplete", report["views"][-1]["problem"])
        self.assertEqual(report["execution"]["contacts"], [])
        self.assertLess(report["execution"]["time_s"], report["preflight"]["time_s"])

    def test_changed_scene_at_waypoint_stops_the_remaining_route(self):
        def relocated(model, data):
            if not data.time:
                return self.frames[0]
            moved = at_start(model_for([Post(248, 43, 10, 70)]), np.degrees(data.qpos))
            moved.data.time = data.time
            return capture(moved.model, moved.data)

        with patch("sim.so101.planning.wrist.capture", side_effect=relocated):
            report = run_scene("wrist")
        self.assertEqual(report["reason"], "scene_changed")
        self.assertEqual(len(report["execution"]["legs"]), 1)

    def test_wrong_source_stale_or_corrupt_image_never_starts_a_route(self):
        frame = self.frames[0]
        for invalid in (replace(frame, camera=replace(LENS, camera_id="other")),
                        replace(frame, camera=replace(LENS, fx=LENS.fx+1)),
                        replace(frame, time_source="capture"), replace(frame, at_ms=1),
                        replace(frame, jpeg=b"\xff\xd8\xff\xd9")):
            with patch("sim.so101.planning.wrist.capture", return_value=invalid):
                report = run_scene("wrist")
            self.assertEqual(report["reason"], "need_observation")
            self.assertFalse(report["route_deg"])
            self.assertIsNone(report["execution"])
        with self.assertRaises(ValueError):
            locate(frame, [float("nan")]*6, 0)

    def test_hidden_marker_refuses_motion_and_saves_inspectable_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(__file__).resolve().parents[2] / "sim/so101/run-planner"
            output = Path(tmp) / "hidden.gif"
            process = subprocess.run([script, "wrist-hidden", "--save", tmp, "--pov", output], capture_output=True,
                                     text=True, timeout=30)
            self.assertEqual(process.returncode, 1, process.stderr)
            report = json.loads(process.stdout)
            self.assertEqual(report["reason"], "need_observation")
            self.assertIsNone(report["execution"])
            self.assertEqual(report, json.loads((Path(tmp)/"wrist-hidden.json").read_text()))
            self.assertTrue((Path(tmp)/"wrist-hidden-0.jpg").is_file())
            with Image.open(output) as image:
                self.assertEqual(image.n_frames, 1)

    def test_replay_renders_measured_motion_without_adding_decision_frames(self):
        replay = WristReplay()
        for frame in self.frames:
            replay.observe(frame)
        model = model_for([Post(240, 43, 10, 70)])
        arm = at_start(model, WRIST["start_deg"])
        replay.sample(model, arm.data, "start")
        arm.data.time = .040
        arm.data.qpos[0] = -.04
        replay.sample(model, arm.data, "ramp")
        arm.data.time = .602
        replay.sample(model, arm.data, "endpoint")
        arm.data.qpos[:] = np.radians(WRIST["goal_deg"])
        arm.data.time = 1.202
        replay.sample(model, arm.data, "endpoint")
        with tempfile.TemporaryDirectory() as tmp, patch(
                "sim.so101.planning.replay.capture", wraps=capture) as render:
            path = Path(tmp)/"route.gif"
            replay.save(path)
            self.assertEqual(render.call_count, 2)
            self.assertEqual(list(replay.decisions), [0, 602])
            self.assertAlmostEqual(replay.poses[40][0], -.04)
            with Image.open(path) as image:
                self.assertEqual(image.n_frames, 4)
                self.assertEqual(image.size, (800, 600))
                image.seek(2)
                self.assertGreater(image.convert("RGB").getpixel((100, 360))[0], 180)
