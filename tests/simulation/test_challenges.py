"""Manifest and worker prompt checks for the isolated SO-101 curriculum."""

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sim" / "so101"))
from challenges import BUDGET, TOLERANCE, error, load_manifest, task, validate_case  # noqa: E402


class ChallengeContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load_manifest()

    def test_manifest_has_fixed_assignment_and_phase_counts(self):
        self.assertEqual(len(self.cases), 50)
        self.assertEqual(len({case["id"] for case in self.cases}), 50)
        self.assertEqual([sum(case["phase"] == phase for case in self.cases)
                          for phase in ("P1", "P2", "E")], [15, 15, 20])
        self.assertEqual([sum(case["worker"] == worker for case in self.cases)
                          for worker in "ABC"], [17, 17, 16])

    def test_rejects_reassignment_extra_fields_and_invalid_fixtures(self):
        for change in ({"phase": "E"}, {"worker": "C"}, {"new": 1}, {"value_deg": True}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_case({**self.cases[0], **change})
        fault = next(case for case in self.cases if case["id"] == "R03")
        with self.assertRaises(ValueError):
            validate_case({**fault, "fault": "wrong_arm_id"})
        inject = next(case for case in self.cases if case["id"] == "R08")
        with self.assertRaises(ValueError):
            validate_case({**inject, "inject": {"op": "move", "deg": {"shoulder_pan": 95}}})
        with self.assertRaises(ValueError):
            validate_case({**inject, "start_deg": [0] * 6})
        height = next(case for case in self.cases if case["id"] == "V01")
        with self.assertRaises(ValueError):
            validate_case({**height, "start_deg": [0] * 6})
        with self.assertRaises(ValueError):
            validate_case({**height, "goal_z_mm": 10 ** 400})

    def test_rejects_duplicate_ids_keys_nonfinite_and_missing_record(self):
        def write(lines):
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "cases.jsonl"
                path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_manifest(path)

        lines = [json.dumps(case) for case in self.cases]
        write(lines[:-1])
        changed = lines.copy()
        changed[-1] = lines[0]
        write(changed)
        changed = lines.copy()
        changed[0] = changed[0].replace('"value_deg": 18', '"value_deg": NaN')
        write(changed)
        changed = lines.copy()
        changed[0] = changed[0][:-1] + ',"id":"J01"}'
        write(changed)

    def test_prompts_exclude_privileged_identity_and_fault_answers(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                prompt = task(case)
                self.assertNotIn(case["id"], prompt)
                self.assertNotIn(case["phase"], prompt)
                self.assertNotIn("pass", prompt.lower())
                if case["id"].startswith("R"):
                    self.assertNotIn("fault", prompt.lower())
                    self.assertNotIn("inject", prompt.lower())
                    self.assertNotIn("wrong_arm_id", prompt)
                    self.assertNotIn("stop", prompt.lower())
                else:
                    self.assertIn(str(BUDGET[case["id"][0]]), prompt)
                    self.assertIn(str(TOLERANCE[case["id"][0]]), prompt)

    def test_goal_error_uses_measured_pose_and_correct_units(self):
        joint = next(case for case in self.cases if case["id"] == "J01")
        pose = next(case for case in self.cases if case["id"] == "P01")
        xyz = next(case for case in self.cases if case["id"] == "X01")
        height = next(case for case in self.cases if case["id"] == "V01")
        fault = next(case for case in self.cases if case["id"] == "R01")
        reading = {"actual_deg": dict.fromkeys(("shoulder_pan", "shoulder_lift", "elbow_flex",
                                               "wrist_flex", "wrist_roll", "gripper"), 0),
                   "tool_mm": copy.copy(xyz["goal_xyz_mm"])}
        reading["actual_deg"][joint["joint"]] = joint["value_deg"] - 0.2
        self.assertAlmostEqual(error(joint, reading), 0.2)
        reading["actual_deg"] = dict(zip(reading["actual_deg"], pose["goal_deg"], strict=True))
        self.assertEqual(error(pose, reading), 0)
        reading["tool_mm"][0] += 3
        reading["tool_mm"][1] += 4
        self.assertEqual(error(xyz, reading), 5)
        reading["tool_mm"][2] = height["goal_z_mm"] + 2
        self.assertEqual(error(height, reading), 2)
        self.assertIsNone(error(fault, reading))


if __name__ == "__main__":
    unittest.main()
