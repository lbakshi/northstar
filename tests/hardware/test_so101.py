"""Offline tests for the original Northstar arm. No host ports or archives needed."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
from io import StringIO
import json
from pathlib import Path
import tempfile
from unittest import TestCase, main
from unittest.mock import patch

from adapters.hardware import so101


def registers(arm, servo_id):
    """Synthetic STS register block with the configuration shared by all six joints."""
    joint = arm["joints"][so101.JOINTS[servo_id - 1]]
    data = bytearray(71)

    def word(index, value):
        data[index:index + 2] = value.to_bytes(2, "little")

    data[:9] = bytes([3, 10, 0, 9, 3, servo_id, 0, 0, 1])
    word(9, joint["range_min"])
    word(11, joint["range_max"])
    data[13:31] = bytes([70, 140, 40, 232, 3, 12, 44, 47, 32, 32, 0, 16, 0, 1, 1, 54, 1, 1])
    offset = joint["homing_offset"]
    word(31, abs(offset) | (0x800 if offset < 0 else 0))
    data[34:40] = bytes([20, 200, 80, 10, 200, 200])
    word(42, 2047)
    word(46, 42)
    word(48, 120)
    data[55] = 1
    word(56, 2047)
    data[62:64] = bytes([127, 33])
    return data


class ObservationTests(TestCase):
    def setUp(self):
        self.arm = so101.reference()
        self.saved = Path(self.enterContext(tempfile.TemporaryDirectory())) / "observations"
        self.enterContext(patch.object(so101, "OBSERVATIONS", self.saved))
        # Even a regression in the default path cannot touch a real port here.
        self.ports = self.enterContext(patch.object(so101.so101_read, "usb_ports", return_value=[]))
        self.open = self.enterContext(patch.object(so101.so101_read, "open_port"))
        self.read = self.enterContext(patch.object(so101.so101_read, "read_servo",
                                                  side_effect=lambda _, i: registers(self.arm, i)))

    def observation(self, date="2026-12-22T00:00:00+00:00"):
        obs = so101.capture(object(), self.arm)
        obs["captured_utc"] = date
        return obs

    def test_default_is_offline_and_historical(self):
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(so101.main([]), 0)
        result = json.loads(output.getvalue())
        self.assertFalse(result["motion_permitted"])
        self.assertEqual(result["kind"], "historical-reference")
        self.assertEqual(result["manual_sweep"]["samples_per_joint"], 2586)
        self.assertEqual(result["joints"]["wrist_roll"]["range_min"], 167)
        self.assertFalse(result["physical_evidence"]["controlled_stop_verified"])
        self.ports.assert_not_called()
        self.open.assert_not_called()
        self.assertFalse(self.saved.exists())

    def test_requires_explicit_port_support_and_read_approval(self):
        for args in (["--port", "test", "--supported"], ["--port", "test", "--approve-read"],
                     ["--supported", "--approve-read"], ["--port", "test", "--supported", "--approve"],
                     ["--port", "test", "--supported", "--approve-read", "--move"]):
            with self.subTest(args=args), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                so101.main(["observe", *args])
        self.open.assert_not_called()
        self.read.assert_not_called()

    def test_reads_six_in_order_three_times_and_omits_host_path(self):
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(StringIO()):
            code = so101.main(["observe", "--port", "/dev/cu.test", "--supported", "--approve-read"])
        self.assertEqual(code, 0)
        self.assertNotIn("/dev/", output.getvalue())
        self.open.assert_called_once_with("/dev/cu.test", 1000000)
        self.assertEqual([c.args[1] for c in self.read.call_args_list], list(range(1, 7)) * 3)
        result = json.loads(output.getvalue())
        self.assertFalse(result["motion_permitted"])
        self.assertEqual(result["summary"], so101.summarize(result, self.arm))
        self.assertEqual(result["samples"][0]["shoulder_lift"]["homing_offset"], -1223)
        folder, = self.saved.iterdir()
        self.assertEqual(so101.load(folder / "pose.json"), result.pop("summary"))
        self.assertEqual(so101.load(folder / "capture.json"), result)

    def test_incomplete_read_cannot_replace_a_previous_pose(self):
        with redirect_stderr(StringIO()):
            first = so101.observe("test", self.arm)
            self.read.side_effect = [registers(self.arm, 1), TimeoutError("Incomplete reply")]
            second = so101.observe("test", self.arm)
        self.assertIn("shoulder_lift: Incomplete reply", second["issues"])
        self.assertEqual(len(list(self.saved.glob("*/capture.json"))), 2)
        pose, = self.saved.glob("*/pose.json")
        self.assertEqual(so101.load(pose), first["summary"])
        self.assertNotIn("summary", second)
        self.assertEqual(self.open.return_value.__exit__.call_count, 2)

    def test_speed_trigger_sign_and_corrupt_encoding(self):
        data = registers(self.arm, 3)
        data[58:60] = bytes([200, 128])
        self.assertEqual(so101.decode(data)["speed_raw"], -200)
        data[59] = 0
        self.assertEqual(so101.decode(data)["speed_raw"], 200)
        data[32] |= 0x10
        for invalid in (data, data[:-1]):
            with self.assertRaises(ValueError):
                so101.decode(invalid)

    def test_stops_on_first_identity_calibration_configuration_or_state_problem(self):
        for register in (0, 3, 5, 6, 9, 11, 21, 31, 33, 40, 43, 55, 57, 58, 64, 65, 66):
            with self.subTest(register=register):
                block = registers(self.arm, 1)
                block[register] ^= 0x20
                self.read.reset_mock()
                self.read.side_effect = [block]
                obs = self.observation()
                self.assertTrue(obs["issues"])
                self.assertFalse(obs["motion_permitted"])
                self.assertEqual(self.read.call_count, 1)
                with self.assertRaises(ValueError):
                    so101.summarize(obs, self.arm)

    def test_changed_settings_abort_while_preserving_evidence(self):
        blocks = [registers(self.arm, i) for i in (1, 2, 3, 4, 5, 6, 1)]
        blocks[-1][46] += 1
        self.read.side_effect = blocks
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(StringIO()):
            self.assertEqual(so101.main(["observe", "--port", "test", "--supported", "--approve-read"]), 1)
        result = json.loads(output.getvalue())
        self.assertIn("speed_setting_raw", result["issues"][0])
        self.assertEqual(result["samples"][1]["shoulder_pan"]["speed_setting_raw"], 43)
        self.assertNotIn("summary", result)

    def test_unset_goal_requires_explicit_stationary_opt_in(self):
        row = so101.decode(registers(self.arm, 1))
        row["goal_counts"] = 0
        self.assertIn("goal_counts outside saved limits", so101.inspect_joint(self.arm, "shoulder_pan", row))
        self.assertEqual(so101.inspect_joint(self.arm, "shoulder_pan", row, allow_unset=True), [])
        for change in (dict(torque=1), dict(goal_time_raw=1), dict(position_counts=0),
                       dict(moving=1), dict(speed_raw=1), dict(fault=1)):
            with self.subTest(change=change):
                invalid = dict(row, **change)
                self.assertTrue(so101.inspect_joint(self.arm, "shoulder_pan", invalid, allow_unset=True))

    def test_capture_preserves_mixed_unset_goal_and_comparison(self):
        def cold_read(_, servo_id):
            block = registers(self.arm, servo_id)
            if servo_id in (1, 6):
                block[42:44] = bytes(2)
            return block

        self.read.side_effect = cold_read
        first = self.observation()
        self.assertEqual(first["issues"], [])
        self.assertEqual(first["samples"][0]["gripper"]["goal_counts"], 0)
        pose = so101.summarize(first, self.arm)
        self.assertEqual(pose["review"]["unset_goals"], ["shoulder_pan", "gripper"])
        self.assertEqual(pose["review"]["goal_differs_from_median"], [])
        self.assertIsNone(pose["joints"]["gripper"]["goal_minus_median_counts"])
        self.assertEqual(pose["joints"]["gripper"]["ram"]["goal_counts"], 0)
        second = self.observation("2026-12-22T01:00:00+00:00")
        for sample in second["samples"]:
            sample["gripper"]["goal_counts"] = 2052
        result = so101.compare(pose, second, self.arm)
        self.assertEqual(result["review"][0]["unset_goals"], ["shoulder_pan", "gripper"])
        self.assertEqual(result["joints"]["gripper"]["goal_gaps_counts"], [None, 5])
        self.assertEqual(result["review"][1]["goal_differs_from_median"], ["gripper"])
        self.assertFalse(result["motion_permitted"])

    def test_unset_goal_drift_stops_capture_and_invalidates_summary(self):
        calls = 0

        def drifting_read(_, servo_id):
            nonlocal calls
            calls += 1
            block = registers(self.arm, servo_id)
            if servo_id == 1:
                block[42:44] = bytes(2)
                if calls > 6:
                    block[56:58] = (2048).to_bytes(2, "little")
            return block

        self.read.side_effect = drifting_read
        stopped = self.observation()
        self.assertIn("position_counts changed with unset goal", stopped["issues"][0])
        self.assertEqual(len(stopped["samples"]), 2)
        with self.assertRaises(ValueError):
            so101.summarize(stopped, self.arm)
        self.read.side_effect = lambda _, servo_id: registers(self.arm, servo_id)
        complete = self.observation()
        for sample in complete["samples"]:
            sample["shoulder_pan"]["goal_counts"] = 0
        complete["samples"][1]["shoulder_pan"]["position_counts"] += 1
        with self.assertRaisesRegex(ValueError, "position changed with unset goal"):
            so101.summarize(complete, self.arm)

    def test_capture_rejects_timed_or_changing_unset_goal(self):
        for timed in (False, True):
            with self.subTest(timed=timed):
                calls = 0

                def invalid_read(_, servo_id):
                    nonlocal calls
                    calls += 1
                    block = registers(self.arm, servo_id)
                    if servo_id == 1:
                        block[42:44] = bytes(2)
                        if timed:
                            block[44:46] = (1).to_bytes(2, "little")
                        elif calls > 6:
                            block[42:44] = (2047).to_bytes(2, "little")
                    return block

                self.read.side_effect = invalid_read
                stopped = self.observation()
                self.assertTrue(stopped["issues"])
                self.assertIn("goal_counts", stopped["issues"][0])
                self.assertFalse(stopped["motion_permitted"])

    def test_rejects_incomplete_changed_or_unordered_raw_observations(self):
        original = self.observation()
        for change in (lambda o: o["samples"].pop(), lambda o: o["samples"][0].pop("gripper"),
                       lambda o: o.update(version=True), lambda o: o.update(issues=["fault"]),
                       lambda o: o.update(arm_id="other"), lambda o: o.update(frame="degrees"),
                       lambda o: o.update(captured_utc="2026-12-22T00:00:00"),
                       lambda o: o.update(calibration_sha256="different"),
                       lambda o: o["samples"][1]["gripper"].update(locked=True),
                       lambda o: o["samples"][1]["gripper"].update(elapsed_ns=0),
                       lambda o: o["samples"][1]["gripper"].update(goal_counts=2049)):
            obs = deepcopy(original)
            change(obs)
            with self.assertRaises(ValueError):
                so101.summarize(obs, self.arm)

    def test_stale_targets_and_changed_ram_survive_the_handoff(self):
        first = self.observation()
        first["summary"] = {"motion_permitted": True}  # Ignore an untrusted, cached summary.
        for sample, position in zip(first["samples"], (1972, 1970, 1971)):
            sample["shoulder_lift"].update(position_counts=position, goal_counts=1861)
            sample["elbow_flex"].update(position_counts=2609, goal_counts=2339)
        summary = so101.summarize(first, self.arm)
        self.assertFalse(summary["motion_permitted"])
        self.assertNotIn("unset_goals", summary["review"])
        second = self.observation("2026-12-22T01:00:00+00:00")
        for sample in second["samples"]:
            sample["shoulder_lift"].update(position_counts=1973, speed_setting_raw=70,
                                           torque_limit_raw=230, acceleration=2)
        result = so101.compare(summary, second, self.arm)
        self.assertEqual(result, so101.compare(first, so101.summarize(second, self.arm), self.arm))
        self.assertEqual(result, so101.compare(json.loads(json.dumps(summary, sort_keys=True)), second, self.arm))
        self.assertFalse(result["motion_permitted"])
        self.assertTrue(result["historical_only"])
        self.assertEqual(result["second_minus_first_s"], 3600)
        self.assertEqual(result["review"][0]["goal_differs_from_median"], ["shoulder_lift", "elbow_flex"])
        self.assertEqual(result["review"][0]["position_varied"], ["shoulder_lift"])
        self.assertEqual(result["joints"]["elbow_flex"]["goal_gaps_counts"], [-270, 0])
        lift = result["joints"]["shoulder_lift"]
        self.assertEqual(lift["change_counts"], 2)
        self.assertEqual(lift["goal_gaps_counts"], [-110, 74])
        self.assertEqual(lift["spread_counts"], [2, 0])
        self.assertEqual(lift["changed_settings"], {"speed_setting_raw": [42, 70],
                                                    "torque_limit_raw": [120, 230],
                                                    "goal_counts": [1861, 2047], "acceleration": [0, 2]})

    def test_rejects_reused_capture_or_bad_summary(self):
        raw = self.observation()
        good = so101.summarize(raw, self.arm)
        other = self.observation("2026-12-22T00:00:00Z")
        with self.assertRaises(ValueError):
            so101.compare(good, other, self.arm)
        other["captured_utc"] = "2026-12-22T01:00:00Z"
        for change in (lambda s: s.update(motion_permitted=True), lambda s: s.update(settings_sha256="bad"),
                       lambda s: s.update(historical_only=False), lambda s: s.update(review={}),
                       lambda s: s["joints"].pop("gripper"),
                       lambda s: s["joints"]["gripper"].update(median_counts=35),
                       lambda s: s["joints"]["gripper"].update(goal_minus_median_counts=5),
                       lambda s: s["joints"]["gripper"]["ram"].update(acceleration=256)):
            bad = deepcopy(good)
            change(bad)
            with self.assertRaises(ValueError):
                so101.compare(bad, other, self.arm)

    def test_unset_summary_requires_consistent_review_and_gap(self):
        raw = self.observation()
        for sample in raw["samples"]:
            sample["gripper"]["goal_counts"] = 0
        good = so101.summarize(raw, self.arm)
        other = self.observation("2026-12-22T01:00:00+00:00")
        for change in (
            lambda pose: pose["review"].pop("unset_goals"),
            lambda pose: pose["review"]["unset_goals"].clear(),
            lambda pose: pose["joints"]["gripper"].update(goal_minus_median_counts=-2047),
            lambda pose: pose["joints"]["gripper"]["ram"].update(goal_time_raw=1),
            lambda pose: pose["joints"]["gripper"].update(spread_counts=1),
        ):
            bad = deepcopy(good)
            change(bad)
            with self.assertRaises(ValueError):
                so101.compare(bad, other, self.arm)

    def test_profile_hash_and_no_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "changed.json"
            path.write_text('{"id":1,"id":2}')
            with patch.object(so101, "CALIBRATION", path), self.assertRaisesRegex(ValueError, "differs"):
                so101.reference()
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                so101.load(path)

    def test_offline_sweep_recomputes_travel_across_encoder_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manual-travel.csv"
            # Synthesize the measured extrema with intermediate points to avoid half-turn jumps.
            sweep = self.arm["manual_sweep"]
            rows = []
            for step in range(3):
                row = [str(step / 2)]
                for name in so101.JOINTS:
                    low, high = sweep["observed_min_max_counts"][name]
                    count = [low, 2047, high][step]
                    row.append(str((count - 85 + self.arm["joints"][name]["homing_offset"]) % 4096))
                rows.append(",".join(row))
            path.write_text("\n".join(rows))
            sweep.update(csv_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                         duration_s=1.0, samples_per_joint=3)
            self.assertFalse(so101.audit_sweep(path, self.arm)["motion_permitted"])
            sweep["original_offset_counts"] = 0
            with self.assertRaises(ValueError):
                so101.audit_sweep(path, self.arm)
            path.write_text("0,1,2,3,4,5,6")
            with self.assertRaisesRegex(ValueError, "original Northstar"):
                so101.audit_sweep(path, self.arm)


if __name__ == "__main__":
    main()
