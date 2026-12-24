"""End-to-end checks use the map's public observations, a virtual table and no hardware."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from coordination.astra.workspace import Workspace
from sim.workspace.scenario import PROFILE, observe, simulate


class WorkspaceScenario(TestCase):
    def test_replay_tracks_occlusion_proposals_and_lift(self):
        _, steps = simulate()
        self.assertEqual(steps, simulate()[1])
        self.assertEqual(len(steps), 9)
        self.assertTrue(all(s["simulation"] and not s["motion_permitted"] for s in steps))
        by_id = [{o["id"]: o for o in s["objects"]} for s in steps]
        self.assertTrue(all(set(objects) == set(by_id[0]) for objects in by_id))
        self.assertEqual(by_id[1]["Fork A"]["seen_ms"], [0, 450])
        self.assertIn("Table edge · -14.0 mm", steps[1]["checks"])
        self.assertIn("Possible overlap · Post", steps[2]["checks"])
        self.assertEqual(by_id[2]["Fork A"]["status"], "observed")
        self.assertEqual(by_id[5]["Fork A"]["status"], "stale")
        self.assertEqual([s["grip"] for s in steps[3:8]],
                         ["candidate", "held", "held", "slip", "released"])
        self.assertEqual(by_id[4]["Duck"]["a_mm"][2] - by_id[3]["Duck"]["a_mm"][2], 48)
        self.assertEqual(by_id[6]["Jaws"]["a_mm"][2] - by_id[6]["Duck"]["a_mm"][2], 24)
        for part in ("a_mm", "b_mm"):
            for first, last in zip(by_id[0]["Fork A"][part], by_id[-1]["Fork A"][part]):
                self.assertAlmostEqual(first, last)

    def test_camera_excludes_hidden_truth_and_previously_unseen_objects(self):
        frame = observe(PROFILE["objects"], "scout", 0, (190, 135, 108), 20)
        only, = frame["detections"]
        self.assertEqual(only["id"], "Fork A")
        self.assertIsNone(only["a_mm"])
        self.assertIsNotNone(only["b_mm"])
        self.assertEqual(observe(PROFILE["objects"], "scout", 1, (0,0,1), 0)["detections"], [])

    def test_one_carrier_three_independent_scouts_and_changed_mount(self):
        scene = Workspace(PROFILE["workspace_id"], PROFILE["table_mm"])
        for t, source in enumerate(["carrier", "scout-1", "scout-2", "scout-3", "scout-1"]):
            camera = (210+t*12, 165, 680-t*10)
            scene.observe(observe(PROFILE["objects"], source, t, camera, 27*t))
            state = scene.snapshot(t)
            self.assertEqual(len(state["objects"]), 5)
            truth = {o["id"]: o for o in PROFILE["objects"]}
            for obj in state["objects"]:
                self.assertEqual(obj["sources"], [source, source])
                for end in ("a_mm", "b_mm"):
                    for expected, measured in zip(truth[obj["id"]][end], obj[end]):
                        self.assertAlmostEqual(expected, measured)

    def test_cli_restarts_from_persisted_observations_without_a_service(self):
        with TemporaryDirectory() as tmp:
            cmd = [sys.executable, "-B", "-m", "sim.workspace"]
            def run(*args):
                return subprocess.run(cmd+list(args), text=True, capture_output=True,
                                      check=True, timeout=10).stdout
            steps = list(map(json.loads, run("--save", tmp).splitlines()))
            html = (Path(tmp)/"astra-replay.html").read_text()
            self.assertNotIn("__WORKSPACE_JSON__", html)
            self.assertNotIn("<script src", html)
            self.assertIn(steps[1]["title"], html)
            comparison = (Path(tmp)/"astra-active.html").read_text()
            self.assertIn("Active perception", comparison)
            self.assertNotIn("__WORKSPACE_JSON__", comparison)
            self.assertNotIn("<script src", comparison)
            saved = Path(tmp)/"workspace-v1.json"
            restored = json.loads(run("--inspect", saved, "--at-ms", "4200"))
            self.assertEqual(restored["objects"], steps[-1]["objects"])
            later = json.loads(run("--inspect", saved, "--at-ms", "6700"))
            self.assertTrue(all(o["status"] == "stale" and o["age_ms"] == 2500
                                for o in later["objects"]))
            self.assertFalse(later["motion_permitted"])
