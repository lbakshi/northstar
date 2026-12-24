import unittest

from adapters.hardware import so101, so101_control as control, so101_pi as pi
from sim.so101.serial_bus import ColdGripperBus, _set_word, _word


class TestPi(unittest.TestCase):
    def setUp(self):
        arm = so101.reference()
        self.bus = b = ColdGripperBus(arm)
        for image in b.images.values():
            _set_word(image, 42, 0)
        _set_word(b.images[6], 56, 1376)
        self.session = pi.ColdGripper(b, arm, control.capture(arm, pi.TEST, simulation=True),
                                      now=b.now, sleep=b.sleep)

    def writes(self):
        return [p for p in self.bus.packets if p[4] == 3]

    def test_cold_start_checks_all_six_without_writes(self):
        for _ in range(4):
            self.session._preflight()
        self.assertEqual([p[2] for p in self.bus.packets], list(range(1, 7)) * 12)
        self.assertTrue(all(p[4] == 2 for p in self.bus.packets))
        self.assertEqual(self.session.position, 1376)
        self.assertEqual(self.session.expected["gripper"]["goal_counts"], 0)

    def test_interruption(self):
        result = self.session.run(lambda _: True)
        self.assertEqual(result["reason"], "stop-tested", result["issues"])
        self.assertEqual(result["release"], "verified-off")
        writes = self.writes()
        self.assertTrue(all(p[2] == 6 for p in writes))
        self.assertEqual([p[5] for p in writes[:4]], [48, 46, 41, 42])
        self.assertEqual(_word(writes[3], 6), 1376)
        self.assertEqual([p[6] for p in writes if p[5] == 40], [0])

    def test_no_auto_enable(self):
        self.bus.energizes = False
        result = self.session.run(lambda _: True)
        self.assertEqual(result["outcome"], "failed")
        self.assertEqual([p[5] for p in self.writes()], [48, 46, 41, 42, 40])
        self.assertEqual(self.writes()[-1][6], 0)

    def test_cancel(self):
        self.session.run(lambda _: False)
        self.assertFalse(self.writes())

    def test_stale(self):
        _set_word(self.bus.images[1], 42, 2046)
        self.session.run(lambda _: True)
        self.assertFalse(self.writes())

    def test_fault(self):
        self.bus.images[4][65] = 1
        self.session.run(lambda _: True)
        self.assertFalse(self.writes())

    def test_drift(self):
        def changed(_):
            _set_word(self.bus.images[6], 56, 1377)
            return True
        self.session.run(changed)
        self.assertFalse(self.writes())

    def test_timing(self):
        self.bus.latency_s = .011
        self.session.run(lambda _: True)
        self.assertFalse(self.writes())

    def test_residual_goal(self):
        _set_word(self.bus.images[6], 42, 1377)
        result = self.session.run(lambda _: True)
        self.assertEqual(result["reason"], "stop-tested", result["issues"])
        self.assertEqual(_word(self.writes()[3], 6), 1376)

    def test_stale_gripper_goal(self):
        _set_word(self.bus.images[6], 42, 1379)
        self.session.run(lambda _: True)
        self.assertFalse(self.writes())

    def test_transient_temperature_stops_and_releases(self):
        original = self.bus.write
        def spike(packet):
            if packet[4:6] == bytes([3, 42]) and _word(packet, 6) == 1377:
                self.bus.images[6][63] = 45
            if packet[4:7] == bytes([3, 40, 0]):
                self.bus.images[6][63] = 32
            return original(packet)
        self.bus.write = spike
        result = self.session.run(lambda _: True)
        self.assertEqual(result["issues"], ["gripper temperature spike"])
        self.assertEqual(result["release"], "verified-off")
        self.assertEqual(self.writes()[-1][4:7], bytes([3, 40, 0]))

    def test_stall_after_two_counts_requires_progress_and_rest_on_one_deadline(self):
        class Lag(ColdGripperBus):
            resume = None

            def _advance(self, seconds):
                jaw = self.images[6]
                if jaw[40] and _word(jaw, 56) == 2049:
                    # Hold after two counts of travel. Start the synthetic
                    # delay once the stored target leads by three counts.
                    if self.resume is None and _word(jaw, 42) >= 2052:
                        self.resume = self.now() + delay
                    if self.resume is None or self.now() < self.resume:
                        self._time += seconds
                        jaw[66] = 0
                        _set_word(jaw, 58, 0)
                        return
                super()._advance(seconds)

        arm = so101.reference()
        for delay in (.030, .060, .090, .200):
            with self.subTest(delay=delay):
                bus = Lag(arm)
                for image in bus.images.values():
                    _set_word(image, 42, 0)
                record = control.capture(arm, pi.TEST, simulation=True)
                result = pi.ColdGripper(bus, arm, record, now=bus.now, sleep=bus.sleep).run(lambda _: True)
                self.assertIsNotNone(bus.resume)
                self.assertEqual(result["release"], "verified-off")
                self.assertTrue(all(p[2] == 6 for p in bus.packets if p[4] == 3))
                waits = [e for e in result["trace"] if e.get("wait_for_feedback")]
                self.assertEqual(waits[0]["gap_counts"], 3)
                if delay <= .060:
                    self.assertEqual(result["reason"], "stop-tested", result["issues"])
                    self.assertLessEqual(result["stop_excursion_counts"], control.TOL)
                else:
                    self.assertEqual(result["reason"], "tracking")
                    self.assertIn("rest" if delay == .090 else "catch up", result["issues"][0])
                    self.assertFalse(any(e.get("address") == 42 and e["elapsed_s"] >= waits[0]["elapsed_s"]
                                         for e in result["trace"]))

    def test_signed_multisegment_sweep_tracks_from_engagement(self):
        arm = so101.reference()
        for degrees in (-4, 4):
            for deadband in (0, 1, 2):
                with self.subTest(degrees=degrees, deadband=deadband):
                    bus = ColdGripperBus(arm, deadband_counts=deadband)
                    for image in bus.images.values():
                        _set_word(image, 42, 0)
                    record = control.capture(arm, pi.TEST, simulation=True)
                    stop = {
                        "captured_utc": record["captured_utc"],
                        "finished_s": bus.now(),
                        "trace": [
                            {"phase": "release", "joint": name,
                             "reading": {"position_counts": _word(bus.images[joint["id"]], 56)}}
                            for name, joint in arm["joints"].items()
                        ],
                    }
                    session = pi.Sweep(bus, arm, record, degrees, stop,
                                       now=bus.now, sleep=bus.sleep)
                    result = session.run(lambda _: True)

                    self.assertTrue(result["simulation"])
                    self.assertEqual(result["outcome"], "complete", result["issues"])
                    self.assertEqual(result["reason"], "settled", result["issues"])
                    self.assertEqual(result["release"], "verified-off")
                    self.assertTrue(all(image[40] == 0 for image in bus.images.values()))
                    writes = [packet for packet in bus.packets if packet[4] == 3]
                    self.assertEqual({packet[2] for packet in writes}, {6})
                    self.assertEqual(writes[-1][5:7], bytes((40, 0)))

                    origin = result["start_counts"]
                    target = result["target_counts"]
                    direction = 1 if degrees > 0 else -1
                    waypoints = pi.waypoints(origin, pi.travel_counts(degrees),
                                             arm["joints"]["gripper"])
                    self.assertGreater(len(waypoints), 1)
                    self.assertEqual([e["goal_counts"] for e in result["endpoints"]], waypoints)
                    for endpoint, waypoint in zip(result["endpoints"], waypoints):
                        self.assertLessEqual(abs(endpoint["measured_counts"] - waypoint), control.TOL)

                    ramp = [e for e in result["trace"]
                            if e["phase"] == "out" and e.get("address") == 42]
                    goals = [e["value"] for e in ramp]
                    self.assertTrue(goals)
                    for previous, goal in zip([origin, *goals], goals):
                        self.assertGreater((goal - previous) * direction, 0,
                                           (previous, goal, waypoints, deadband))
                    self.assertEqual(goals[-1], target)
                    lower, upper = sorted((origin, target))
                    self.assertTrue(all(lower <= goal <= upper for goal in goals))
                    self.assertTrue(all(arm["joints"]["gripper"]["range_min"] <= goal <=
                                        arm["joints"]["gripper"]["range_max"] for goal in goals))
                    last_gripper_reading = None
                    for event in result["trace"]:
                        if event.get("joint") == "gripper":
                            last_gripper_reading = event["reading"]
                        elif event["phase"] == "out" and event.get("address") == 42:
                            self.assertIsNotNone(last_gripper_reading)
                            self.assertEqual(last_gripper_reading["moving"], 0)
                            self.assertEqual(last_gripper_reading["speed_raw"], 0)


