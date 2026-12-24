import unittest
from copy import deepcopy
from unittest.mock import patch
from adapters.hardware import so101, so101_observe as obs
from test_so101 import registers


class PoseChecks(unittest.TestCase):
    def setUp(self):
        self.arm = so101.reference()
        self.rows = {name: dict(dict.fromkeys(so101.RAM, 0), position_counts=1378,
                      torque=0, temperature_c=32, voltage_decivolts=127, current_raw=0)
                     for name in so101.JOINTS}
        self.rows["gripper"]["goal_counts"] = 1383

    @patch.object(so101, "inspect_joint", return_value=[])
    def test_goal_is_not_position(self, _):
        summary = obs.summarize(self.arm, [self.rows]*6)
        self.assertEqual(summary["planning_origin_counts"]["gripper"], 1378)
        self.assertEqual(summary["goals"]["gripper"]["gap_counts"], 5)
        self.assertEqual(summary["goals"]["shoulder_pan"]["state"], "unset")
        self.assertFalse(summary["motion_permitted"])

    @patch.object(so101, "inspect_joint", return_value=[])
    def test_in_range_temperature_changes(self, _):
        samples = [dict(self.rows, gripper=dict(self.rows["gripper"], temperature_c=t))
                   for t in (31, 44, 31, 39, 50, 59)]
        self.assertEqual(obs.summarize(self.arm, samples)["issues"], [])

    @patch.object(so101, "inspect_joint", return_value=[])
    def test_unstable_capture(self, _):
        for key, value in (("position_counts", 1381), ("temperature_c", 60), ("temperature_c", 4), ("goal_counts", 1382)):
            other = dict(self.rows, gripper=dict(self.rows["gripper"], **{key: value}))
            self.assertIsNone(obs.summarize(self.arm, [self.rows, other])["planning_origin_counts"])

    @patch.object(so101, "inspect_joint", return_value=["fault"])
    def test_fault(self, _):
        self.assertIsNone(obs.summarize(self.arm, [self.rows])["planning_origin_counts"])

    def test_real_validation_keeps_stationary_unset_and_stale_goals_separate(self):
        rows = {name: so101.decode(registers(self.arm, index))
                for index, name in enumerate(so101.JOINTS, 1)}
        for name in so101.JOINTS[:-1]:
            rows[name]["goal_counts"] = 0
        rows["gripper"]["goal_counts"] = 2052
        summary = obs.summarize(self.arm, [deepcopy(rows) for _ in range(6)])
        self.assertEqual(summary["issues"], [])
        self.assertEqual(summary["goals"]["shoulder_pan"],
                         {"stored_counts": 0, "gap_counts": None, "state": "unset"})
        self.assertEqual(summary["goals"]["gripper"]["gap_counts"], 5)
        self.assertEqual(summary["goals"]["gripper"]["state"], "stale")
        self.assertEqual(summary["planning_origin_counts"]["gripper"], 2047)
        self.assertFalse(summary["motion_permitted"])

        for change in (dict(position_counts=2048), dict(goal_time_raw=1), dict(torque=1),
                       dict(moving=1), dict(fault=1)):
            with self.subTest(change=change):
                samples = [deepcopy(rows) for _ in range(6)]
                samples[3]["shoulder_pan"].update(change)
                result = obs.summarize(self.arm, samples)
                self.assertIsNone(result["planning_origin_counts"])
                self.assertTrue(result["issues"])
