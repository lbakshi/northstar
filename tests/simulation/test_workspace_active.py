"""Selection must use measured evidence, not the evaluator's hidden scene."""
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from coordination.astra.perception import View, next_view
from coordination.astra.workspace import STALE_MS, Workspace
from sim.workspace.active import CASES, TARGET, VIEWS, run_case
from sim.workspace.scenario import PROFILE, observe


def target(step):
    return next(o for o in step["objects"] if o["id"] == TARGET)


class ActiveWorkspace(TestCase):
    def setUp(self):
        self.world = Workspace(PROFILE["workspace_id"], PROFILE["table_mm"])
        self.views = {name: View(name, **pose, **PROFILE["camera"])
                      for name, pose in VIEWS["candidates"].items()}

    def choose(self, now, names=("Right", "Wide", "Detail")):
        return next_view(self.world, TARGET, now, [self.views[k] for k in names])

    def test_observation_controls_choice_without_hidden_scene(self):
        rotated = run_case("Rotated")[1]
        still = run_case("Still")[1]
        self.assertNotEqual(rotated[1]["reference"], still[1]["reference"])
        self.assertEqual({k:v for k,v in rotated[1].items() if k != "reference"},
                         {k:v for k,v in still[1].items() if k != "reference"})
        self.assertEqual([s["view"] for s in still], ["Survey", "Close", "Detail"])
        self.assertEqual([s["request"] for s in rotated], [None, "Detail", "Wide", None])
        self.assertEqual(target(rotated[2])["seen_ms"], [0, 1000])
        self.assertEqual(target(rotated[3])["seen_ms"], [1500, 1500])
        self.assertEqual(still[-1]["projected_edge_mm"], 8)
        self.assertEqual(rotated[2]["projected_edge_mm"], 8)
        self.assertAlmostEqual(rotated[3]["projected_edge_mm"], -2.51, places=2)
        self.assertIn("Table edge · -2.5 mm", rotated[3]["checks"])
        self.assertNotIn("Reobserve · Fork A", rotated[3]["checks"])

    def test_no_reacquisition_leaves_estimate_unconfirmed(self):
        world, steps = run_case("Removed")
        self.assertEqual([s["view"] for s in steps], ["Survey", "Close", "Detail", "Wide"])
        last = steps[-1]
        self.assertIsNone(last["request"])
        self.assertEqual(last["reason"], "remembered")
        self.assertIn("Reobserve · Fork A", last["checks"])
        self.assertEqual(target(last)["seen_ms"], [0, 0])
        self.assertEqual(target(world.snapshot(STALE_MS))["status"], "stale")

    def test_incomplete_track_requests_survey_then_uses_only_relevant_views(self):
        self.world.observe(observe(PROFILE["objects"], "wrist", 0, **VIEWS["close"]))
        self.assertIn(TARGET, self.world.snapshot(0)["incomplete"])
        self.assertEqual(self.choose(0).reason, "incomplete")
        self.assertEqual(self.choose(0).view.name, "Wide")
        self.world.observe(observe(PROFILE["objects"], "wrist", 1, **VIEWS["survey"]))
        self.assertIsNone(self.choose(1).view)
        self.world.observe(observe(PROFILE["objects"], "wrist", 2, **VIEWS["close"]))
        self.assertIsNone(self.choose(2, ["Right"]).view)
        self.assertEqual(self.choose(2, ["Detail","Wide"]).view.name, "Detail")
        self.assertEqual(self.choose(2, ["Wide","Detail"]).view.name, "Detail")
        self.assertEqual(self.choose(2+STALE_MS).reason, "stale")
        self.assertEqual(self.choose(2+STALE_MS).view.name, "Detail")

    def test_low_quality_and_failed_prediction_do_not_count_as_confirmation(self):
        frame = observe(PROFILE["objects"], "wrist", 1, **VIEWS["survey"])
        for obj in frame["detections"]:
            obj["confidence"] = .4
        self.world.observe(frame)
        self.assertEqual(self.choose(1).reason, "weak")
        self.assertEqual(self.choose(1).view.name, "Detail")
        self.assertIsNone(self.choose(1, []).view)
        self.assertIn("Reobserve · Fork A", self.world.preview(TARGET, 1, [-8, 0, 0])["checks"])

    def test_timeline_replays_evidence_only(self):
        for case in CASES:
            world, steps = run_case(case)
            self.assertEqual(steps, run_case(case)[1])
            with TemporaryDirectory() as tmp:
                path = Path(tmp)/"timeline.json"
                world.save(path)
                self.assertEqual(json.loads(path.read_text())["frames"],
                                 [s["camera"] for s in steps])
                restored = Workspace.load(path, PROFILE["workspace_id"])
                for step in steps:
                    self.assertFalse(step["motion_permitted"])
                    self.assertTrue(step["simulation"])
                    self.assertEqual(step["at_ms"], step["camera"]["captured_ms"])
                    self.assertNotIn("reference", step["camera"])
                    self.assertNotIn("request", step["camera"])
                self.assertEqual(restored.snapshot(steps[-1]["at_ms"])["objects"], steps[-1]["objects"])

    def test_frustum_and_invalid_cameras(self):
        view = View("test", (0,0,100), 90, (200,100), 100)
        self.assertIsNone(view.sample((0,0,101)))
        self.assertIsNone(view.sample((0,100,0)))
        self.assertIsNone(view.sample((51,0,0)))
        self.assertAlmostEqual(view.sample((0,80,0))[0], 80)
        for args in [dict(focal_px=0), dict(size_px=[100,-1]), dict(yaw_deg=math.nan),
                     dict(camera_mm=[0,0,0])]:
            with self.assertRaises(ValueError):
                View("bad", **(VIEWS["survey"] | PROFILE["camera"] | args))
