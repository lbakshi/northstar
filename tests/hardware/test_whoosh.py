import io
import json
import socket
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from adapters.hardware.whoosh import query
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
