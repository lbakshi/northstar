"""Advisory map tests. All points, clocks and sources are synthetic."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from coordination.astra.workspace import Workspace


def item(key="fork", a=(20, 50, 5), b=(120, 50, 5), kind="fork", quality=.9):
    # Camera at z=200 looking down the table's -Z axis.
    def local(p):
        if p is not None:
            return [p[0], -p[1], 200-p[2]]
    return dict(id=key, kind=kind, a_mm=local(a), b_mm=local(b), radius_mm=5, confidence=quality)


def view(t, *items, grasp=None):
    return dict(simulation=True, frame="table_z_up_mm", workspace_id="test", vehicle_id="wrist",
                captured_ms=t, camera_mm=[0, 0, 200], camera_to_table=[[1,0,0],[0,-1,0],[0,0,-1]],
                detections=list(items), grasp=grasp)


class MapTest(TestCase):
    def setUp(self):
        self.scene = Workspace("test", [0, 0, 300, 200])

    def test_registered_views_and_endpoint_age(self):
        self.scene.observe(view(100, item()))
        # Camera turned a quarter turn and moved. Only see tines at the same place.
        tines = item(a=None) | dict(b_mm=[20, 110, 145])
        self.scene.observe(view(600, tines) | dict(vehicle_id="scout-1", camera_mm=[10, 30, 150],
                           camera_to_table=[[0,1,0],[1,0,0],[0,0,-1]]))
        obj, = self.scene.snapshot(600)["objects"]
        self.assertEqual((obj["a_mm"], obj["b_mm"]), ((20, 50, 5), (120, 50, 5)))
        self.assertEqual(obj["status"], "remembered")
        self.assertEqual(obj["sources"], ["wrist", "scout-1"])
        self.assertEqual(obj["seen_ms"], [100, 600])
        self.assertLess(obj["confidence"], .9)
        self.assertEqual(obj["age_ms"], 500)
        self.scene.observe(view(700))
        self.assertEqual(self.scene.snapshot(2100)["objects"][0]["status"], "stale")
        self.assertAlmostEqual(self.scene.snapshot(2100)["objects"][0]["confidence"], .45)
        self.scene.observe(view(2200, item(a=(70, 50, 5))))
        obj, = self.scene.snapshot(2200)["objects"]
        self.assertEqual((obj["status"], obj["a_mm"], obj["confidence"]), ("observed", (70, 50, 5), .9))

    def test_never_invent_hidden_end(self):
        self.scene.observe(view(0, item(a=None)))
        scene = self.scene.snapshot(0)
        self.assertEqual(scene["objects"], [])
        self.assertEqual(scene["incomplete"], ["fork"])
        report = self.scene.preview("fork", 0, [0, 0, 0])
        self.assertIsNone(report["edge_mm"])
        self.assertIn("Reobserve · fork", report["checks"])
        self.assertFalse(report["motion_permitted"])

    def test_hidden_handle_controls_edge_check_and_preview_does_not_move_it(self):
        self.scene.observe(view(0, item()))
        self.scene.observe(view(200, item(a=None)))
        before = self.scene.snapshot(200)
        report = self.scene.preview("fork", 200, [-25, 0, 0])
        self.assertEqual(report["edge_mm"], -10)
        self.assertIn("Reobserve · fork", report["checks"])
        self.assertIn("Table edge · -10.0 mm", report["checks"])
        self.assertEqual(before, self.scene.snapshot(200))
        self.assertFalse(report["motion_permitted"])

    def test_rotation_catches_intermediate_edge_excursion(self):
        # Both end poses fit within the table. A half turn sweeps the handle below y=0.
        self.scene.observe(view(0, item(a=(40, 50, 5), b=(140, 50, 5))))
        result = self.scene.preview("fork", 0, [0,0,0], yaw_deg=180, pivot_mm=(140, 50, 5))
        self.assertLessEqual(result["edge_mm"], -55)
        self.assertGreater(result["edge_mm"], -56)

    def test_obstacle_midway_and_vertical_separation(self):
        base = item("post", (70, 100, 5), (70, 100, 30), "obstacle")
        self.scene.observe(view(0, item(), base))
        check = self.scene.preview("fork", 0, [0, 100, 0])
        self.assertEqual(check["checks"], ["Possible overlap · post"])
        self.scene.observe(view(100, item(a=(20, 50, 60), b=(120, 50, 60))))
        above = self.scene.preview("fork", 100, [0, 100, 0])
        self.assertEqual(above["checks"], [])
        self.assertFalse(above["motion_permitted"])
        self.assertIn("Below tabletop", self.scene.preview("fork", 100, [0, 0, -60])["checks"])

    def test_malformed_or_late_observation_never_partially_updates(self):
        initial = view(100, item())
        self.scene.observe(initial)
        original = self.scene.snapshot(100)
        for change in (dict(simulation=False), dict(simulation=1), dict(frame="camera"),
                       dict(workspace_id="another"), dict(vehicle_id=""), dict(extra=True),
                       dict(captured_ms=99), dict(captured_ms=100), dict(captured_ms=True),
                       dict(camera_mm=[0, 1, float("inf")]), dict(camera_mm=[0, False, 1]),
                       dict(camera_to_table=[[1,0,0],[0,1,0],[0,0,-1]]),
                       dict(camera_to_table=[[1,0,0],[1,1,0],[0,0,1]]),
                       dict(detections=[item(), item()]), dict(detections=[item(a=None, b=None)]),
                       dict(detections=[item("new"), item(kind="duck")]),
                       dict(detections=[item(quality=float("nan"))]), dict(detections=[item(quality=1.1)]),
                       dict(detections=[item() | dict(radius_mm=-1)]),
                       dict(detections=[item() | dict(a_mm=[0, 0, -1])])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.scene.observe(view(200, item("new")) | change)
            self.assertEqual(original, self.scene.snapshot(100))
        with self.assertRaises(ValueError):
            self.scene.snapshot(99)
        with self.assertRaises(ValueError):
            self.scene.preview("fork", 100, [0, 0, float("nan")])

    def test_save_reload_preserves_memory_rejects_corrupt_history(self):
        frame = view(10, item())
        self.scene.observe(frame)
        frame["detections"].clear()
        self.scene.observe(view(20))
        with TemporaryDirectory() as root:
            path = Path(root)/"scene.json"
            self.scene.save(path)
            restored = Workspace.load(path, "test")
            self.assertEqual(restored.snapshot(21), self.scene.snapshot(21))
            self.assertEqual(restored.snapshot(21)["objects"][0]["age_ms"], 11)
            with self.assertRaises(ValueError):
                restored.observe(view(20))
            with self.assertRaises(ValueError):
                Workspace.load(path, "wrong")
            original = json.loads(path.read_text())
            for invalid in (original | dict(version=2), original | dict(simulation=False),
                            original | dict(frames=list(reversed(original["frames"])))):
                path.write_text(json.dumps(invalid))
                with self.assertRaises(ValueError):
                    Workspace.load(path, "test")

    def observe_grip(self, t, jaw, target, *, closed=True, quality=.95):
        gripper = item("tool", jaw, jaw, "gripper")
        things = [gripper]
        if target:
            things.append(item("duck", target, target, "duck", quality))
        self.scene.observe(view(t, *things, grasp=dict(gripper_id="tool", target_id="duck", closed=closed)))
        return self.scene.snapshot(t)["grip"]

    def test_grip_requires_paired_motion_and_detects_divergence(self):
        down, up = (45, 50, 5), (45, 50, 50)
        self.assertEqual(self.observe_grip(0, down, down), "candidate")
        self.assertEqual(self.observe_grip(100, down, down), "candidate")
        self.assertEqual(self.observe_grip(200, up, up), "held")
        self.assertEqual(self.scene.snapshot(201)["grip"], "unknown")
        self.assertEqual(self.observe_grip(300, up, (45, 50, 42)), "slip")
        self.assertEqual(self.observe_grip(400, up, down), "unknown")
        self.assertEqual(self.observe_grip(500, down, down, closed=False), "released")

    def test_no_grip_claim_through_missing_views_low_quality_or_long_gap(self):
        down, up = (45, 50, 5), (45, 50, 50)
        self.assertEqual(self.observe_grip(0, down, down), "candidate")
        self.assertEqual(self.observe_grip(100, up, None), "unknown")
        self.assertEqual(self.observe_grip(200, up, up), "candidate")
        self.assertEqual(self.observe_grip(300, down, down, quality=.2), "unknown")
        self.assertEqual(self.observe_grip(400, down, down), "candidate")
        self.assertEqual(self.observe_grip(3400, up, up), "candidate")
