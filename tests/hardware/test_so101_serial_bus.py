"""Offline packet and motion checks for the synthetic STS3215 bus."""

from unittest import TestCase

from adapters.hardware import so101, so101_read
from sim.so101.serial_bus import Bus, _checksum


def write(bus, servo_id, address, data):
    fields = bytes((servo_id, len(data) + 3, 3, address)) + bytes(data)
    packet = b"\xff\xff" + fields + bytes((_checksum(fields),))
    bus.write(packet)
    reply = bus.read(6)
    if reply != b"\xff\xff" + bytes((servo_id, 2, 0, _checksum((servo_id, 2, 0)))):
        raise AssertionError("Missing simulated write acknowledgement")


class SyntheticBusTests(TestCase):
    def setUp(self):
        self.arm = so101.reference()
        self.bus = Bus(self.arm)

    def test_six_register_images_pass_identity_and_read_transport(self):
        for servo_id, name in enumerate(so101.JOINTS, 1):
            reading = so101.decode(so101_read.read_servo(self.bus, servo_id))
            self.assertEqual(so101.inspect_joint(self.arm, name, reading), [])
        self.assertEqual(len(self.bus.packets), 6)

    def test_end_joint_step_lags_then_stops(self):
        write(self.bus, 6, 40, b"\x01")
        write(self.bus, 6, 42, (2067).to_bytes(2, "little"))
        self.bus.sleep(0.2)
        row = so101.decode(so101_read.read_servo(self.bus, 6))
        self.assertGreater(row["position_counts"], 2047)
        self.assertLess(row["position_counts"], 2067)
        self.assertEqual(row["moving"], 1)
        self.bus.sleep(1)
        row = so101.decode(so101_read.read_servo(self.bus, 6))
        self.assertEqual(row["position_counts"], 2067)
        self.assertEqual(row["moving"], 0)
        write(self.bus, 6, 40, b"\x00")
        self.assertEqual(so101.decode(so101_read.read_servo(self.bus, 6))["torque"], 0)

    def test_refuses_unsupported_commands_and_stale_reply(self):
        fields = bytes((1, 4, 3, 40, 1))
        with self.assertRaises(ValueError):
            self.bus.write(b"\xff\xff" + fields + bytes((_checksum(fields),)))
        with self.assertRaises(ValueError):
            write(self.bus, 6, 42, (2067).to_bytes(2, "little"))
        request = b"\xff\xff" + bytes((6, 4, 2, 0, 71))
        self.bus.write(request + bytes((_checksum(request[2:]),)))
        with self.assertRaises(RuntimeError):
            self.bus.write(request + bytes((_checksum(request[2:]),)))
