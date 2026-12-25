"""Pi pilot with deterministic time, decoded STS registers and no device I/O."""

import unittest
from unittest.mock import patch

from adapters.hardware import so101_skydive as sky
from adapters.skydive.rehearse import ScanBus
from sim.so101.serial_bus import _set_word, _word


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(sky, "clock", lambda: self.now))
        self.enterContext(patch.object(sky.time, "time_ns", lambda: self.now))
        self.reset_pilot()

    def reset_pilot(self):
        self.now = 0
        self.writes = []
        self.pilot = sky.Pilot(self.write)
        self.bus = ScanBus(self.pilot.arm, latency_s=0, deadband_counts=0)
        self.pan = self.bus.images[1]
        for image in self.bus.images.values():
            image[40] = image[41] = 1
            _set_word(image, 48, 80)
            _set_word(image, 46, 0)  # Normal Skydive running speed on takeover.
        for _ in range(55):
            self.tick()
        self.assertEqual(self.pilot.state, "Holding")
        self.request = dict(action="scan", generation=self.pilot.generation,
                            capture=self.now // 1_000_000, pose=[2047] * 6,
                            goals=[2047] * 6, delta=[64, 0, 0, 0, 0, 0])

    def write(self, name, value, mode):
        self.writes.append((self.now, value, _word(self.pan, 56)))
        sky.write_goal(self.bus, name, value, mode)

    def sweep(self):
        row, limits = {}, {}
        for name, image in zip(sky.NAMES, self.bus.images.values()):
            row[name] = dict(sky.so101.decode(bytes(image)), received_ns=self.now)
            limits[name] = sky.so101_limits.configured(image)
        return row, limits

    def tick(self, request=None, *, permit=True, run=True, ms=10):
        self.now += ms * 1_000_000
        if run:
            self.bus.sleep(ms / 1000)
        row, limits = self.sweep()
        self.pilot.tick(row, limits, self.now, request, lambda: permit)

    def test_bidirectional_rate_and_span_no_other_writes(self):
        for sign in (1, -1):
            with self.subTest(sign=sign):
                self.tick(dict(self.request, delta=[sign * 64, 0, 0, 0, 0, 0]))
                self.assertEqual(self.pilot.busy(), [0])
                self.assertEqual(self.pilot.remaining(), 64)
                self.assertEqual(self.writes[0][1:], (2047, 2047))
                for i in range(700):
                    self.tick(ms=(11, 14, 8, 17)[i % 4])
                    if self.pilot.state == "Holding":
                        break
                self.assertEqual(self.pilot.state, "Holding")
                self.assertEqual(self.pilot.busy(), [])
                self.assertEqual(self.pilot.remaining(), 0)
                self.assertEqual(self.pilot.goals, [2047 + sign * 64] + [2047] * 5)
                self.assertEqual(_word(self.pan, 56), 2047 + sign * 64)
                self.assertEqual(len(self.bus.packets), 65)
                for packet in self.bus.packets:
                    self.assertEqual(packet[2:6], bytes([1, 9, 3, 42]))
                    self.assertEqual(packet[8:-1], bytes([0, 0, 16, 0]))
                for (t, a, _), (u, b, measured) in zip(self.writes, self.writes[1:]):
                    self.assertGreaterEqual(u - t, 62_500_000)
                    self.assertEqual(b - a, sign)
                    self.assertLessEqual(abs(b - measured), 4)
                self.assertIn("Settled", self.pilot.result)
            if sign == 1:
                self.reset_pilot()

    def test_untrusted_request_cannot_start(self):
        # Use a new pilot for each rejected generation.
        for change in (dict(delta=[65, 0, 0, 0, 0, 0]), dict(delta=[0] * 6),
                       dict(delta=[True, 0, 0, 0, 0, 0]), dict(delta=[2, 0, 0, 0, 0, 1]),
                       dict(delta=[2, 1, 0, 0, 0, 0]), dict(generation="old"),
                       dict(goals=[2048] * 6), dict(pose=[2048] * 6),
                       dict(capture=0), dict(capture=900)):
            with self.subTest(change=change):
                self.reset_pilot()
                with self.assertRaises(ValueError):
                    self.tick(dict(self.request, **change))
                self.assertEqual(self.writes, [])

    def test_drive_and_bounds(self):
        with self.assertRaises(ValueError):
            sky.write_goal(self.bus, "gripper", 2048, "scan")
        with self.assertRaises(ValueError):
            sky.so101_scan.Scan(self.request, self.request["pose"], self.request["goals"],
                                [[-50, 50]] * 6, sky.so101.decode(self.pan), self.now)
        self.pan[18] &= ~4
        self.assertFalse(sky.so101_scan.supported(sky.so101.decode(self.pan)))
        with self.assertRaises(ValueError):
            self.tick(self.request)
        self.assertEqual(self.writes, [])

    def test_missing_limit_readback_never_advances(self):
        self.tick(self.request)
        _set_word(self.pan, 46, 0)
        with self.assertRaisesRegex(ValueError, "speed setting"):
            self.tick()
        self.assertEqual([w[1] for w in self.writes], [2047])

    def test_jam_has_small_lead_and_no_catch_up_or_automatic_resume(self):
        self.tick(self.request)
        with self.assertRaisesRegex(ValueError, "stalled"):
            for _ in range(50):
                self.tick(run=False)
        self.assertEqual(max(w[1] for w in self.writes), 2051)
        self.assertEqual(self.writes[-1][1], 2047)
        self.pilot.stop("stalled")
        self.assertFalse(self.pilot.recover(self.pilot.previous, self.now + 2_000_000_000, False))
        count = len(self.writes)
        self.pilot.resume()
        for _ in range(60):
            self.tick()
        self.assertEqual(len(self.writes), count)
        self.assertEqual(self.pilot.state, "Holding")

    def pending(self):
        self.tick(self.request)
        for _ in range(8):
            self.tick(run=False)
        self.assertEqual(_word(self.pan, 42), 2048)

    def test_link_loss_freezes_at_measured_position(self):
        self.pending()
        with self.assertRaisesRegex(ValueError, "interrupted"):
            self.tick(permit=False, run=False)
        self.assertEqual(_word(self.pan, 42), 2047)
        self.assertEqual(_word(self.pan, 46), 16)

    def test_no_concurrent_motion(self):
        for action in ("add", "drag", "move", "scan"):
            with self.subTest(action=action):
                self.reset_pilot()
                self.pending()
                with self.assertRaisesRegex(ValueError, "interrupted"):
                    self.tick({"action": action}, run=False)
                self.assertEqual(_word(self.pan, 42), 2047)
                self.assertTrue(all(p[2] == 1 for p in self.bus.packets))

    def test_measured_overspeed_and_drift_cancel(self):
        for motor, addr, value, message in ((1, 58, 51, "speed feedback"),
                                             (1, 56, 2050, "encoder rate"),
                                             (6, 56, 2050, "displacement"),
                                             (1, 46, 0, "speed setting")):
            with self.subTest(addr=addr, motor=motor):
                self.reset_pilot()
                self.pending()
                _set_word(self.bus.images[motor], addr, value)
                with self.assertRaisesRegex(ValueError, message):
                    self.tick(run=False)
                self.assertEqual(_word(self.pan, 42), _word(self.pan, 56))
                self.assertEqual(_word(self.pan, 46), 16)
                self.assertTrue(all(p[2] == 1 for p in self.bus.packets))

    def test_other_joint_fault_still_cancels_known_pan(self):
        self.pending()
        self.bus.images[6][65] = 1
        with self.assertRaisesRegex(ValueError, "servo fault"):
            self.tick(run=False)
        self.assertEqual(_word(self.pan, 42), 2047)
        self.assertTrue(all(p[2] == 1 for p in self.bus.packets))

    def test_untrusted_pan_cannot_issue_a_hold_or_resume(self):
        for addr, value in ((18, 8), (40, 0), (65, 1), (42, 255)):
            with self.subTest(addr=addr):
                self.reset_pilot()
                self.pending()
                count = len(self.writes)
                self.pan[addr] = value
                with self.assertRaises(ValueError):
                    self.tick(run=False)
                self.pilot.stop("invalid pan")
                self.assertEqual(len(self.writes), count)
                self.assertEqual(self.pilot.busy(), [0])
                with self.assertRaises(ValueError):
                    self.pilot.resume()

    def test_uncertain_ack_waits_for_new_pan_read_and_never_replays(self):
        for accepted in (True, False):
            with self.subTest(accepted=accepted):
                self.reset_pilot()
                self.pending()

                def lose_ack(name, value, mode):
                    if accepted:
                        self.write(name, value, mode)
                    raise RuntimeError("missing ACK")

                with patch.object(self.pilot, "write", side_effect=lose_ack) as writer:
                    with self.assertRaisesRegex(RuntimeError, "missing ACK"):
                        for _ in range(10):
                            self.tick(run=False)
                    writer.assert_called_once()
                self.pilot.stop("missing ACK")
                self.assertEqual(_word(self.pan, 42), 2049 if accepted else 2048)
                self.now += 10_000_000
                self.pilot.cancel_scan(*self.sweep())
                self.assertEqual(_word(self.pan, 42), 2047)
                self.assertEqual(self.pilot.tracking, {})
                self.assertFalse(self.pilot.scan.hold_unconfirmed)
                self.assertIsNone(self.pilot.scan.pending)

    def test_failed_stop_write_is_never_repeated(self):
        self.pending()
        with patch.object(self.pilot, "write", side_effect=RuntimeError("bad hold ACK")) as writer:
            with self.assertRaisesRegex(RuntimeError, "bad hold ACK"):
                self.tick(permit=False, run=False)
            self.pilot.stop("bad hold ACK")
            self.pilot.cancel_scan(*self.sweep())
            writer.assert_called_once()
        self.assertEqual(self.pilot.busy(), [0])
        with self.assertRaises(ValueError):
            self.pilot.resume()

    def test_stopped_pan_busy_until_fresh_stationary_feedback(self):
        self.pending()
        self.pilot.cancel_scan(*self.sweep())
        self.pilot.stop("Pilot stop")
        count = len(self.writes)
        self.assertEqual(self.pilot.busy(), [0])
        self.tick(ms=250)
        self.assertEqual(self.pilot.busy(), [])
        self.assertEqual(len(self.writes), count)
