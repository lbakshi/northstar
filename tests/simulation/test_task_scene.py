"""Offline mapping at goal, replica, process and observation boundaries."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from adapters.skydive.astra_guard import Guard
from adapters.skydive.astra_session import run_goal
from adapters.skydive.server import checked_scene
from adapters.skydive.task_scene import TaskScene, bench_store
from sim.so101.planning.filming import Rehearsal
from tests.simulation.test_astra_peer import sample, wrist_jpeg


STAMP = 1_700_000_000_000


def exposure(i, **kwargs):
    return sample(STAMP + 600 * i, measured=[2000, 2000-i*40, 2000-i*40, 2000, 2000, 2000],
                  **kwargs)


def grid(view):
    return [((view.eye + view.axes @ np.array([x, y, 400])).tolist(), [100, 110, 120])
            for x in range(-60, 61, 30) for y in range(-45, 46, 30)]


class SceneLifecycle(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.updates = []

    def scene(self):
        def publish(payload):
            self.updates.append(checked_scene(payload, payload["capture_ms"]))
            return True
        return TaskScene(physical=True, root=self.root, publish=publish)

    def test_automatic_reference_overlap_restart_return_and_deliberate_clear(self):
        scene = self.scene()
        first = scene.observe(exposure(0))
        self.assertEqual(first["reference_ms"], STAMP)
        self.assertEqual(first["point_count"], 0)
        points = grid(scene.geometry.view(exposure(1)))
        with patch("adapters.skydive.task_scene.triangulate_pair", return_value=points):
            a = scene.observe(exposure(1))
            b = scene.observe(exposure(2))
        self.assertEqual(a["recognition"], b["recognition"])
        self.assertEqual(b["recognition"]["status"], "learning")
        self.assertEqual(b["point_count"], 20)
        self.assertTrue(b["provisional_patches"])
        self.assertEqual(len(scene.library.heads()), 1)
        self.assertEqual(len(self.updates), 3)
        self.assertNotIn("jpeg", self.updates[-1])
        self.assertTrue(self.updates[-1]["patches"])
        self.assertTrue(b["possible_objects"])
        # Loading the scene in a fresh process cannot start a task or a pilot.
        script = ("import sys; from pathlib import Path; "
                  "from adapters.skydive.task_scene import TaskScene; "
                  "s=TaskScene(physical=True,root=Path(sys.argv[1])); "
                  "print(len(s.rows), s.last, s.publish)")
        result = subprocess.run([sys.executable, "-B", "-c", script, str(self.root)],
                                cwd=Path(__file__).resolve().parents[2], check=True,
                                capture_output=True, text=True)
        self.assertEqual(result.stdout.strip(), "20 None None")
        restored = self.scene()
        start = restored.observe(sample(STAMP + 30_000))
        self.assertEqual(start["point_count"], 20)
        self.assertEqual(start["matched_now"], 0)
        self.assertTrue(all(p["source"] == "historical_estimate" for p in start["sample"]))
        self.assertEqual(start["clearance"], "unknown")
        with patch("adapters.skydive.task_scene.triangulate_pair", return_value=points):
            again = restored.observe(dict(exposure(1), capture=STAMP+31_000, ms=STAMP+31_000))
        self.assertEqual(again["recognition"]["status"], "recognized")
        self.assertEqual(again["recognition"]["environment"], a["recognition"]["environment"])
        with patch.dict(os.environ, NORTHSTAR_WORKSPACE="another-bench"):
            self.assertEqual(self.scene().rows, [])
        rehearsal = TaskScene(physical=False, root=self.root, publish=self.fail)
        self.assertEqual(rehearsal.rows, [])
        self.assertIsNone(rehearsal.library)
        with patch("adapters.skydive.astra.STATE", self.root), patch.object(
                sys, "argv", ["task_scene", "--clear-saved-map"]):
            from adapters.skydive.task_scene import main
            main()
        self.assertEqual(self.scene().rows, [])
        self.assertEqual(bench_store(self.root).load(), [])

    def test_change_withdraws_geometry_and_never_proves_free_space(self):
        scene = self.scene()
        xyz, rgb = grid(scene.geometry.view(exposure(0)))[0]
        scene.store.save([[*xyz, *rgb, STAMP-1000]])
        scene = self.scene()
        self.assertEqual(scene.observe(exposure(0))["compatible_color_only"], 1)
        changed = scene.observe(sample(STAMP + 25000, jpeg=wrist_jpeg((0, 0, 255))))
        self.assertEqual(changed["point_count"], 0)
        self.assertEqual(changed["withdrawn_as_changed_or_occluded"], 1)
        self.assertEqual(changed["clearance"], "unknown")
        self.assertFalse(changed["motion_permitted"])
        self.assertEqual(self.updates[-1]["points"], [])
        self.assertEqual(self.scene().rows, [])

    def test_no_mutation_on_partial_or_ambiguous_return(self):
        scene = self.scene()
        points = grid(scene.geometry.view(exposure(1)))
        for env in ("a"*16, "b"*16):
            scene.library.save(env, [[*p, *rgb, STAMP-500] for p, rgb in points])
        before = scene.library.export()
        scene = self.scene()
        self.assertEqual(scene.rows, [])
        scene.observe(exposure(0))
        with patch("adapters.skydive.task_scene.triangulate_pair", side_effect=[points[:8], points]):
            self.assertEqual(scene.observe(exposure(1))["recognition"]["status"], "inconclusive")
            self.assertEqual(scene.observe(exposure(2))["recognition"]["status"], "inconclusive")
        self.assertEqual(scene.library.export(), before)

    def test_distinct_environment_requires_repeated_change_and_keeps_old_version(self):
        scene = self.scene()
        old = [[40*x, 40*y, 50, 100, 110, 120, STAMP-500] for x in range(5) for y in range(4)]
        earlier = scene.library.save("b"*16, old)
        changed = [([x + (0 if i in (0, 3, 16, 19) else 12), y, z], [r, g, b])
                   for i, (x, y, z, r, g, b, _) in enumerate(old)]
        scene = self.scene()
        scene.observe(exposure(0))
        with patch("adapters.skydive.task_scene.triangulate_pair", return_value=changed):
            self.assertIsNone(scene.observe(exposure(1))["recognition"]["environment"])
            self.assertEqual(len(scene.library.heads()), 1)
            second = scene.observe(exposure(2))["recognition"]
            self.assertEqual(second["status"], "distinct")
            self.assertEqual(second, scene.observe(exposure(3))["recognition"])
        self.assertEqual(len(scene.library.heads()), 2)
        self.assertEqual(scene.library.heads()["b"*16], (earlier, old))

    def test_bad_or_mismatched_pairs_cannot_seed_task(self):
        for invalid in (dict(exposure(0), simulation=True), dict(exposure(0), ms=STAMP-900),
                        dict(exposure(0), faults=[True]), dict(exposure(0), id="another-arm")):
            with self.assertRaises(ValueError):
                self.scene().observe(invalid)
        self.assertFalse(self.updates)


class ActiveView(unittest.TestCase):
    def exercise(self, goal, action="view", understood=False, cancel=False, public=False):
        self.arm = Rehearsal()
        self.seen = []
        self.jaws = self.arm.goals[5]
        with Guard() as guard:
            def model(prompt, jpeg, cancelled):
                data = json.loads(prompt.splitlines()[-1])
                obs = data["observation"]
                context = obs["relative_spatial_summary"]
                self.assertEqual(context["task_scene"]["capture_ms"], obs["capture_ms"])
                self.seen.append(context)
                if cancel:
                    guard.closed.set()
                selected = "done" if len(self.seen) > 1 else action
                delta = (context["viewpoint"] or {}).get("delta", [5, 0, 0, 0, 0, 0])
                return dict(observation_id=obs["observation_id"], action=selected,
                            delta=[0]*6 if selected == "done" else delta, reason="Check blue mark")
            return run_goal(self.arm, goal, 1, guard, model=model, announce=lambda _: None,
                            public_result=public, mapper=lambda _: dict(
                                status="mapped" if understood else "first_view",
                                tracked_features=20 if understood else 0))

    def test_missing_detail_gets_one_bounded_view_and_reassessment(self):
        for public in (False, True):
            result = self.exercise("Explore a second angle of the cap", public=public)
            self.assertEqual((result.outcome, result.moves), ("done", 1))
            self.assertEqual(self.arm.goals[5], self.jaws)
            self.assertEqual(len(self.seen), 2)
            self.assertEqual(self.seen[0]["task_scene"]["reference_ms"], 0)
            self.assertGreaterEqual(self.seen[1]["task_scene"]["camera_shift_mm"], 12)
            self.assertIsNone(self.seen[1]["viewpoint"])

    def test_sufficient_view_no_motion_and_no_grant_for_observation(self):
        self.assertEqual(self.exercise("Find cap", action="done", understood=True).moves, 0)
        self.assertIsNone(self.seen[0]["viewpoint"])
        self.assertEqual(self.exercise("Find cap", understood=True).outcome, "stopped")
        for action in ("view", "move"):
            result = self.exercise("Observe only. Describe the cap", action=action)
            self.assertEqual((result.outcome, self.arm.step), ("stopped", 0))
            self.assertIsNone(self.seen[0]["viewpoint"])

    def test_cancellation_before_extra_view(self):
        with self.assertRaises(InterruptedError):
            self.exercise("Explore a second angle", cancel=True)
        self.assertEqual(self.arm.step, 0)
