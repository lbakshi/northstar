import unittest

from adapters.hardware import so101, so101_hold as hold
from adapters.hardware.so101_control import Halt
from sim.so101.serial_bus import Bus, _set_word


class HoldTests(unittest.TestCase):
    def setUp(self):
        self.arm = so101.reference()
        self.bus = Bus(self.arm)
        self.settings = {n: dict(acceleration=1, speed_setting_raw=42, torque_limit_raw=80)
                         for n in so101.JOINTS}
        for image in self.bus.images.values():
            _set_word(image, 42, 0)
        self.now = 0
        self.passive = [self.read() for _ in range(22)]
        self.control = hold.Hold(self.arm, self.passive, self.now, self.settings)

    def read(self):
        self.now += 10_000_000
        self.bus.sleep(.01)
        return {n: dict(so101.decode(bytes(self.bus.images[i])), received_ns=self.now)
                for i,n in enumerate(so101.JOINTS, 1)}

    def establish(self):
        # Emulate an externally established powered hold. No startup writes.
        for image in self.bus.images.values():
            image[40] = image[41] = 1
            _set_word(image, 42, 2047)
            _set_word(image, 48, 80)
        for _ in range(21):
            self.tick()
        self.assertEqual(self.control.state, "holding")

    def tick(self):
        cmd = self.control.update(self.read(), self.now)
        if cmd:
            name, goal = cmd
            _set_word(self.bus.images[self.arm["joints"][name]["id"]], 42, goal)
        return cmd

    def test_each_axis_both_directions(self):
        self.establish()
        for name in so101.JOINTS:
            for delta in (20, -20):
                self.control.request(name, delta, self.now)
                commands = [cmd for _ in range(130) if (cmd := self.tick())]
                self.assertEqual(len(commands), 20)
                self.assertEqual({n for n,_ in commands}, {name})
                self.assertEqual(self.control.state, "holding")
        self.assertTrue(all(v == 2047 for v in self.control.goals.values()))

    def test_stop_during_motion(self):
        self.establish()
        self.control.request("elbow_flex", 17, self.now)
        for _ in range(24):
            self.tick()
        frozen = self.control.goals.copy()
        self.control.stop(self.now)
        for _ in range(35):
            self.assertIsNone(self.tick())
        self.assertEqual(self.control.state, "stopped")
        self.assertEqual(self.control.goals, frozen)
        self.assertTrue(all(i[40] for i in self.bus.images.values()))
        with self.assertRaises(ValueError):
            self.control.request("elbow_flex", 5, self.now)

    def test_zero_cannot_start(self):
        self.assertEqual(self.control.origin, dict.fromkeys(so101.JOINTS, 2047))
        with self.assertRaises(Halt):
            self.tick()
        self.assertEqual(self.control.state, "fault")

    def test_expired_origin(self):
        with self.assertRaises(Halt):
            hold.measured_origin(self.arm, self.passive, self.now+hold.FRESH+1)

    def test_watchdog_latches(self):
        self.establish()
        self.control.request("wrist_flex", 10, self.now)
        with self.assertRaises(Halt):
            self.control.watchdog(self.now+hold.FRESH+1)
        with self.assertRaises(Halt):
            self.tick()

    def test_inactive_axis_fault(self):
        self.establish()
        self.control.request("wrist_flex", -15, self.now)
        self.bus.images[2][40] = 0
        with self.assertRaises(Halt):
            self.tick()
        self.assertEqual(self.control.state, "fault")

    def test_unconfirmed_hold(self):
        self.establish()
        self.control.stop(self.now)
        for _ in range(10):
            self.tick()
        row = self.read()
        row["shoulder_lift"]["speed_raw"] = 12
        self.control.update(row, self.now)
        for _ in range(15):
            self.tick()
        self.assertEqual(self.control.state, "stopping")
        for _ in range(8):
            self.tick()
        self.assertEqual(self.control.state, "stopped")

    def test_command_echo_required(self):
        self.establish()
        self.control.request("shoulder_pan", 10, self.now)
        for _ in range(4):
            self.tick()
        _set_word(self.bus.images[1], 42, 2047)
        with self.assertRaises(Halt):
            self.tick()

    def test_stalled_actuator_does_not_accumulate_targets(self):
        self.establish()
        self.control.request("elbow_flex", 18, self.now)
        self.bus.deadband_counts = 100
        with self.assertRaises(Halt):
            for _ in range(150):
                self.tick()
        self.assertEqual(self.control.goals["elbow_flex"], 2047 + hold.TOL)

    def test_held_axis_creep(self):
        self.establish()
        self.control.request("wrist_roll", 9, self.now)
        with self.assertRaises(Halt):
            for n in range(1, 3):
                row = self.read()
                row["shoulder_lift"]["position_counts"] += n
                self.control.update(row, self.now)
        self.assertIn("drift", self.control.fault)

    def test_temperature_spike(self):
        self.establish()
        for value in (34, 38, 44, 32, 50, 59):
            self.bus.images[3][63] = value
            self.tick()
        self.bus.images[3][63] = 60
        with self.assertRaises(Halt):
            self.tick()

    def test_no_repeated_sample(self):
        self.establish()
        with self.assertRaises(Halt):
            self.control.update(self.control.last, self.now)

    def test_preview_reads_only(self):
        from unittest.mock import patch
        _set_word(self.bus.images[6], 42, 2050)
        clock = lambda: int(self.bus.now()*1e9)
        with patch("time.monotonic_ns", clock):
            preview = hold.preview(self.bus, self.arm, clock)
        self.assertEqual(len(preview["mismatches"]), 6)
        self.assertFalse(preview["motion_permitted"])
        self.assertEqual(len(self.bus.packets), 240)
        self.assertTrue(all(p[4] == 2 for p in self.bus.packets))

    def isolate_wrist(self):
        # A released jaw can retain a stale nonzero goal. Do not overwrite it.
        _set_word(self.bus.images[6], 42, 2050)
        samples = [self.read() for _ in range(22)]
        self.control = hold.Hold(self.arm, samples, self.now,
                                 {"wrist_flex": self.settings["wrist_flex"]},
                                 isolated="wrist_flex")
        wrist = self.bus.images[4]
        wrist[40] = wrist[41] = 1
        _set_word(wrist, 42, 2047)
        _set_word(wrist, 48, 80)
        for _ in range(21):
            self.tick()
        self.assertEqual(self.control.state, "holding")

    def test_stalled_wrist_trial(self):
        self.isolate_wrist()
        self.control.request_interruption({"wrist_flex": 18}, self.now)
        targets = []
        with self.assertRaisesRegex(Halt, "deadline"):
            for _ in range(160):
                sample = self.read()
                sample["wrist_flex"]["position_counts"] = 2047
                cmd = self.control.update(sample, self.now)
                if cmd:
                    targets.append(cmd["wrist_flex"])
                    _set_word(self.bus.images[4], 42, targets[-1])
        self.assertEqual(targets, [2048, 2049, 2050, 2051])

    def test_wrist_last_step_is_not_instantaneous(self):
        self.isolate_wrist()
        self.control.request("wrist_flex", 4, self.now)
        for _ in range(28):
            sample = self.read()
            sample["wrist_flex"]["position_counts"] = 2047
            cmd = self.control.update(sample, self.now)
            if cmd:
                _set_word(self.bus.images[4], 42, cmd[1])
        self.assertEqual(self.control.state, "settling")
        self.assertIsNone(self.control.quiet_since)
        for i in range(30):
            sample = self.read()
            sample["wrist_flex"]["position_counts"] = min(2051, 2048+i//2)
            self.assertIsNone(self.control.update(sample, self.now))
        self.assertEqual(self.control.state, "holding")

    def test_trim_only_after_stable_progress(self):
        self.isolate_wrist()
        self.control.request_group({"wrist_flex": 5}, self.now)
        goals = []
        for i in range(70):
            sample = self.read()
            sample["wrist_flex"]["position_counts"] = 2047 + int(i >= 12)
            cmd = self.control.update(sample, self.now) or self.control.trim_scan(self.now)
            if cmd:
                goals.append(cmd["wrist_flex"])
                _set_word(self.bus.images[4], 42, goals[-1])
        self.assertEqual(goals, [2048, 2049, 2050, 2051, 2052, 2051, 2050])
        self.assertEqual(self.control.state, "holding")

    def test_isolated_stop(self):
        self.isolate_wrist()
        self.assertEqual(set(self.control.goals), {"wrist_flex"})
        with self.assertRaises(ValueError):
            self.control.request("elbow_flex", 1, self.now)
        self.control.request("wrist_flex", 10, self.now)
        commands = [cmd for _ in range(24) if (cmd := self.tick())]
        self.assertEqual(commands, [("wrist_flex", n) for n in range(2048, 2054)])
        self.control.stop(self.now)
        for _ in range(35):
            self.assertIsNone(self.tick())
        self.assertEqual(self.control.state, "stopped")
        self.assertEqual([i for i,r in self.bus.images.items() if r[40]], [4])

    def test_isolated_faults_before_next_increment(self):
        for field, value in (("torque", 1), ("goal_counts", 2047), ("speed_raw", 1),
                             ("position_counts", 2048), ("current_raw", 100),
                             ("acceleration", 15), ("pending_write", 1), ("fault", 1)):
            with self.subTest(field=field):
                self.isolate_wrist()
                self.control.request("wrist_flex", 10, self.now)
                for _ in range(3):
                    self.tick()
                sample = self.read()
                sample["shoulder_lift"][field] = value
                with self.assertRaises(Halt):
                    self.control.update(sample, self.now)
                self.assertEqual(self.control.goals["wrist_flex"], 2047)
                self.assertEqual(self.control.state, "fault")
                self.bus.images[4][40] = 0

    def test_isolation_must_be_explicit(self):
        with self.assertRaises(ValueError):
            hold.Hold(self.arm, self.passive, self.now, {"wrist_flex": self.settings["wrist_flex"]})
        with self.assertRaises(ValueError):
            hold.Hold(self.arm, self.passive, self.now, self.settings, isolated="wrist_flex")

    def group_tick(self):
        cmd = self.control.update(self.read(), self.now)
        if cmd:
            for n, v in cmd.items():
                _set_word(self.bus.images[self.arm["joints"][n]["id"]], 42, v)
        return cmd

    def test_coordinated_six_axes(self):
        self.establish()
        moves = dict(zip(so101.JOINTS, [20, -10, 7, -20, 15, 2]))
        self.control.request_group(moves, self.now)
        groups = [c for _ in range(130) if (c := self.group_tick())]
        self.assertEqual(len(groups), 20)
        for i, group in enumerate(groups, 1):
            self.assertEqual(group, {n: 2047 + round(v*i/20) for n,v in moves.items()})
        self.assertEqual(self.control.state, "holding")

    def test_stop_group(self):
        self.establish()
        self.control.request_group({"elbow_flex": 16, "wrist_flex": -12}, self.now)
        for _ in range(28):
            self.group_tick()
        frozen = self.control.goals.copy()
        self.control.stop(self.now)
        for _ in range(36):
            self.assertIsNone(self.group_tick())
        self.assertEqual(self.control.goals, frozen)
        self.assertEqual(self.control.state, "stopped")

    def test_group_cannot_partially_advance(self):
        self.establish()
        with self.assertRaises(ValueError):
            self.control.request_group({"elbow_flex": 8, "gripper": 21}, self.now)
        self.assertEqual(self.control.state, "holding")
        self.control.request_group({"elbow_flex": 8, "wrist_flex": 8}, self.now)
        for _ in range(3):
            self.group_tick()
        frame = self.read()
        frame["elbow_flex"]["moving"] = 1
        self.assertIsNone(self.control.update(frame, self.now))
        self.assertEqual(self.control.goals, self.control.origin)
        self.assertEqual(self.group_tick(), {"elbow_flex": 2048, "wrist_flex": 2048})

    def test_live_pose_uses_measured_progress_not_goals(self):
        from adapters.hardware.so101_wrist_scene import Scene
        scene = Scene(self.arm)
        self.control = hold.Hold(self.arm, self.passive, self.now, self.settings, scene=scene)
        initial = scene.current_pose["eye_mm"]
        self.establish()
        self.control.request_group({"wrist_flex": 10, "shoulder_pan": -15}, self.now)
        for _ in range(4):
            self.group_tick()
        self.assertNotEqual(self.control.goals, scene.current_pose["measured_counts"])
        self.assertEqual(initial, scene.current_pose["eye_mm"])
        for _ in range(25):
            self.group_tick()
        self.assertNotEqual(initial, scene.current_pose["eye_mm"])
        self.bus.images[4][40] = 0
        with self.assertRaises(Halt):
            self.group_tick()
        self.assertIsNone(scene.current_pose)

    def test_reject_motion_on_engagement(self):
        for image in self.bus.images.values():
            image[40] = image[41] = 1
            _set_word(image, 42, 2047)
            _set_word(image, 48, 80)
        first = self.read()
        first["wrist_flex"]["position_counts"] += 1
        with self.assertRaisesRegex(Halt, "movement on engagement"):
            self.control.update(first, self.now)

    def test_stationary_hold_is_not_an_interruption(self):
        self.establish()
        self.control.stop(self.now)
        with self.assertRaises(ValueError):
            self.control.stop_evidence(self.now)
        for _ in range(25):
            self.tick()
        evidence = self.control.stop_evidence(self.now)
        self.assertEqual(evidence["interrupted_joints"], [])
        self.assertEqual(set(evidence["stationary_only"]), set(so101.JOINTS))
        self.assertFalse(evidence["motion_permitted"])

    def test_only_moving_participant_gets_interruption_evidence(self):
        self.establish()
        self.control.request_group({"wrist_flex": 18, "elbow_flex": 1}, self.now)
        for _ in range(30):
            self.group_tick()
            if self.control.last["wrist_flex"]["position_counts"] >= 2051:
                break
        self.control.stop(self.now)
        for _ in range(30):
            self.group_tick()
        evidence = self.control.stop_evidence(self.now)
        self.assertEqual(evidence["interrupted_joints"], ["wrist_flex"])
        self.assertIn("elbow_flex", evidence["stationary_only"])
        self.assertGreaterEqual(evidence["confirmed_ns"] - evidence["requested_ns"], hold.QUIET)
        with self.assertRaises(Halt):
            self.control.stop_evidence(self.now + hold.FRESH + 1)

    def test_automatic_interruption(self):
        self.establish()
        self.control.request_interruption({"wrist_flex": 18, "elbow_flex": -18}, self.now)
        groups = []
        for _ in range(100):
            prior = self.control.state
            cmd = self.group_tick()
            if cmd:
                self.assertEqual(prior, "moving")
                groups.append(cmd)
        evidence = self.control.stop_evidence(self.now)
        self.assertEqual(evidence["interrupted_joints"], ["elbow_flex", "wrist_flex"])
        self.assertLess(len(groups), 18)
        self.assertGreaterEqual(len(groups), 6)
        for row in evidence["windows"].values():
            self.assertTrue(row["sustained_rest"])
            self.assertGreaterEqual(row["confirmed_at_ms"] - row["quiet_at_ms"], 200)

    def test_stop_window_requires_echo(self):
        self.establish()
        self.control.request("wrist_flex", 12, self.now)
        for _ in range(4):
            self.tick()
        self.control.stop(self.now)
        _set_word(self.bus.images[4], 42, 2047)
        with self.assertRaises(Halt):
            self.tick()

    def test_no_tiny_interruption(self):
        self.establish()
        with self.assertRaises(ValueError):
            self.control.request_interruption({"wrist_flex": 2}, self.now)
        self.assertEqual(self.control.state, "holding")
