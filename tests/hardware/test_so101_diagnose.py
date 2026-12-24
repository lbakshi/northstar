"""Offline six-motor diagnostic packet and CLI checks. No host ports or devices."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from itertools import product
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from adapters.hardware import so101, so101_diagnose, so101_read
from sim.so101.serial_bus import Bus, _checksum


REQUESTS = [b"\xff\xff" + bytes((i, 4, 2, 0, 71, 0xb2 - i)) for i in range(1, 7)]


def recheck(packet):
    packet[-1] = _checksum(packet[2:-1])


class FaultBus(Bus):
    """Alter one synthetic reply, including faults that leave unread input."""

    def __init__(self, arm, fault_at=None, fault=None, *, chunk=1000):
        super().__init__(arm)
        self.fault_at, self.fault, self.chunk = fault_at, fault, chunk
        self.silent_ids = set()
        self.resets = 0
        self.late = None

    def write(self, packet):
        servo_id = packet[2]
        if servo_id == self.fault_at and self.fault == "disconnect":
            self.packets.append(bytes(packet))
            raise OSError("synthetic disconnect")
        if servo_id == self.fault_at and self.fault == "short_write":
            self.packets.append(bytes(packet))
            return len(packet) - 1
        if servo_id == self.fault_at and self.fault == "interrupt":
            self.packets.append(bytes(packet))
            raise KeyboardInterrupt
        count = super().write(packet)
        if self.fault == "all_silent" or servo_id in self.silent_ids:
            self._reply.clear()
        if servo_id == self.fault_at:
            reply = self._reply
            if self.fault == "late":
                self.late = bytes(reply)
                reply.clear()
            elif self.fault == "partial_header":
                del reply[2:]
            elif self.fault == "header_only":
                del reply[4:]
            elif self.fault == "partial_tail":
                del reply[-3:]
            elif self.fault == "wrong_id":
                reply[2] = 6 if servo_id != 6 else 1
                recheck(reply)
            elif self.fault == "bad_length":
                reply[3] -= 1
                recheck(reply)
            elif self.fault == "bad_checksum":
                reply[-1] ^= 1
            elif self.fault == "trailing":
                reply.extend(b"extra")
            elif self.fault == "status":
                reply[4] = 1
                recheck(reply)
            elif self.fault == "invalid_data":
                reply[5 + 32] |= 0x10  # Invalid sign-magnitude homing offset.
                recheck(reply)
            elif self.fault == "review":
                reply[5 + 42:5 + 44] = b"\x00\x00"  # Inactive unset goal.
                recheck(reply)
            elif self.fault not in (None, "valid"):
                raise AssertionError(self.fault)
        return count

    def read(self, count):
        if self.fault == "late" and self.late is not None and not self._reply:
            self._reply.extend(self.late)
            self.late = None
            return b""  # A timeout whose packet arrives just afterward.
        return super().read(min(count, self.chunk))

    def reset_input_buffer(self):
        self.resets += 1
        self._reply.clear()


class DiagnosticPacketTests(TestCase):
    def setUp(self):
        self.arm = so101.reference()

    def scan(self, bus):
        result = so101_diagnose.scan(bus, self.arm)
        self.assertIs(result["motion_permitted"], False)
        self.assertEqual([row["id"] for row in result["rows"]], list(range(1, 7)))
        self.assertEqual([row["joint"] for row in result["rows"]], list(so101.JOINTS))
        self.assertEqual(bus.packets, REQUESTS[:len(bus.packets)])
        self.assertTrue(all(isinstance(row["issues"], list) for row in result["rows"]))
        times = [row["elapsed_ns"] for row in result["rows"] if row["status"] != "not_attempted"]
        self.assertEqual(times, sorted(times))
        self.assertEqual(result["read_count"], sum(row["status"] in ("read", "review")
                                                   for row in result["rows"]))
        return result["rows"]

    def test_six_reads_in_order_with_complete_decoded_images_and_fragments(self):
        bus = FaultBus(self.arm, chunk=3)
        rows = self.scan(bus)
        self.assertEqual([row["status"] for row in rows], ["read"] * 6)
        self.assertEqual([row["reading"] for row in rows],
                         [so101.decode(bytes(bus.images[i])) for i in range(1, 7)])
        self.assertEqual([row["issues"] for row in rows], [[]] * 6)
        self.assertEqual(bus.resets, 0)
        self.assertEqual(bus.packets, REQUESTS)

    def test_all_64_combinations_of_silent_and_responding_ids(self):
        for replies in product((False, True), repeat=6):
            with self.subTest(replies=replies):
                bus = FaultBus(self.arm)
                bus.silent_ids = {i for i, responds in enumerate(replies, 1) if not responds}
                rows = self.scan(bus)
                self.assertEqual(bus.packets, REQUESTS)
                self.assertEqual(bus.resets, 0)
                for row, responds in zip(rows, replies):
                    self.assertEqual(row["status"], "read" if responds else "silent")
                    self.assertEqual(bool(row["issues"]), not responds)
                    if responds:
                        self.assertEqual(row["reading"]["id"], row["id"])
                    else:
                        self.assertIsNone(row["reading"])

    def test_bad_packets_are_isolated_and_next_address_is_read(self):
        cases = {"partial_header": "partial", "header_only": "partial", "partial_tail": "partial",
                 "wrong_id": "invalid_reply", "bad_length": "invalid_reply",
                 "bad_checksum": "invalid_reply", "trailing": "invalid_reply",
                 "status": "status_error", "invalid_data": "invalid_data",
                 "late": "silent"}
        for fault, status in cases.items():
            with self.subTest(fault=fault):
                bus = FaultBus(self.arm, 3, fault)
                rows = self.scan(bus)
                self.assertEqual([r["status"] for r in rows],
                                 ["read", "read", status, "read", "read", "read"])
                self.assertIsNone(rows[2]["reading"])
                self.assertTrue(rows[2]["issues"])
                self.assertEqual(bus.resets, int(fault in ("wrong_id", "bad_length", "trailing", "late")))
                self.assertEqual(bus.packets, REQUESTS)
                self.assertEqual(rows[3]["reading"], so101.decode(bytes(bus.images[4])))

    def test_unset_goal_is_review_with_full_reading(self):
        rows = self.scan(FaultBus(self.arm, 4, "review"))
        self.assertEqual([r["status"] for r in rows],
                         ["read", "read", "read", "review", "read", "read"])
        self.assertEqual(rows[3]["reading"]["goal_counts"], 0)
        self.assertIsNone(rows[3]["goal_gap_counts"])
        self.assertTrue(rows[3]["issues"])

    def test_transport_failure_or_interruption_stops_without_retry(self):
        for fault, status in (("disconnect", "io_error"),
                              ("short_write", "io_error"),
                              ("interrupt", "interrupted")):
            with self.subTest(fault=fault):
                bus = FaultBus(self.arm, 3, fault)
                rows = self.scan(bus)
                self.assertEqual([r["status"] for r in rows],
                                 ["read", "read", status] + ["not_attempted"] * 3)
                self.assertIsNone(rows[2]["reading"])
                self.assertTrue(rows[2]["issues"])
                self.assertTrue(all(row["reading"] is None for row in rows[3:]))
                self.assertEqual(bus.packets, REQUESTS[:3])

    def test_late_reply_during_next_request_cannot_supply_that_joints_reading(self):
        class DelayedBus(FaultBus):
            def write(self, packet):
                count = super().write(packet)
                if packet[2] == 1:
                    self.previous = bytes(self._reply)
                    self._reply.clear()
                if packet[2] == 2:
                    self._reply[:0] = self.previous
                return count

        bus = DelayedBus(self.arm)
        rows = self.scan(bus)
        self.assertEqual([r["status"] for r in rows], ["silent", "invalid_reply"] + ["read"] * 4)
        self.assertIsNone(rows[1]["reading"])
        self.assertEqual(bus.packets, REQUESTS)

    def test_stale_input_before_first_read_aborts_without_clearing_or_transmitting(self):
        bus = FaultBus(self.arm)
        bus._reply.extend(b"other traffic")
        rows = self.scan(bus)
        self.assertEqual([r["status"] for r in rows], ["io_error"] + ["not_attempted"] * 5)
        self.assertEqual(bus.resets, 0)
        self.assertEqual(bus.packets, [])

    def test_register_identity_and_telemetry_are_checked_per_motor(self):
        bus = FaultBus(self.arm)
        bus.images[1][5] = 2
        bus.images[2][3] = 0
        bus.images[3][62] = 92
        bus.images[4][63] = 48
        bus.images[5][69] = 100
        bus.images[6][65] = 4
        bus.images[6][56] -= 3
        rows = self.scan(bus)
        self.assertEqual([r["status"] for r in rows], ["invalid_data"] * 2 + ["review"] * 4)
        self.assertIsNone(rows[0]["reading"])
        self.assertIsNone(rows[1]["reading"])
        for row, key in zip(rows[2:], ("Voltage", "Temperature", "Current", "fault")):
            self.assertIn(key, " ".join(row["issues"]))
        self.assertEqual(rows[5]["goal_gap_counts"], 3)
        self.assertEqual(rows[5]["reading"]["fault"], 4)


PORT = "/dev/cu.synthetic"
FLAGS = ["--original-arm", "--supported", "--clear", "--approve-read"]
ARGS = ["diagnose", "--port", PORT, *FLAGS]


class DiagnosticCommandTests(TestCase):
    def setUp(self):
        self.arm = so101.reference()
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(so101_diagnose, "DIAGNOSTICS", self.directory))
        self.enterContext(patch.object(so101_read, "usb_ports", side_effect=AssertionError))
        self.open = self.enterContext(patch.object(so101_read, "open_port"))
        self.enterContext(patch.object(so101, "observe", side_effect=AssertionError))
        self.stderr = self.enterContext(redirect_stderr(StringIO()))
        self.stdout = self.enterContext(redirect_stdout(StringIO()))

    def test_missing_or_abbreviated_consent_never_opens_a_device(self):
        for missing in FLAGS:
            with self.subTest(missing=missing), self.assertRaises(SystemExit):
                so101.main([arg for arg in ARGS if arg != missing])
        for args in (["diagnose", *FLAGS], ARGS[:-1] + ["--approve"], ARGS + ["--train"],
                     ARGS + ["--port", "/dev/cu.other"]):
            with self.assertRaises(SystemExit):
                so101.main(args)
        self.open.assert_not_called()
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_local_json_has_six_rows_no_port_no_pose_and_closes_before_saving(self):
        bus = FaultBus(self.arm)
        self.open.return_value.__enter__.return_value = bus
        self.open.return_value.__exit__.side_effect = lambda *_: self.assertEqual(
            list(self.directory.iterdir()), [])
        self.assertEqual(so101.main(ARGS + ["--json"]), 0)
        self.open.assert_called_once_with(PORT, 1_000_000)
        self.open.return_value.__exit__.assert_called_once()
        saved, = self.directory.iterdir()
        self.assertEqual(saved.suffix, ".json")
        self.assertEqual(saved.stat().st_mode & 0o077, 0)
        self.assertNotIn(PORT, self.stdout.getvalue() + self.stderr.getvalue())
        report = json.loads(self.stdout.getvalue())
        self.assertEqual(report, so101.load(saved))
        self.assertEqual(report["kind"], "bus-diagnostic")
        self.assertEqual(report["read_count"], 6)
        self.assertFalse(report["motion_permitted"])
        self.assertNotIn("publication", report)
        self.assertNotIn("samples", report)
        with self.assertRaises(ValueError):
            so101.summarize(report, self.arm)
        self.assertEqual(bus.packets, REQUESTS)

    def test_table_keeps_later_readings_and_separate_reports_on_stop_or_silence(self):
        for fault, code in (("partial_header", 1), ("interrupt", 130), ("all_silent", 1)):
            bus = FaultBus(self.arm, None if fault == "all_silent" else 2, fault)
            self.open.return_value.__enter__.return_value = bus
            with redirect_stdout(StringIO()) as stdout:
                self.assertEqual(so101.main(ARGS), code)
            table = stdout.getvalue()
            self.assertIn("gripper", table)
            if fault == "partial_header":
                self.assertIn("5/6 decoded", table)
                self.assertIn("2 of 77 bytes", table)
                self.assertIn("12.7", table)
            if fault == "all_silent":
                self.assertIn("Voltage unknown", table)
                self.assertNotIn("12.7", table)
        self.assertEqual(len(list(self.directory.glob("*.json"))), 3)
        self.assertEqual(self.open.return_value.__exit__.call_count, 3)

    def test_report_with_six_replies_and_one_warning_exits_nonzero(self):
        self.open.return_value.__enter__.return_value = FaultBus(self.arm, 1, "review")
        self.assertEqual(so101.main(ARGS), 1)
        self.assertIn("6/6 decoded", self.stdout.getvalue())
        self.assertIn("Zero goal", self.stdout.getvalue())
