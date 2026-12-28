import unittest
from unittest.mock import patch

from adapters.hardware import so101_skydive as sky
from sim.so101.serial_bus import Bus, _set_word


class ReaderTests(unittest.TestCase):
    def test_late_reply_only_drained_after_stop(self):
        from unittest.mock import Mock

        port = Mock(in_waiting=6)
        stop = Mock()
        stop.is_set.side_effect = [False, True]
        stop.wait.return_value = False
        pilot = sky.Pilot(Mock())

        def drain():
            self.assertEqual(pilot.state, "Stopped")
            self.assertTrue(pilot.reason)

        port.reset_input_buffer.side_effect = drain
        with (
            patch.object(sky.threading, "Event", return_value=stop),
            patch.object(sky.threading, "Thread"),
            patch.object(sky, "clock", side_effect=[0, 11_000_000_000, 11_000_000_001, 11_000_000_002]),
            patch.object(sky, "measured", side_effect=RuntimeError("late reply")),
            patch.object(sky, "Pilot", return_value=pilot),
        ):
            sky.serve(port, lambda _: None)
        port.reset_input_buffer.assert_called_once()
        pilot.write.assert_not_called()


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.writes = []
        self.pilot = sky.Pilot(self.write)
        self.bus = Bus(self.pilot.arm)
        self.now = 0
        for image in self.bus.images.values():
            image[40] = image[41] = 1
            _set_word(image, 48, 80)
        mock = patch.object(sky, "clock", lambda: self.now)
        mock.start()
        self.addCleanup(mock.stop)

    def write(self, name, value, motion):
        self.writes.append((name, value))
        image = self.bus.images[sky.NAMES.index(name) + 1]
        if motion:
            _set_word(image, 46, 0)
            if name == "wrist_roll":
                image[41] = sky.ROLL_ACCEL
        image[40] = 1
        _set_word(image, 42, value)
        _set_word(image, 56, value)

    def tick(self, request=None, permit=True):
        self.now += 10_000_000
        row, limits = {}, {}
        for name, image in zip(sky.NAMES, self.bus.images.values()):
            row[name] = dict(
                sky.so101.decode(bytes(image)), received_ns=self.now, load_raw=0
            )
            limits[name] = sky.so101_limits.configured(image)
        self.pilot.tick(row, limits, self.now, request, lambda: permit)

    def ready(self):
        for _ in range(55):
            self.tick()
        self.assertEqual(self.writes, [])
        return dict(
            generation=self.pilot.generation,
            action="move",
            delta=[2, -1, 0, 0, 0, 0],
            pose=[2047] * 6,
            goals=[2047] * 6,
        )

    def test_lift_diagnostics(self):
        rows = sky.measured(self.bus, self.pilot.arm, lambda: self.now)
        diag = sky.LiftDiagnostics()
        name = "shoulder_lift"
        original = diag.sample(rows, {})[name]
        self.assertEqual(original["maximum_raw"], 1000)
        self.assertEqual(original["deadband"], [1, 1])
        self.assertIsNone(original["peak_duty_raw"])
        rows[name]["load_raw"] = 1024 + 104
        first = diag.sample(rows, {1: True})
        rows[name]["load_raw"] = 56
        diag.sample(rows, {1: True})
        stopped = diag.sample(rows, {})
        self.assertEqual(first[name]["samples"], 1)
        self.assertEqual(stopped[name]["samples"], 2)
        self.assertEqual(stopped[name]["peak_duty_raw"], 104)
        self.assertIsNone(stopped["elbow_flex"]["peak_duty_raw"])
        self.assertEqual(diag.sample(rows, {1: True})[name]["peak_duty_raw"], 56)

    def test_first_sweep(self):
        self.tick(self.ready())
        self.tick()
        self.assertEqual(self.pilot.goals[:2], [2049, 2046])

    def test_feedback_pacing_under_motion(self):
        self.tick(dict(self.ready(), delta=[0, 0, 0, 0, 80, 0]))
        self.bus.images[5][66] = 1
        _set_word(self.bus.images[5], 58, 1300)
        for _ in range(5):
            self.tick()
        self.assertEqual(self.pilot.goals[4], 2127)
        self.assertEqual(self.pilot.quiet, 0)
        self.assertEqual(len(self.writes), 1)
        _set_word(self.bus.images[5], 46, 42)
        with self.assertRaises(ValueError):
            self.tick()

    def test_packet_and_powered_takeover(self):
        sky.write_goal(self.bus, sky.NAMES[4], 2055, True)
        self.assertEqual(self.bus.images[5][42:48], bytes([7, 8, 0, 0, 0, 0]))
        self.assertEqual(self.bus.images[5][48], 80)
        self.assertEqual(self.bus.images[5][41], sky.ROLL_ACCEL)
        _set_word(self.bus.images[5], 56, 2054)
        self.tick()
        self.assertFalse(self.writes)
        self.assertEqual(self.pilot.speeds, [42] * 4 + [0, 42])

    def test_stuck_encoder_stops_at_measured_position(self):
        self.tick(dict(self.ready(), delta=[0, 0, 0, 0, 100, 0]))
        self.bus.images[5][66] = 1
        with self.assertRaisesRegex(ValueError, "Tracking stalled"):
            for _ in range(90):
                _set_word(self.bus.images[5], 56, 2047)
                self.tick()
        self.assertEqual(self.writes, [("wrist_roll", 2147), ("wrist_roll", 2047)])

    def supported_lift(self):
        motor = self.bus.images[2]
        _set_word(motor, 56, 2724)
        _set_word(motor, 42, 2718)
        req = self.ready()
        req["pose"][1] = 2724
        req["goals"][1] = 2718
        self.tick(dict(req, delta=[0, -8, 0, 0, 0, 0]))
        self.tick()
        _set_word(motor, 56, 2724)
        return motor

    def test_stationary_lift_stop_preserves_support(self):
        self.supported_lift()
        with self.assertRaisesRegex(ValueError, "Tracking stalled"):
            for _ in range(50):
                self.tick()
        self.assertEqual(self.writes, [("shoulder_lift", 2710), ("shoulder_lift", 2718)])

    def test_lift_after_travel_still_freezes_at_encoder(self):
        motor = self.supported_lift()
        _set_word(motor, 56, 2722)
        with self.assertRaisesRegex(ValueError, "Pilot link expired"):
            self.tick(permit=False)
        self.assertEqual(self.writes[-1], ("shoulder_lift", 2722))

    def test_elbow_guard_stop(self):
        for travel in (0, -2):
            with self.subTest(travel=travel):
                case = PilotTests()
                case.setUp()
                try:
                    motor = case.bus.images[3]
                    _set_word(motor, 56, 1411)
                    _set_word(motor, 42, 1408)
                    req = case.ready()
                    req["pose"][2] = 1411
                    req["goals"][2] = 1408
                    case.tick(dict(req, delta=[0, 0, -6, 0, 0, 0]))
                    case.tick()
                    _set_word(motor, 56, 1411 + travel)
                    case.tick()
                    case.pilot.freeze(case.pilot.previous, list(case.pilot.tracking))
                    self.assertEqual(case.writes, [
                        ("elbow_flex", 1402), ("elbow_flex", 1409 if travel else 1408)
                    ])
                finally:
                    case.doCleanups()

    def test_disconnect_during_full_goal(self):
        self.tick(dict(self.ready(), delta=[0, 0, 0, 0, 120, 0]))
        self.tick()
        _set_word(self.bus.images[5], 56, 2061)
        with self.assertRaisesRegex(ValueError, "Pilot link expired"):
            self.tick(permit=False)
        self.assertEqual(self.writes, [("wrist_roll", 2167), ("wrist_roll", 2061)])
        self.assertEqual(self.bus.images[5][40], 1)

    def test_drag_expiry_during_travel(self):
        request = dict(self.ready(), action="drag", joint=4, target=2400, capture=1000)
        with patch.object(sky.time, "time_ns", return_value=1_000_000_000):
            self.tick(request)
            self.tick()
        _set_word(self.bus.images[5], 56, 2071)
        with patch.object(sky.time, "time_ns", return_value=1_351_000_000):
            self.tick()
        self.assertEqual(self.writes, [("wrist_roll", 2400), ("wrist_roll", 2071)])
        self.assertFalse(self.pilot.tracking)

    def roll_brake(self, speed):
        request = dict(self.ready(), action="drag", joint=4, target=2400, capture=1000)
        with patch.object(sky.time, "time_ns", return_value=1_000_000_000):
            self.tick(request)
            self.tick()
        motor = self.bus.images[5]
        motor[66] = 1
        _set_word(motor, 56, 2071)
        _set_word(motor, 58, speed)
        with patch.object(sky.time, "time_ns", return_value=1_351_000_000):
            self.tick()
        self.assertEqual(self.writes[-1], ("wrist_roll", 2071))
        self.assertIn(4, self.pilot.braking)
        return motor

    def test_slow_roll_deceleration_gets_a_longer_brake_window(self):
        motor = self.roll_brake(1500)
        for _ in range(100):  # 1 s, past the old flat 400 ms window
            self.tick()
        motor[66] = 0
        _set_word(motor, 58, 0)
        _set_word(motor, 56, 2073)
        self.tick()
        self.assertNotIn(4, self.pilot.braking)
        self.assertFalse(self.pilot.reason)

    def test_brake_that_never_settles_stops_after_rebrakes(self):
        self.roll_brake(1500)
        with self.assertRaisesRegex(ValueError, "after 3 re-brakes"):
            for _ in range(900):
                self.tick()
        self.assertEqual(len(self.writes), 2 + sky.REBRAKES)

    def test_loaded_joint_holding_near_goal_counts_as_stopped(self):
        motor = self.roll_brake(0)
        _set_word(motor, 56, 2075)  # 4 counts off, moving flag stays set
        for _ in range(60):
            self.tick()
        self.assertNotIn(4, self.pilot.braking)
        self.assertFalse(self.pilot.reason)

    def test_overshot_brake_rebrakes_at_measured_position(self):
        motor = self.roll_brake(0)
        _set_word(motor, 56, 2081)  # overshot 10 counts and stopped there
        for _ in range(100):
            self.tick()
        self.assertEqual(self.writes[-1], ("wrist_roll", 2081))
        self.assertNotIn(4, self.pilot.braking)
        self.assertFalse(self.pilot.reason)
        motor[66] = 0
        for _ in range(60):
            self.tick()
        self.assertEqual(self.pilot.state, "Holding")

    def stopped_row(self):
        return {n: dict(fault=0) for n in sky.NAMES}

    def hold_probe(self, gap=15, sweeps=45, name="elbow_flex"):
        self.ready()
        self.pilot.stop(f"{name} feedback or setup outside bench profile")
        limits = {n: sky.so101_limits.configured(i)
                  for n, i in zip(sky.NAMES, self.bus.images.values())}
        for _ in range(sweeps):
            self.now += 10_000_000
            row = {n: dict(v, received_ns=self.now) for n, v in self.pilot.previous.items()}
            row[name]["position_counts"] += gap
            self.pilot.probe_hold(row, limits, self.now)
        return row, limits

    def check_joint_match(self, name, direction):
        gap = direction * 2 * (sky.LEAD[name] + 2)
        row, _ = self.hold_probe(gap=gap, name=name)
        ticket = self.pilot.hold_ticket
        self.assertTrue(ticket)
        other = sky.NAMES[(sky.NAMES.index(name) + 1) % 6]
        self.pilot.match_hold(row, ticket, other, lambda: True)
        self.assertEqual(self.writes, [])
        self.pilot.match_hold(row, ticket, name, lambda: True)
        self.assertEqual(self.writes, [(name, 2047 + gap)])
        self.assertEqual(self.pilot.state, "Stopped")
        self.pilot.resume()
        for _ in range(45):
            self.tick()
        self.assertEqual(self.pilot.state, "Holding")

    def test_two_gaps_prevent_correction(self):
        row, limits = self.hold_probe()
        for _ in range(50):
            self.now += 10_000_000
            sample = {n: dict(v, received_ns=self.now) for n, v in row.items()}
            sample["wrist_roll"]["position_counts"] += 11
            self.pilot.probe_hold(sample, limits, self.now)
        self.assertIsNone(self.pilot.hold_ticket)
        self.assertFalse(self.writes)

    def test_match_is_one_hold_then_separate_readmission(self):
        row, _ = self.hold_probe()
        ticket = self.pilot.hold_ticket
        self.assertTrue(ticket)
        self.assertFalse(self.writes)
        self.pilot.match_hold(row, ticket, "elbow_flex", lambda: False)
        self.pilot.match_hold(row, "expired", "elbow_flex", lambda: True)
        self.assertFalse(self.writes)
        for _ in range(2):
            self.pilot.match_hold(row, ticket, "elbow_flex", lambda: True)
        self.assertEqual(self.writes, [("elbow_flex", 2062)])
        self.assertEqual(self.pilot.state, "Stopped")
        self.assertFalse(self.pilot.recover(row, self.now + 2_000_000_000, False))
        self.pilot.resume()
        self.tick()
        self.assertEqual(self.pilot.state, "Checking")
        for _ in range(45):
            self.tick()
        self.assertEqual(self.pilot.state, "Holding")
        self.assertEqual(len(self.writes), 1)

    def test_probe_rejects_changed_joint_or_fault(self):
        row, limits = self.hold_probe()
        for key, value in [("position_counts", 2050), ("fault", 1), ("goal_counts", 2048),
                           ("speed_raw", 5), ("torque", 0), ("voltage_decivolts", 20)]:
            self.now += 10_000_000
            current = {n: dict(v, received_ns=self.now) for n, v in row.items()}
            current["gripper"][key] = value
            self.pilot.probe_hold(current, limits, self.now)
            self.assertIsNone(self.pilot.hold_ticket)
        self.assertFalse(self.writes)

    def test_probe_rejects_large_gap(self):
        self.hold_probe(17)
        self.assertIsNone(self.pilot.hold_ticket)

    def test_probe_needs_full_window(self):
        self.hold_probe(sweeps=39)
        self.assertIsNone(self.pilot.hold_ticket)

    def test_automatic_stop_self_recovers(self):
        self.ready()
        self.pilot.stop("Tracking stalled")
        row = self.stopped_row()
        self.assertFalse(self.pilot.recover(row, self.now + 500_000_000, False))
        self.assertTrue(self.pilot.recover(row, self.now + 1_000_000_000, False))
        self.assertIn("Self-recovering from: Tracking stalled", self.pilot.result)
        self.now += 1_000_000_000
        for _ in range(50):
            self.tick()
        self.assertEqual(self.pilot.state, "Holding")
        self.assertFalse(self.writes)

    def test_self_corrections_are_reported(self):
        motor = self.roll_brake(0)
        _set_word(motor, 56, 2081)
        for _ in range(100):
            self.tick()
        motor[66] = 0
        self.pilot.stop("Tracking stalled")
        self.pilot.recover(self.stopped_row(), self.now + 1_000_000_000, False)
        self.now += 1_000_000_000
        for _ in range(60):
            self.tick()
        texts = [e["text"] for e in self.pilot.events]
        self.assertTrue(texts[0].startswith("Re-braking wrist_roll"))
        self.assertEqual(texts[1], "Stopped: Tracking stalled")
        self.assertTrue(texts[2].startswith("Self-recovering (1/3)"))
        self.assertEqual(texts[3], "Hold re-verified · pilot ready")
        ids = [e["id"] for e in self.pilot.events]
        self.assertEqual(ids, sorted(set(ids)))

    def test_operator_stop_and_faults_are_not_self_recovered(self):
        self.ready()
        self.pilot.stop("Pilot stop")
        self.assertIn("Stop request received", self.pilot.events[-1]["text"])
        later = self.now + 5_000_000_000
        self.assertFalse(self.pilot.recover(self.stopped_row(), later, True))
        row = self.stopped_row()
        row["elbow_flex"]["fault"] = 32
        self.assertFalse(self.pilot.recover(row, later, False))
        self.assertTrue(self.pilot.reason)

    def test_repeated_stops_wait_for_operator(self):
        self.ready()
        t = self.now
        for _ in range(sky.RECOVERIES):
            self.pilot.stop("Target or drive changed")
            t += 2_000_000_000
            self.assertTrue(self.pilot.recover(self.stopped_row(), t, False))
        self.pilot.stop("Target or drive changed")
        t += 2_000_000_000
        self.assertFalse(self.pilot.recover(self.stopped_row(), t, False))
        self.assertTrue(self.pilot.reason.startswith("Needs operator"))
        self.pilot.resume()  # the operator can still resume
        self.assertFalse(self.pilot.reason)

    def test_slow_brake_window_is_capped(self):
        v = dict(acceleration=1, speed_raw=-3000)
        self.assertEqual(sky.brake_window(v), sky.BRAKE_CAP_NS)
        self.assertEqual(sky.brake_window(dict(v, speed_raw=0)), sky.BRAKE_NS)
        self.assertEqual(sky.brake_window(dict(v, acceleration=0)), sky.BRAKE_NS)

    def test_resume_reverifies_hold_before_commands(self):
        self.ready()
        self.pilot.stop("Powered stop did not settle")
        self.tick()
        self.pilot.resume()
        self.assertEqual(self.pilot.state, "Checking")
        for _ in range(20):
            self.tick()
        self.assertEqual(self.pilot.state, "Checking")
        for _ in range(30):
            self.tick()
        self.assertEqual(self.pilot.state, "Holding")
        self.assertFalse(self.writes)
        self.tick(dict(self.ready(), delta=[2, 0, 0, 0, 0, 0]))
        self.tick()
        self.assertEqual(self.writes, [("shoulder_pan", 2049)])

    def test_resume_restops_on_changed_target(self):
        self.ready()
        self.pilot.stop("Powered stop did not settle")
        self.pilot.resume()
        _set_word(self.bus.images[1], 42, 2050)
        with self.assertRaisesRegex(ValueError, "Target or drive changed"):
            self.tick()
        self.assertFalse(self.writes)

    def test_resume_refused_while_cancelling(self):
        with self.assertRaises(ValueError):
            self.pilot.resume()
        self.pilot.stop("x")
        self.pilot.tracking[4] = (1, 0)
        with self.assertRaises(ValueError):
            self.pilot.resume()

    def test_drag_retarget_release(self):
        request = dict(self.ready(), action="drag", joint=4, target=2400, capture=1000)
        with patch.object(sky.time, "time_ns", return_value=1_000_000_000):
            self.tick(request)
            self.tick()  # First fresh sweep after the grab.
            self.assertEqual(self.pilot.goals[4], 2400)
        with patch.object(sky.time, "time_ns", return_value=1_040_000_000):
            self.tick(dict(request, capture=1040, target=2047))
            self.tick()
            self.tick()
            self.assertEqual(self.pilot.goals[4], 2047)
            self.tick(dict(action="release"))
            for _ in range(55):
                self.tick()
            self.assertEqual(self.pilot.state, "Holding")
            self.assertEqual(len(self.writes), 2)
            self.assertNotEqual(request["generation"], self.pilot.generation)

    def test_drag_expiry_discards_remaining_travel(self):
        request = dict(self.ready(), action="drag", joint=4, target=2400, capture=1000)
        with patch.object(sky.time, "time_ns", return_value=1_000_000_000):
            self.tick(request)
        with patch.object(sky.time, "time_ns", return_value=1_350_000_000):
            for _ in range(60):
                self.tick()
        self.assertFalse(self.writes)
        self.assertEqual(self.pilot.state, "Holding")

    def test_parallel_groups_preserve_initial_schedule(self):
        first = dict(self.ready(), delta=[120, 0, 0, 0, 0, 0])
        self.tick(first)
        self.bus.images[1][66] = 1
        for _ in range(6):
            self.tick()
        more = dict(
            first,
            action="add",
            generation=self.pilot.generation,
            delta=[0, 0, 0, 0, -200, 0],
        )
        self.bus.images[5][66] = 1
        self.tick(more)
        self.tick()
        self.tick()
        self.assertEqual(self.pilot.busy(), [0, 4])
        self.bus.images[1][66] = self.bus.images[5][66] = 0
        self.assertEqual(self.pilot.goals, [2167, 2047, 2047, 2047, 1847, 2047])
        for _ in range(65):
            self.tick()
        self.assertEqual(self.pilot.goals, [2167, 2047, 2047, 2047, 1847, 2047])
        self.assertEqual(len(self.writes), 2)

    def test_drag_release_preserves_running_group(self):
        first = dict(self.ready(), delta=[125, 0, 0, 0, 0, 0])
        self.tick(first)
        self.bus.images[1][66] = 1
        request = dict(
            first,
            action="drag",
            joint=4,
            target=2200,
            capture=1000,
            generation=self.pilot.generation,
        )
        with patch.object(sky.time, "time_ns", return_value=1_000_000_000):
            self.tick(request)
            for _ in range(8):
                self.tick()
            self.assertEqual(self.pilot.goals[0], 2172)
            self.assertEqual(self.pilot.goals[4], 2200)
            self.tick(dict(action="release"))
            self.assertEqual(self.pilot.busy(), [0])
        self.bus.images[1][66] = 0
        for _ in range(130):
            self.tick()
        self.assertEqual(self.pilot.goals, [2172, 2047, 2047, 2047, 2200, 2047])
        self.assertEqual(self.pilot.state, "Holding")

    def test_disallow_overwrite(self):
        request = self.ready()
        self.tick(request)
        with self.assertRaisesRegex(ValueError, "already active"):
            self.tick(dict(request, action="add", generation=self.pilot.generation))

    def test_quiet_window_restarts_on_motion(self):
        self.tick(self.ready())
        for _ in range(17):
            self.tick()
        self.assertEqual(self.pilot.state, "Settling")
        self.bus.images[5][66] = 1
        self.tick()
        self.bus.images[5][66] = 0
        for _ in range(20):
            self.tick()
        self.assertEqual(self.pilot.state, "Settling")
        self.tick()
        self.assertEqual(self.pilot.state, "Holding")
        self.tick()
        self.assertEqual(self.pilot.state, "Holding")

    def test_coordinated(self):
        request = self.ready()
        self.tick(request)
        for _ in range(60):
            self.tick()
        self.assertEqual(self.pilot.state, "Holding")
        self.assertEqual(self.pilot.goals, [2049, 2046, 2047, 2047, 2047, 2047])
        self.assertEqual(len(self.writes), 2)
        self.assertIn("Pi first 20 ms · last 20 ms", self.pilot.result)
        with self.assertRaises(ValueError):
            self.tick(request)

    def test_engage(self):
        for image in self.bus.images.values():
            image[40] = 0
            _set_word(image, 46, 0)
        request = self.ready()
        self.assertEqual(self.pilot.state, "Passive")
        self.tick(dict(request, action="engage"))
        for _ in range(70):
            self.tick()
        self.assertEqual(self.pilot.state, "Holding")
        self.assertEqual(self.writes, list(zip(sky.NAMES, [2047] * 6)))

    def test_disconnect(self):
        self.tick(self.ready())
        with self.assertRaises(ValueError):
            self.tick(permit=False)
        self.assertFalse(self.writes)

    def test_changed_goal(self):
        request = self.ready()
        _set_word(self.bus.images[2], 42, 2046)
        with self.assertRaises(ValueError):
            self.tick(request)
        self.assertFalse(self.writes)

    def test_heat(self):
        self.ready()
        self.bus.images[2][63] = 71
        for _ in range(500):
            self.tick()
        with self.assertRaisesRegex(RuntimeError, "sustained"):
            self.tick()
        self.assertFalse(self.writes)

    def test_transient_heat_preserves_travel(self):
        self.tick(dict(self.ready(), delta=[0, 0, 0, 0, 120, 0]))
        self.tick()
        motor = self.bus.images[5]
        _set_word(motor, 56, 2070)
        motor[63] = 76
        self.tick()
        self.assertEqual(self.writes, [("wrist_roll", 2167)])
        motor[63] = 32
        _set_word(motor, 56, 2167)
        for _ in range(50):
            self.tick()
        self.assertEqual(self.pilot.state, "Holding")
        self.assertEqual(len(self.writes), 1)

    def test_stop(self):
        self.tick(self.ready())
        self.pilot.stop("pilot stop")
        for _ in range(20):
            self.tick()
        self.assertFalse(self.writes)

    def test_wide_group(self):
        self.tick(dict(self.ready(), delta=[420, -210, 0, 0, 0, 0]))
        for _ in range(2700):
            self.tick()
        self.assertEqual(self.pilot.goals, [2467, 1837, 2047, 2047, 2047, 2047])
        self.assertEqual(self.pilot.state, "Holding")
        self.assertEqual(len(self.writes), 2)

    def test_margin(self):
        with self.assertRaises(ValueError):
            sky.group(self.pilot.arm, [2047] * 5 + [2700], [0] * 5 + [50])

    def test_pairing(self):
        rows = [
            dict(ms=t, state="Holding", generation="one", ready_ms=20)
            for t in (30, 40, 50)
        ]
        self.assertEqual(sky.paired_sample(rows, 38)["ms"], 40)
        self.assertIsNone(sky.paired_sample(rows, 19))
        self.assertIsNone(sky.paired_sample(rows, 80))
        rows[-1]["generation"] = "two"
        self.assertIsNone(sky.paired_sample(rows, 38))

    def test_excess(self):
        with self.assertRaises(ValueError):
            self.tick(dict(self.ready(), delta=[4096] * 6))
        self.assertFalse(self.writes)


