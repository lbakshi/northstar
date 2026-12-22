"""Black-box checks for the simulation-only SO-101 command session."""

import json
import math
from pathlib import Path
import subprocess
import sys
import unittest


REPO = Path(__file__).resolve().parents[2]
PRACTICE = REPO / "sim" / "so101" / "practice.py"
JOINTS = (
    "shoulder_pan",
    "shoulder_lift",
    "elbow_flex",
    "wrist_flex",
    "wrist_roll",
    "gripper",
)


def session(*commands):
    """Send a complete session, preserving malformed lines for recovery tests."""
    lines = [item if isinstance(item, str) else json.dumps(item) for item in commands]
    result = subprocess.run(
        [sys.executable, str(PRACTICE), "session"],
        input="\n".join(lines) + "\n",
        text=True,
        capture_output=True,
        timeout=30,
        cwd=REPO,
        check=False,
    )
    if result.returncode:
        raise AssertionError(f"session exited {result.returncode}: {result.stderr}")
    output = result.stdout.splitlines()
    if len(output) != len(lines):
        raise AssertionError(f"expected {len(lines)} responses, received {len(output)}: {result.stdout}")
    return [json.loads(line) for line in output]


class PracticeSessionTest(unittest.TestCase):
    def assert_observation(self, reading):
        self.assertTrue(reading["ok"])
        self.assertIs(reading["simulation"], True)
        self.assertEqual(set(reading["target_deg"]), set(JOINTS))
        self.assertEqual(set(reading["actual_deg"]), set(JOINTS))
        self.assertEqual(set(reading["error_deg"]), set(JOINTS))
        self.assertEqual(len(reading["tool_mm"]), 3)
        self.assertEqual(len(reading["tool_quat_wxyz"]), 4)
        self.assertIsInstance(reading["reached"], bool)
        self.assertTrue(math.isfinite(reading["time_s"]))
        for group in ("target_deg", "actual_deg", "error_deg"):
            for value in reading[group].values():
                self.assertTrue(math.isfinite(value))
        for group in ("tool_mm", "tool_quat_wxyz"):
            for value in reading[group]:
                self.assertTrue(math.isfinite(value))
        self.assertAlmostEqual(sum(x * x for x in reading["tool_quat_wxyz"]), 1, delta=0.01)
        for joint in JOINTS:
            self.assertAlmostEqual(
                reading["error_deg"][joint],
                reading["target_deg"][joint] - reading["actual_deg"][joint],
                delta=0.01,
            )

    def test_individual_joints_move_and_report_measured_pose(self):
        commands = [{"op": "observe"}]
        commands.extend({"op": "move", "deg": {joint: 5}} for joint in JOINTS)
        readings = session(*commands)
        for reading in readings:
            self.assert_observation(reading)
        self.assertEqual(readings[0]["time_s"], 0)
        for index, joint in enumerate(JOINTS, start=1):
            self.assertGreater(readings[index]["time_s"], readings[index - 1]["time_s"])
            self.assertAlmostEqual(readings[index]["target_deg"][joint], 5, delta=0.01)
            self.assertAlmostEqual(readings[index]["actual_deg"][joint], 5, delta=1)
        self.assertNotEqual(readings[0]["tool_mm"], readings[-1]["tool_mm"])

    def test_demo_articulates_each_joint_then_reaches_high_low_and_neutral(self):
        result = subprocess.run(
            [sys.executable, str(PRACTICE), "demo"],
            text=True, capture_output=True, timeout=30, check=True,
        )
        readings = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(len(readings), 9)
        previous = dict.fromkeys(JOINTS, 0)
        time = 0
        for reading in readings:
            self.assert_observation(reading)
            self.assertTrue(reading["reached"])
            self.assertFalse(reading["contacts"])
            self.assertLessEqual(max(map(abs, reading["error_deg"].values())), 0.25)
            self.assertGreater(reading["time_s"], time)
            time = reading["time_s"]
        for joint, reading in zip(JOINTS, readings[:6], strict=True):
            target = reading["target_deg"]
            self.assertEqual([j for j in JOINTS if target[j] != previous[j]], [joint])
            self.assertAlmostEqual(reading["actual_deg"][joint], target[joint], delta=0.25)
            previous = target
        high, low, neutral = readings[-3:]
        self.assertGreater(high["tool_mm"][2] - low["tool_mm"][2], 250)
        self.assertEqual(neutral["target_deg"], dict.fromkeys(JOINTS, 0))
        self.assertLess(max(map(abs, neutral["actual_deg"].values())), 0.25)

    def test_multiple_joints_relative_steps_observation_and_reset(self):
        initial, move, nudge, observe, reset = session(
            {"op": "observe"},
            {"op": "move", "deg": {"shoulder_pan": 10, "elbow_flex": -8, "gripper": 12}},
            {"op": "nudge", "deg": {"shoulder_pan": -3, "wrist_roll": 6}},
            {"op": "observe"},
            {"op": "reset"},
        )
        for reading in (initial, move, nudge, observe, reset):
            self.assert_observation(reading)
        self.assertEqual(initial["time_s"], 0)
        self.assertNotEqual(initial["tool_mm"], move["tool_mm"])
        self.assertGreater(nudge["time_s"], move["time_s"])
        for joint, expected in {"shoulder_pan": 10, "elbow_flex": -8, "gripper": 12}.items():
            self.assertAlmostEqual(move["target_deg"][joint], expected, delta=0.01)
        for joint, expected in {"shoulder_pan": 7, "elbow_flex": -8, "wrist_roll": 6, "gripper": 12}.items():
            self.assertAlmostEqual(nudge["target_deg"][joint], expected, delta=0.01)
        self.assertEqual(observe["target_deg"], nudge["target_deg"])
        self.assertEqual(observe["time_s"], nudge["time_s"])
        self.assertEqual(reset["target_deg"], initial["target_deg"])
        self.assertEqual(reset["actual_deg"], initial["actual_deg"])
        self.assertEqual(reset["tool_mm"], initial["tool_mm"])

    def test_invalid_commands_are_atomic_and_session_recovers(self):
        before, *responses = session(
            {"op": "observe"},
            {"op": "move", "deg": {"shoulder_pan": 5, "missing_joint": 2}},
            {"op": "move", "deg": {"shoulder_pan": 5}, "extra": 1},
            {"op": "move", "deg": {"shoulder_pan": True}},
            '{"op":"move","deg":{"shoulder_pan":NaN}}',
            {"op": "move", "deg": {}},
            {"op": "move", "deg": {"shoulder_pan": 360}},
            '{"op":"move","deg":{"gripper":5,"gripper":10}}',
            {"op": "reset", "deg": {}},
            {"op": "hardware"},
            [],
            "{broken",
            {"op": "observe"},
            {"op": "move", "deg": {"shoulder_pan": 5}},
        )
        invalid = responses[:-2]
        after, valid = responses[-2:]
        self.assertEqual(len(invalid), 11)
        for reading in invalid:
            self.assertIs(reading["ok"], False)
            self.assertIsInstance(reading["error"], str)
            self.assertTrue(reading["error"])
        self.assertEqual(after["time_s"], before["time_s"])
        self.assertEqual(after["target_deg"], before["target_deg"])
        self.assertEqual(after["actual_deg"], before["actual_deg"])
        self.assert_observation(valid)
        self.assertAlmostEqual(valid["target_deg"]["shoulder_pan"], 5, delta=0.01)

    def test_limit_applies_to_final_target_and_rejects_the_whole_move(self):
        initial, = session({"op": "observe"})
        low, high = initial["limits_deg"]["gripper"]
        edge, rejected, after, returned = session(
            {"op": "move", "deg": {"gripper": high}},
            {"op": "nudge", "deg": {"wrist_roll": 10, "gripper": 0.001}},
            {"op": "observe"},
            {"op": "nudge", "deg": {"gripper": low - high}},
        )
        self.assertTrue(edge["reached"])
        self.assertFalse(rejected["ok"])
        for key in ("time_s", "actual_deg", "target_deg", "tool_mm"):
            self.assertEqual(after[key], edge[key])
        self.assertAlmostEqual(returned["target_deg"]["gripper"], low)

    def test_self_contact_distinguishes_an_accepted_request_from_a_reached_pose(self):
        # In the upright model the gripper hits the shoulder before full elbow flexion.
        blocked, recovered = session(
            {"op": "move", "deg": {"elbow_flex": 96}},
            {"op": "move", "deg": {"elbow_flex": 0}},
        )
        self.assertTrue(blocked["ok"])
        self.assertFalse(blocked["reached"])
        self.assertGreater(blocked["error_deg"]["elbow_flex"], 1)
        self.assertIn({"shoulder", "gripper"}, [set(pair) for pair in blocked["contacts"]])
        self.assertTrue(recovered["reached"])
        self.assertFalse(recovered["contacts"])


if __name__ == "__main__":
    unittest.main()
