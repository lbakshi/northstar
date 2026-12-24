import io
import json
import socket
import struct
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from adapters.hardware.whoosh import input_routes, query, receiver_config, receiver_state, verify_craft
from adapters.hardware.whoosh_video import capture
from coordination.astra.whoosh import observe, session
from interfaces.commands.whoosh import validate


class WhooshTests(unittest.TestCase):
    def exchange(self, reply):
        left, right = socket.socketpair()
        with left, right:
            right.sendall(reply)
            right.shutdown(socket.SHUT_WR)
            result = query(left.fileno(), 108)
            self.assertEqual(right.recv(6), b"$M<\x00ll")
            return result

    def test_msp(self):
        self.assertEqual(self.exchange(b"$M>\x06l" + bytes(6) + b"j"), bytes(6))

    def test_bad_frames(self):
        for frame in (b"$M>\x00lx", b"$M>\x00mm", b"$M!\x00ll", b"$M>"):
            with self.assertRaises((ValueError, OSError)):
                self.exchange(frame)

    def test_no_motor_request(self):
        with self.assertRaises(ValueError):
            query(-1, 214)

    def test_stale(self):
        with patch("time.monotonic", side_effect=[1, 2]), self.assertRaises(TimeoutError):
            observe({}, dict, "usb")

    def test_interactive(self):
        profile = dict(vehicle_id="whoosh-01", revision=1, frame="test", actions=["observe", "stop"])
        request = dict(vehicle_id="whoosh-01", observation_id="abc", action="observe")
        output = io.StringIO()
        lines = json.dumps(request) + '\n{"stop":true}\n'
        with patch("sys.stdin", io.StringIO(lines)), redirect_stdout(output), patch(
                "coordination.astra.whoosh.uuid4") as uid:
            uid.return_value.hex = "abc"
            session(profile, dict, "synthetic", None)
        rows = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(len(rows), 2)
        self.assertFalse(rows[0]["flight_enabled"])
        for change in (dict(action="arm"), dict(vehicle_id="other"), dict(observation_id="old")):
            with self.assertRaises(ValueError):
                validate({**request, **change}, rows[0])

    def test_video(self):
        with self.assertRaises(ValueError):
            capture("0")
        with patch("subprocess.run") as run:
            run.return_value.stdout = b"\xff\xd8\xff\xd9"
            self.assertEqual(capture("Receiver")["jpeg_base64"], "/9j/2Q==")
            run.return_value.stdout = b""
            with self.assertRaises(ValueError):
                capture("Receiver")

    def test_serial_crsf(self):
        config = receiver_config(struct.pack("<I", 8), bytes([9]))
        self.assertEqual(config["inputs"], ["serial"])
        self.assertEqual(config["serial_protocol"], "CRSF")
        spi = receiver_config(struct.pack("<I", 1 << 25), bytes([9]) + bytes(16))
        self.assertIsNone(spi["serial_protocol"])

    def test_loss_suppresses_fallback_channels(self):
        status = bytes(15) + bytes([2, 0, 0, 29]) + struct.pack("<I", 1048580)
        state = receiver_state(status, bytes(32))
        self.assertTrue(state["rx_loss"])
        self.assertEqual(state["channel_count"], 16)
        self.assertIsNone(state["channels_us"])

    def test_receiver_clear(self):
        status = bytes(16) + bytes([29]) + bytes(4)
        state = receiver_state(status, struct.pack("<4H", 1500, 1500, 1500, 885))
        self.assertFalse(state["rx_loss"])
        self.assertEqual(state["channels_us"][-1], 885)
        with self.assertRaises(struct.error):
            receiver_state(status[:-1], bytes(32))

    def test_craft_assignment(self):
        with patch("adapters.hardware.whoosh.query", return_value=b"AIR65 R") as read:
            self.assertEqual(verify_craft(5, {"craft_name": "AIR65 R"}), "AIR65 R")
            read.assert_called_once_with(5, 10)
            with self.assertRaises(ValueError):
                verify_craft(5, {"craft_name": "other"})

    def test_usb_routes(self):
        mapping = bytes([0, 1, 3, 2])
        modes = bytes([0, 0, 32, 48, 50, 1, 0, 0])
        route = input_routes(bytes([0, 1]), modes, mapping)
        self.assertFalse(route["msp_override_listed"])
        self.assertEqual(route["switch_ranges"]["msp_override"], [])
        self.assertEqual(route["switch_ranges"]["arm"][0]["start_us"], 1700)
        self.assertEqual(route["input_channels"]["throttle"], 3)
        route = input_routes(bytes([0, 50]), bytes([50, 2, 16, 32]), mapping)
        self.assertTrue(route["msp_override_listed"])
        self.assertEqual(route["switch_ranges"]["msp_override"][0]["aux"], 3)

    def test_invalid_routing(self):
        with self.assertRaises(ValueError):
            input_routes(bytes([0]), bytes(4), bytes(4))
        with self.assertRaises(struct.error):
            input_routes(bytes([0]), bytes(3), bytes(range(4)))

    def test_air65_return_telemetry(self):
        before = receiver_config(bytes.fromhex("08004410"), bytes([9]))
        after = receiver_config(bytes.fromhex("08044410"), bytes([9]))
        self.assertFalse(before["telemetry_feature_enabled"])
        self.assertEqual(after, {**before, "telemetry_feature_enabled": True})
