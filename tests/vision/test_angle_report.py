"""Offline feedback about why a camera survey requests another angle."""
from copy import deepcopy
import json
import unittest

from sim.workspace.camera_survey import PROFILE_PATH, challenge
from sim.workspace.exploration_scene import Scene
from sim.workspace.explore import CORE_GOAL, GOAL, replay, score


class AngleReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        profile = json.loads(PROFILE_PATH.read_text())
        cls.scene = Scene(254893745)
        cls.frames, cls.summary = challenge(cls.scene, profile, "scene_change", budget=4)

    def test_incomplete_scan_reports_observable_shortfalls(self):
        summary = self.summary
        final = self.frames[-1]
        self.assertEqual(summary["reason"], "budget_exhausted")
        self.assertEqual(summary["cells_needed"], max(0, GOAL-summary["cells"]))
        self.assertEqual(summary["core_needed"], max(0, CORE_GOAL-summary["core"]))
        self.assertEqual(summary["unresolved"], final["review"]["unresolved"])
        self.assertGreater(summary["unresolved"], 0)
        self.assertEqual(len(summary["open_groups"]), summary["unresolved"])
        for group in summary["open_groups"]:
            self.assertGreaterEqual(group["required"], 6)
            self.assertGreaterEqual(min(group["best_prior"], group["best_shifted"]), 0)
        self.assertEqual(summary["recheck_steps"], sum(
            f["survey"]["reason"] in ("recheck_change", "recheck_camera")
            and f["survey"]["direction"] is not None for f in self.frames))
        self.assertEqual(score(self.scene.shifted(.35, .18), self.frames), summary)

    def test_replay_explains_pending_groups_without_future_evidence(self):
        recheck = next(f for f in self.frames if f["survey"]["reason"] == "recheck_change"
                       and f["survey"]["direction"] is not None)
        self.assertGreater(recheck["survey"]["predicted_groups"], 0)
        self.assertGreater(recheck["survey"]["stable_matches"], 0)
        html = replay(254893745, self.frames, self.summary)
        views, _ = json.JSONDecoder().raw_decode(html.split("const demo = ", 1)[1])
        paired = next(f for f in views if f["at_ms"] == recheck["at_ms"]
                      and f["camera_id"] == "wrist")
        self.assertTrue(paired["view_advice"].startswith("Move "))
        self.assertIn(
            f"could check {recheck['survey']['predicted_groups']} open landmark groups",
            paired["view_advice"])
        self.assertIn(
            f"About {recheck['survey']['stable_matches']} stable points may remain in view",
            paired["view_advice"])
        self.assertNotIn("After stopping", paired["view_advice"])
        last = views[-1]["view_advice"]
        self.assertTrue(last.startswith("Stop ·"))
        self.assertIn(f"Still need {self.summary['cells_needed']} covered", last)
        self.assertIn(f"{self.summary['unresolved']} landmark groups remain open", last)
        self.assertIn("matches in one view", last)

    def test_predictions_tolerate_missing_fields_and_do_not_claim_success(self):
        frames = deepcopy(self.frames)
        recheck = next(f for f in frames if f["survey"]["reason"] == "recheck_change"
                       and f["survey"]["direction"] is not None)
        recheck["survey"].update(predicted_groups=0, stable_matches=0)
        html = replay(254893745, frames, self.summary)
        views, _ = json.JSONDecoder().raw_decode(html.split("const demo = ", 1)[1])
        note = next(f["view_advice"] for f in views if f["at_ms"] == recheck["at_ms"]
                    and f["camera_id"] == "wrist")
        self.assertIn("No open group is predicted", note)
        self.assertNotIn("will resolve", note)


if __name__ == "__main__":
    unittest.main()
