"""The physical lesson text is derived from synthetic inputs only."""

from copy import deepcopy
from unittest import TestCase, main
from unittest.mock import patch

from adapters.hardware import so101, so101_evidence
from test_so101 import registers


class EvidenceTests(TestCase):
    def setUp(self):
        self.arm = so101.reference()
        self.read = self.enterContext(patch.object(so101.so101_read, "read_servo",
                                                  side_effect=lambda _, i: registers(self.arm, i)))

    def capture(self):
        return so101.capture(object(), self.arm)

    def test_complete_read_reports_gaps_and_spread_without_targets(self):
        observation = self.capture()
        for index, sample in enumerate(observation["samples"]):
            sample["shoulder_lift"]["position_counts"] = 1970 + index
            sample["shoulder_lift"]["goal_counts"] = 1861
        result = so101_evidence.describe(observation, self.arm)
        self.assertEqual(set(result), {"outcome", "evidence", "lesson", "next_check"})
        self.assertEqual(result["outcome"], "complete")
        self.assertIn("shoulder_lift -110", result["evidence"])
        self.assertIn("shoulder_lift 2 counts", result["evidence"])
        self.assertEqual(result["lesson"],
                         "The read identified goal gaps or position variation that need investigation.")
        self.assertNotIn("1861", str(result))
        self.assertNotIn("1971", str(result))
        self.assertNotIn("safe", str(result).lower())

    def test_clean_read_is_short_and_conservative(self):
        result = so101_evidence.describe(self.capture(), self.arm)
        self.assertEqual(result["outcome"], "complete")
        self.assertIn("18/18", result["evidence"])
        self.assertIn("short, sequential read", result["lesson"])
        self.assertIn("another", result["next_check"])

    def test_unset_goals_are_disclosed_without_claiming_a_match(self):
        observation = self.capture()
        for sample in observation["samples"]:
            sample["shoulder_pan"]["goal_counts"] = 0
            sample["gripper"]["goal_counts"] = 0
            sample["shoulder_lift"]["goal_counts"] = 2052
        result = so101_evidence.describe(observation, self.arm)
        self.assertEqual(result["outcome"], "complete")
        self.assertIn("shoulder_lift +5", result["evidence"])
        self.assertIn("Stored goals were unset for shoulder_pan, gripper", result["evidence"])
        self.assertIn("Tracking gaps are unavailable", result["evidence"])
        self.assertNotIn("All six goals matched", result["evidence"])
        self.assertNotIn("2052", str(result))
        self.assertIn("unset goals", result["lesson"])

        for sample in observation["samples"]:
            for name in so101.JOINTS:
                sample[name]["goal_counts"] = 0
        all_unset = so101_evidence.describe(observation, self.arm)
        self.assertNotIn("All six goals matched", all_unset["evidence"])
        self.assertIn("Tracking gaps are unavailable", all_unset["evidence"])

    def test_stopped_mismatch_uses_allowlist(self):
        obs = self.capture()
        obs["samples"] = [{"shoulder_pan": obs["samples"][0]["shoulder_pan"]}]
        obs["issues"] = ["shoulder_pan: homing_offset: expected 1671, observed -123"]
        result = so101_evidence.describe(obs, self.arm)
        self.assertEqual(result["outcome"], "stopped")
        self.assertIn("1/18", result["evidence"])
        self.assertIn("saved offset mismatch", result["evidence"])
        self.assertNotIn("-123", str(result))

    def test_unknown_error_never_copies_host_path_or_secret(self):
        obs = self.capture()
        obs["samples"] = [{}]
        obs["issues"] = ["shoulder_pan: /dev/cu.usbserialA secret-token"]
        obs["notes"] = "Private room details"
        result = so101_evidence.describe(obs, self.arm)
        self.assertIn("read or validation stopped", result["evidence"])
        for private in ("/dev/", "secret-token", "Private room"):
            self.assertNotIn(private, str(result))

    def test_goal_change_is_distinguished_from_a_limit_violation(self):
        obs = self.capture()
        obs["issues"] = ["gripper: goal_counts changed during read"]
        evidence = so101_evidence.describe(obs, self.arm)["evidence"]
        self.assertIn("goal changed during read", evidence)
        self.assertNotIn("outside saved limits", evidence)

    def test_unset_goal_drift_is_distinguished_from_a_limit_violation(self):
        obs = self.capture()
        obs["issues"] = ["shoulder_pan: position_counts changed with unset goal"]
        evidence = so101_evidence.describe(obs, self.arm)["evidence"]
        self.assertIn("position changed while its goal was unset", evidence)
        self.assertNotIn("outside saved limits", evidence)

    def test_rejects_simulation_identity_and_invalid_complete_read(self):
        original = self.capture()
        for mutate in (
            lambda o: o.update(kind="simulation"),
            lambda o: o.update(simulation=True),
            lambda o: o.update(arm_id="other-arm"),
            lambda o: o.update(motion_permitted=True),
            lambda o: o.update(captured_utc="2026-12-22"),
            lambda o: o["samples"].pop(),
            lambda o: o["samples"][0]["shoulder_pan"].update(torque=1),
        ):
            obs = deepcopy(original)
            mutate(obs)
            with self.subTest(obs=obs.get("kind")), self.assertRaises(ValueError):
                so101_evidence.describe(obs, self.arm)


if __name__ == "__main__":
    main()