class OperatorPrompt(unittest.TestCase):
    def test_cancel_and_restore_terminal(self):
        import os
        import pty
        import termios
        from unittest.mock import patch
        master, slave = pty.openpty()
        with os.fdopen(master, 'wb') as output, os.fdopen(slave) as terminal:
            saved = termios.tcgetattr(slave)
            def cancel(*args, **kwargs):
                self.assertIn("lowercase g", args[0])
                os.write(output.fileno(), b'x')
            with patch.object(pi.sys, 'stdin', terminal), patch('builtins.print', cancel):
                self.assertFalse(pi.approve_gripper(
                    dict(action="stop-test", start_counts=1376, target_counts=1393),
                    lambda: False))
            self.assertEqual(saved, termios.tcgetattr(slave))


class TestCoast(unittest.TestCase):
    def test_delayed_speed_never_converts_failed_release_to_pass(self):
        from unittest.mock import patch
        for persistent in (False, True):
            arm = so101.reference()
            bus = ColdGripperBus(arm)
            for image in bus.images.values():
                _set_word(image, 42, 0)
            session = pi.ColdGripper(bus, arm, control.capture(arm, pi.TEST, simulation=True),
                                      now=bus.now, sleep=bus.sleep)
            decode = so101.decode

            def delayed(data):
                row = decode(data)
                if row["id"] == 6 and session.phase in ("release", "coast"):
                    if session.phase == "release" or persistent:
                        row["speed_raw"] = 50
                return row

            with patch.object(so101, "decode", delayed):
                record = session.run(lambda _: True)
            self.assertEqual(record["release"], "unconfirmed")
            self.assertEqual(record["outcome"], "failed")
            if persistent:
                self.assertIsNone(record["coast"]["quiet_s"])
            else:
                self.assertGreaterEqual(record["coast"]["quiet_s"], control.QUIET_S)
            release = next(i for i,p in enumerate(bus.packets) if p[4:7] == bytes([3,40,0]))
            self.assertTrue(all(p[4] == 2 for p in bus.packets[release+1:]))
