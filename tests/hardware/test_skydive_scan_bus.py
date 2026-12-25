"""Offline checks for the rehearsal's deliberately narrow pan transport."""

from unittest import TestCase

from adapters.hardware import so101
from adapters.skydive.rehearse import ScanBus
from sim.so101.serial_bus import _checksum, _word


def packet(servo_id, address, values):
    fields = bytes((servo_id, len(values) + 3, 3, address)) + bytes(values)
    return b"\xff\xff" + fields + bytes((_checksum(fields),))


class ScanBusTests(TestCase):
    def setUp(self):
        self.bus = ScanBus(so101.reference(), latency_s=0, deadband_counts=0)
        self.pan = self.bus.images[1]
        self.pan[40] = 1

    def write(self, servo_id, address, values):
        self.bus.write(packet(servo_id, address, values))
        self.assertEqual(
            self.bus.read(6),
            b"\xff\xff" + bytes((servo_id, 2, 0, _checksum((servo_id, 2, 0)))),
        )

    def scan(self, goal):
        self.write(1, 42, goal.to_bytes(2, "little") + bytes((0, 0, 16, 0)))

    def test_pan_advances_at_sixteen_counts_per_second_with_small_leads(self):
        for goal in range(2051, 2112, 4):
            self.scan(goal)
            self.bus.sleep(0.25)
            self.assertEqual(_word(self.pan, 56), goal)
        self.assertEqual(_word(self.pan, 56), 2111)
        self.assertEqual(_word(self.pan, 46), 16)
        self.write(1, 42, (2111).to_bytes(2, "little"))
        self.assertIsNone(self.bus.pan_origin)

    def test_refuses_full_speed_pan_and_out_of_envelope(self):
        with self.assertRaisesRegex(ValueError, "Only pan goal"):
            self.bus.write(packet(1, 46, b"\x2a\x00"))
        with self.assertRaisesRegex(ValueError, "speed 16"):
            self.bus.write(packet(1, 42, (2051).to_bytes(2, "little") + bytes(4)))
        with self.assertRaisesRegex(ValueError, "lead or total"):
            self.scan(2052)
        with self.assertRaisesRegex(ValueError, "saved range"):
            self.scan(500)
        with self.assertRaisesRegex(ValueError, "measured position"):
            self.write(1, 42, (2050).to_bytes(2, "little"))

    def test_total_envelope_and_existing_end_joint_commands(self):
        for goal in range(2051, 2112, 4):
            self.scan(goal)
            self.bus.sleep(0.25)
        with self.assertRaisesRegex(ValueError, "lead or total"):
            self.scan(2115)
        self.write(1, 42, (2111).to_bytes(2, "little"))
        self.scan(2107)
        self.bus.sleep(0.25)
        self.assertEqual(_word(self.pan, 56), 2107)
        self.bus.images[5][40] = 1
        self.write(5, 42, (2051).to_bytes(2, "little") + bytes(4))
        self.assertEqual(_word(self.bus.images[5], 42), 2051)
