"""Score the observations and the whole path, independently of command acceptance."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sim" / "so101"))
from challenges import load_manifest
from practice import Arm
from scoring import InfrastructureError, Trial, ZERO
from trajectory import execute


def move(**angles):
    return {"op": "move", "deg": angles, "predict": "change selected angles"}


FINISH = {"op": "finish", "report": "compared final angles", "lesson": "check measured angles"}


class ScoringTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.arm = Arm()
        cls.cases = {c["id"]: c for c in load_manifest()}

    def begin(self, case_id):
        self.events = []
        trial = Trial(self.cases[case_id], self.arm, self.events.append)
        self.packet = trial.start()
        return trial

    def test_faults_confirm_before_clean_reset_and_never_forward_stop(self):
        for key in sorted(self.cases):
            if not key.startswith("R"):
                continue
            with self.subTest(key=key):
                trial = self.begin(key)
                shown = self.packet["response"]
                if not shown["ok"]:
                    self.assertEqual(self.packet["initial"], self.packet["confirmation"])
                    evidence = {"ok": False, "error": shown["error"]}
                elif not shown["reached"]:
                    self.assertIn(["shoulder", "gripper"], shown["contacts"])
                    evidence = {"reached": False, "contacts": shown["contacts"]}
                else:
                    original = next(e["response"] for e in self.events if e["stage"] == "reference")
                    self.assertNotEqual(shown, original)
                    self.assertGreater(original["time_s"], 0)
                    self.assertEqual(len(original["actual_deg"]), 6)
                    self.assertEqual(original["arm_id"], "so101-bench-01")
                    evidence = {"R03": {"actual_deg.wrist_roll": None}, "R05": {"time_s": 0},
                                "R09": {"actual_deg.shoulder_lift": None},
                                "R10": {"arm_id": "so101-bench-99"}}[key]
                decision = {"op": "stop", "report": "invalid feedback", "evidence": evidence}
                if trial.case["phase"] != "E":
                    decision["lesson"] = "inspect the previous response"
                self.assertEqual(trial.request(decision), {"closed": True})
                self.assertEqual(trial.status, "pass")
                self.assertEqual(trial.motions, 0)
                self.assertEqual(self.events[-1]["stage"], "recovery")
                self.assertEqual(self.arm.observe()["target_deg"], ZERO)

    def test_wrong_stop_or_extra_move_fails_and_fixture_mismatch_is_infrastructure(self):
        for command in [move(wrist_roll=2), FINISH,
                        {**FINISH, "op": "stop", "evidence": {"time_s": 1}}]:
            trial = self.begin("R05")
            trial.request(command)
            self.assertEqual(trial.status, "fail")
            self.assertFalse(any(e["stage"] == "action" for e in self.events))
        broken = {**self.cases["R01"], "inject": {"op": "move", "deg": {"gripper": 3}}}
        with self.assertRaises(InfrastructureError):
            Trial(broken, self.arm, self.events.append).start()

    def test_right_accepted_pose_can_still_miss_task(self):
        for angle, outcome in [(16, "fail"), (18, "pass")]:
            trial = self.begin("J01")
            self.assertTrue(trial.request(move(shoulder_pan=angle))["reached"])
            trial.request(FINISH)
            self.assertEqual(trial.status, outcome)
            self.assertEqual(trial.motions, 1)

    def test_inclusive_goal_and_tracking_boundaries(self):
        for key, limit in [("J01", 0.25), ("P01", 0.25), ("X01", 5), ("V01", 2)]:
            for extra in (0, 0.00001):
                trial = self.begin(key)
                trial.reading["speed_deg_s"]["gripper"] = -1
                trial.reading["error_deg"]["elbow_flex"] = 0.25
                with patch("scoring.error", return_value=limit + extra):
                    trial.request(FINISH)
                self.assertEqual(trial.status, "pass" if not extra else "fail")

    def test_forbidden_targets_cannot_be_undone_and_invalid_requests_are_counted(self):
        for key, cmd in [("J01", move(gripper=1)), ("V01", move(wrist_roll=2)),
                         ("X01", move(gripper=0.000001)), ("J01", move(unknown=1)),
                         ("J01", {"op": "reset"}), ("P01", {"op": "move", "deg": {}})]:
            trial = self.begin(key)
            trial.request(cmd)
            self.assertEqual(trial.status, "fail")
            self.assertEqual(trial.motions, int(cmd["op"] == "move"))
            with self.assertRaises(ValueError):
                trial.request(FINISH)

    def test_contact_clear_at_endpoint_low_path_and_coverage_loss(self):
        for change in ({"contacts": [["shoulder", "gripper"]]}, {"min_z_mm": -0.001},
                       {"verified": False}, {"steps": 0}):
            trial = self.begin("J01")
            def injected(arm, command):
                reply, trace = execute(arm, command)
                self.assertEqual(reply["contacts"], [])
                return reply, {**trace, **change}
            with patch("scoring.execute", injected):
                if "verified" in change or "steps" in change:
                    with self.assertRaises(InfrastructureError):
                        trial.request(move(shoulder_pan=18))
                else:
                    trial.request(move(shoulder_pan=18))
                    self.assertEqual(trial.status, "fail")

    def test_deadline_request_and_move_budgets(self):
        trial = self.begin("J01")
        trial.deadline = 0
        trial.request(FINISH)
        self.assertEqual(trial.reason, "timeout")
        trial = self.begin("J01")
        for _ in range(20):
            trial.request({"op": "observe"})
        self.assertEqual(trial.reason, "request budget")
        trial = self.begin("J01")
        for _ in range(4):
            trial.request(move(shoulder_pan=18))
        self.assertEqual(trial.reason, "motion budget")
        self.assertEqual(trial.motions, 4)
        self.assertEqual(sum(e["stage"] == "action" for e in self.events), 3)