for joint in sky.NAMES:
    for sign in (-1, 1):
        setattr(PilotTests, f"test_match_{joint}_{sign:+d}",
                lambda self, name=joint, direction=sign: self.check_joint_match(name, direction))


class BridgeTests(unittest.TestCase):
    def setUp(self):
        import io
        import time
        from unittest.mock import Mock
        from adapters.skydive.bridge import Bridge

        self.link = Bridge(True, None, "test")
        self.link.process = Mock(stdin=io.BytesIO())
        self.link.process.poll.return_value = None
        stamp = time.time() * 1000
        pose = [2000] * 6
        self.link.sample = dict(
            ms=stamp,
            capture=stamp,
            row=[pose, pose],
            bounds=[[-500, 600]] * 6,
            faults=[False] * 6,
            state="Holding",
            generation="session",
        )
        self.link.observed[stamp] = ("session", [pose, pose])
        self.cmd = dict(
            action="move",
            pose=pose,
            goals=pose,
            delta=[1] * 6,
            capture=stamp,
            generation="session",
        )

    def test_hold_correction_local_only(self):
        self.link.sample.update(state="Stopped", hold_ticket="once", hold_joint="gripper")
        msg = dict(action="match_hold", ticket="once", joint="gripper", capture=self.cmd["capture"])
        with self.assertRaises(ValueError):
            self.link.command(msg, ("peer", "other"))
        with self.assertRaises(ValueError):
            self.link.command(dict(msg, ticket="old"), ("local", "here"))
        with self.assertRaises(ValueError):
            self.link.command(dict(msg, joint="shoulder_pan"), ("local", "here"))
        self.link.command(msg, ("local", "here"))
        self.assertIn(b"match_hold", self.link.process.stdin.getvalue())

    def test_socket_rechecks_auth_and_window(self):
        from adapters.skydive.stream import pilot_reply
        from unittest.mock import Mock
        import json

        handler = Mock(remote=True)
        payload = json.dumps(dict(self.cmd, seq=1, window="test"))
        handler.stream_allowed.return_value = False
        with self.assertRaises(ValueError):
            pilot_reply(handler, self.link, payload)
        self.assertEqual(self.link.process.stdin.tell(), 0)
        handler.stream_allowed.return_value = True
        self.assertTrue(json.loads(pilot_reply(handler, self.link, payload))["ok"])
        self.assertEqual(self.link.owner, ("peer", "test"))
        self.assertFalse(json.loads(pilot_reply(handler, self.link, payload))["ok"])

    def test_drag_ownership_and_limits(self):
        client = ("peer", "one")
        request = dict(self.cmd, action="drag", joint=4, target=2200)
        self.link.sample["drag_ms"] = 350
        with self.assertRaises(ValueError):
            self.link.command(dict(request, target=2601), client)
        self.link.command(request, client)
        stamp = request["capture"] + 0.001
        self.link.sample.update(capture=stamp, state="Dragging")
        self.link.observed[stamp] = ("session", self.link.sample["row"])
        request.update(capture=stamp)
        with self.assertRaises(ValueError):
            self.link.command(request, ("peer", "two"))
        self.link.command(request, client)
        self.link.command(dict(action="release", generation="session"), client)
        self.assertIsNone(self.link.drag)

    def test_overlap_needs_owner_free_joint_and_new_capture(self):
        self.link.owner = ("local", "one")
        self.link.sample.update(state="Moving", busy=[0], drag_ms=350)
        add = dict(self.cmd, action="add", delta=[0, 0, 0, 0, -10, 0])
        with self.assertRaises(ValueError):
            self.link.command(add, ("peer", "two"))
        with self.assertRaises(ValueError):
            self.link.command(dict(add, delta=[1] * 6), self.link.owner)
        self.link.command(add, self.link.owner)
        with self.assertRaises(ValueError):
            self.link.command(add, self.link.owner)

    def test_reported_travel(self):
        with self.assertRaises(ValueError):
            self.link.command(dict(self.cmd, delta=[601] * 6))
        self.link.command(dict(self.cmd, delta=[600] * 6))

    def test_unknown_travel(self):
        del self.link.sample["bounds"]
        with self.assertRaises(ValueError):
            self.link.command(self.cmd)
        self.assertFalse(self.link.process.stdin.getvalue())

    def test_one_dispatch(self):
        self.link.command(self.cmd)
        with self.assertRaises(ValueError):
            self.link.command(self.cmd)
        self.assertEqual(len(self.link.process.stdin.getvalue().splitlines()), 2)

    def test_watch_belongs_to_command_window(self):
        self.link.command(self.cmd, ("peer", "one"))
        watch = dict(self.cmd, action="watch")
        stream = self.link.process.stdin
        size = stream.tell()
        self.link.command(watch, ("local", "two"))
        self.assertEqual(stream.tell(), size)
        self.link.command(watch, ("peer", "one"))
        self.assertGreater(stream.tell(), size)

    def test_stale(self):
        self.link.sample["ms"] -= 1000
        with self.assertRaises(ValueError):
            self.link.command(self.cmd)
        self.assertFalse(self.link.process.stdin.getvalue())

    def test_stop_is_latched(self):
        self.link.command(dict(action="stop"))
        with self.assertRaises(ValueError):
            self.link.command(self.cmd)

    def test_resume_clears_latch_once_stopped(self):
        with self.assertRaises(ValueError):
            self.link.command(dict(action="resume"))
        self.link.command(dict(action="stop"))
        self.assertIn("verifying", self.link.command(dict(action="resume")))
        self.assertFalse(self.link.halted)
        sent = self.link.process.stdin.getvalue().splitlines()
        self.assertEqual(sent[-1], b'{"action": "resume"}')
        self.link.sample["state"] = "Stopped"
        self.link.command(dict(action="resume"))

    def test_read_only(self):
        self.link.enabled = False
        with self.assertRaises(ValueError):
            self.link.command(self.cmd)
