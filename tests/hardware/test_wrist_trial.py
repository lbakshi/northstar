import unittest
from unittest.mock import Mock

from adapters.hardware.so101_wrist_trial import send


class WristPackets(unittest.TestCase):
    def test_scope(self):
        port = Mock(in_waiting=0)
        for address, value in [(40, 1), (42, 0), (42, 3193), (48, 1000), (5, 6)]:
            with self.assertRaises(ValueError):
                send(port, address, value)
        port.write.assert_not_called()

    def test_pan_ack_and_scope(self):
        port = Mock(in_waiting=0)
        port.write.side_effect = len
        port.read.return_value = bytes.fromhex("ffff010200fc")
        send(port, 40, 0, "shoulder_pan")
        port.write.assert_called_once_with(bytes.fromhex("ffff0104032800cf"))
        with self.assertRaises(ValueError):
            send(port, 42, 2047, "shoulder_lift")
        with self.assertRaises(RuntimeError):
            send(port, 40, 0, "wrist_roll")

    def test_stationary_only(self):
        from adapters.hardware.so101_wrist_trial import stationary_write, trial
        port = Mock(in_waiting=0)
        for name in ("shoulder_lift", "elbow_flex"):
            with self.assertRaises(ValueError):
                trial(port, [], True, 1, name)
            with self.assertRaises(ValueError):
                stationary_write(port, name, 42, 1801, {name: 1800})
        port.write.assert_not_called()

    def test_ack(self):
        port = Mock(in_waiting=0)
        port.write.side_effect = len
        port.read.return_value = bytes.fromhex("ffff040200f9")
        send(port, 40, 0)
        port.write.assert_called_once_with(bytes.fromhex("ffff0404032800cc"))
        port.read.return_value = bytes.fromhex("ffff060200f7")
        with self.assertRaises(RuntimeError):
            send(port, 42, 2047)


class ReleaseTests(unittest.TestCase):
    def test_release_requires_continuous_stationary_feedback(self):
        from adapters.hardware import so101
        from adapters.hardware.so101_wrist_trial import verify_release
        from sim.so101.serial_bus import Bus

        arm = so101.reference()
        bus = Bus(arm)
        samples = [{n: dict(so101.decode(bytes(bus.images[i])), received_ns=t)
                    for i, n in enumerate(so101.JOINTS, 1)}
                   for t in range(0, 310000000, 10000000)]
        before = samples[0]
        verify_release(arm, before, samples)
        for key, value in [('speed_raw', 50), ('torque', 1), ('position_counts', 2049)]:
            row = samples[5]['wrist_flex']
            original = row[key]
            row[key] = value
            with self.assertRaises(RuntimeError):
                verify_release(arm, before, samples)
            row[key] = original
        with self.assertRaises(RuntimeError):
            verify_release(arm, before, samples[:4])
