import unittest

from adapters.hardware import so101, so101_control as control, so101_pi as pi
from sim.so101.serial_bus import Bus, _set_word, _word


class ColdBus(Bus):
    energizes = True

    def write(self, packet):
        if packet[4:6] == bytes([3, 42]) and not self.images[6][40]:
            self.images[6][40] = 1
            count = super().write(packet)
            if not self.energizes:
                self.images[6][40] = 0
            return count
        return super().write(packet)


class TestPi(unittest.TestCase):
    def setUp(self):
        arm = so101.reference()
        self.bus = b = ColdBus(arm)
        for image in b.images.values():
            _set_word(image, 42, 0)
        _set_word(b.images[6], 56, 1376)
        self.session = pi.ColdGripper(b, arm, control.capture(arm, pi.TEST, simulation=True),
                                      now=b.now, sleep=b.sleep)

    def writes(self):
        return [p for p in self.bus.packets if p[4] == 3]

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
                    dict(start_counts=1376, target_counts=1393), lambda: False))
            self.assertEqual(saved, termios.tcgetattr(slave))
