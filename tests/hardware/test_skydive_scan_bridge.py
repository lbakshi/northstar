"""Offline bridge admission checks for the distinct slow-scan action."""

import io
import base64
import json
import time
import unittest
from unittest.mock import MagicMock, Mock, patch

from adapters.skydive import bridge as bridge_module
from adapters.skydive.bridge import Bridge


class SlowScanBridgeTests(unittest.TestCase):
    def setUp(self):
        self.bridge = Bridge(True, None, "test")
        self.bridge.process = Mock(stdin=io.BytesIO())
        self.bridge.process.poll.return_value = None
        self.capture = time.time_ns() // 1_000_000
        self.pose = [2000] * 6
        self.goals = [2000] * 6
        self.client = ("local", "window")
        self.bridge.sample = dict(
            ms=self.capture,
            capture=self.capture,
            row=[self.pose, self.goals],
            bounds=[[-500, 600]] * 6,
            faults=[False] * 6,
            torque=[1] * 6,
            state="Holding", busy=[],
            generation="session",
            slow_scan=dict(version=1, limit_counts=64, active=False),
        )
        self.bridge.observed[self.capture] = ("session", [self.pose, self.goals])
        self.request = dict(
            action="scan",
            generation="session",
            capture=self.capture,
            pose=self.pose,
            goals=self.goals,
            delta=[64, 0, 0, 0, 0, 0],
        )

    def writes(self):
        return [json.loads(line) for line in self.bridge.process.stdin.getvalue().splitlines()]

    def reject(self, request=None):
        with self.assertRaises(ValueError):
            self.bridge.command(self.request if request is None else request, self.client)
        self.assertEqual(self.writes(), [])

    def test_scan_is_distinct_pan_only_dispatch(self):
        self.bridge.command(self.request, self.client)
        self.assertEqual([row["action"] for row in self.writes()], ["watch", "scan"])
        self.assertEqual(self.writes()[1]["delta"], [64, 0, 0, 0, 0, 0])
        self.assertEqual(self.bridge.scan_pending, "session")

    def test_missing_or_invalid_capability_fails_closed(self):
        for capability in (None, {}, dict(version=2, limit_counts=64, active=False),
                           dict(version=1, limit_counts=65, active=False),
                           dict(version=1, limit_counts=64, active=0)):
            with self.subTest(capability=capability):
                if capability is None:
                    self.bridge.sample.pop("slow_scan", None)
                else:
                    self.bridge.sample["slow_scan"] = capability
                self.reject()

    def test_rejects_malformed_delta_and_travel(self):
        for delta in ([0] * 6, [65, 0, 0, 0, 0, 0], [True, 0, 0, 0, 0, 0],
                      [1, 1, 0, 0, 0, 0], [1, 0, 0, 0, 0], "1,0,0,0,0,0",
                      [1, 0, 0, 0, 0, False], [-65, 0, 0, 0, 0, 0]):
            with self.subTest(delta=delta):
                self.reject(dict(self.request, delta=delta))
        self.bridge.sample["bounds"][0] = [-20, 20]
        self.reject()
        # The Pi targets measured pan plus delta; goal-relative travel alone
        # can admit a target past the measured-start limit.
        self.bridge.sample["bounds"][0] = [-64, 64]
        self.pose[0] = 2010
        self.reject()

    def test_requires_fresh_matching_powered_fault_free_hold(self):
        variants = (
            dict(state="Moving"), dict(state="Passive"), dict(torque=[1] * 5 + [0]),
            dict(torque=[True] * 6), dict(busy=[0]), dict(ms=self.capture - 26),
            dict(torque=None), dict(faults=[True] + [False] * 5),
            dict(generation="other"), dict(ms=self.capture - 1000),
        )
        for changes in variants:
            with self.subTest(changes=changes):
                self.bridge.sample.update(changes)
                self.reject()
                self.bridge.sample.update(
                    state="Holding", busy=[], torque=[1] * 6, faults=[False] * 6,
                    generation="session", ms=self.capture,
                )
        self.reject(dict(self.request, capture=self.capture - 400))
        self.reject(dict(self.request, pose=[2001] + self.pose[1:]))
        self.reject(dict(self.request, goals=[2001] + self.goals[1:]))
        self.bridge.observed[self.capture] = ("other", [self.pose, self.goals])
        self.reject()

    def test_pending_and_active_scan_block_joint_commands_but_allow_stop_and_watch(self):
        self.bridge.command(self.request, self.client)
        self.bridge.process.stdin = io.BytesIO()
        self.bridge.sample["state"] = "Moving"
        self.bridge.sample["busy"] = []
        self.bridge.sample["drag_ms"] = 350
        for action in ("add", "drag", "move", "engage"):
            with self.subTest(action=action):
                with self.assertRaisesRegex(ValueError, "Slow scan owns"):
                    self.bridge.command(dict(self.request, action=action, joint=4, target=2020), self.client)
        self.assertEqual(self.writes(), [])
        self.bridge.command(dict(self.request, action="watch"), ("peer", "other"))
        self.assertEqual(self.writes(), [])
        self.bridge.command(dict(self.request, action="watch"), self.client)
        self.assertEqual(self.writes(), [dict(action="watch", capture=self.capture)])
        self.bridge.sample["slow_scan"]["active"] = True
        self.bridge.scan_pending = None
        with self.assertRaisesRegex(ValueError, "Slow scan owns"):
            self.bridge.command(dict(self.request, action="add"), self.client)
        self.bridge.command(dict(action="stop"), self.client)
        self.assertEqual(self.writes()[-1], dict(action="stop"))

    def test_ordinary_move_without_scan_support_still_works(self):
        del self.bridge.sample["slow_scan"]
        self.bridge.command(dict(self.request, action="move"), self.client)
        self.assertEqual([row["action"] for row in self.writes()], ["watch", "move"])

    def test_new_inactive_generation_clears_pending_latch(self):
        self.bridge.scan_pending = "session"
        self.bridge.validate = lambda row: True
        sample = dict(self.bridge.sample, id="test", generation="next", slow_scan=dict(
            version=1, limit_counts=64, active=False),
            jpeg=base64.b64encode(b"\xff\xd8mock").decode())
        process = MagicMock()
        process.stdout = [json.dumps(sample).encode()]
        context = MagicMock()
        context.__enter__.return_value = process
        with patch.object(bridge_module, "connect", return_value=context), patch.object(
            bridge_module.time, "sleep", side_effect=RuntimeError("end mock stream")
        ), self.assertRaisesRegex(RuntimeError, "end mock stream"):
            self.bridge.run()
        self.assertIsNone(self.bridge.scan_pending)


if __name__ == "__main__":
    unittest.main()
