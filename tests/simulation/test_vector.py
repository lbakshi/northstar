from types import SimpleNamespace
import io
import json
import unittest
from unittest.mock import patch

from interfaces.commands.vector import validate
from sim.vector.__main__ import PROFILE, session


class VectorPilot(unittest.TestCase):
    def test_reject(self):
        obs = dict(vehicle_id=PROFILE["vehicle_id"], observation_id="new")
        for changes in [dict(vehicle_id="other"), dict(observation_id="old"),
                        dict(turn_deg=1), dict(drive_mm=True), dict(drive_mm=51),
                        dict(drive_mm=float("nan")), dict(drive_mm=-51)]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate({**obs, "drive_mm": 10, **changes}, obs, PROFILE)

    def test_feedback_replay_and_stop(self):
        out = io.StringIO()
        step = json.dumps(dict(vehicle_id=PROFILE["vehicle_id"], observation_id="a", turn_deg=30))
        with patch("sim.vector.__main__.uuid.uuid4") as uid:
            uid.side_effect = [SimpleNamespace(hex=k) for k in "abcd"]
            session(io.StringIO(step + "\n" + step + '\n{"stop":true}\ninvalid\n'), out, (100, -30))
        start, moved, rejected, stopped = map(json.loads, out.getvalue().splitlines())
        self.assertIsNotNone(start["marker"])
        self.assertIsNone(moved["marker"])
        self.assertTrue(rejected["result"].startswith("rejected"))
        self.assertEqual(stopped["yaw_deg"], 27)
        self.assertEqual(stopped["result"], "stopped")
