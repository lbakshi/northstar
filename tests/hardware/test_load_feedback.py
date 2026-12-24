import unittest
from unittest.mock import patch
from adapters.hardware import so101, so101_load_feedback as feedback


class Feedback(unittest.TestCase):
    def setUp(self):
        self.arm = so101.reference()
        self.samples = [{name: dict(dict.fromkeys(so101.RAM, 0), position_counts=3072 if name == "elbow_flex" else 2047,
                         torque=0, moving=0, speed_raw=0, received_ns=i*10000000,
                         temperature_c=32, voltage_decivolts=127, current_raw=0)
                         for name in so101.JOINTS} for i in range(21)]

    @patch.object(so101, "inspect_joint", return_value=[])
    def test_margin(self, _):
        r = feedback.assess(self.arm, self.samples)
        self.assertFalse(r["issues"])
        self.assertFalse(r["motion_permitted"])
        self.assertEqual(r["axes"]["elbow_flex"]["margin_after_historical_excursion_counts"], -374)

    @patch.object(so101, "inspect_joint", return_value=[])
    def test_transient_invalidates_origin(self, _):
        for key, value in (("speed_raw", -200), ("position_counts", 3075),
                           ("received_ns", 0), ("torque", 1)):
            row = self.samples[10]["elbow_flex"]
            old, row[key] = row[key], value
            self.assertIsNone(feedback.assess(self.arm, self.samples)["planning_origin_counts"])
            row[key] = old
        self.assertIsNone(feedback.assess(self.arm, self.samples[:-1])["planning_origin_counts"])

    @patch.object(so101, "inspect_joint", return_value=[])
    def test_all_axes_required(self, _):
        result = feedback.assess(self.arm, self.samples)
        self.assertEqual(set(result["axes"]), set(so101.JOINTS))
        for name in so101.JOINTS:
            row = self.samples[10][name]
            for field in ("goal_time_raw", "position_counts", "torque", "moving"):
                row[field] += 1
                self.assertIsNone(feedback.assess(self.arm, self.samples)["planning_origin_counts"])
                row[field] -= 1
