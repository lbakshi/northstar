"""Local Practice previews stay outside Skydive's pilot command path."""

from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from adapters.skydive import server as sky


class PracticePortalTests(unittest.TestCase):
    def test_isolated_site_does_not_read_a_live_snapshot_or_dispatch(self):
        with (patch.object(sky, "CONFIG", {"practice_only": True}, create=True),
              patch.object(sky, "LINK", None), patch.object(sky, "live") as read):
            status, body, _ = self.request("do_GET", "/live")
            self.assertEqual(status, 200)
            self.assertIsNone(json.loads(body))
            read.assert_not_called()
            self.assertEqual(self.request("do_POST", "/pilot", b'{"action":"move"}',
                                          **{"X-Skydive": "pilot"})[0], 403)

    def request(self, method, path, body=b"", *, handler=sky.Handler, **headers):
        request = handler.__new__(handler)
        request.server = SimpleNamespace(server_port=8765)
        request.headers = {
            "Host": "127.0.0.1:8765", "Origin": "http://127.0.0.1:8765",
            "Content-Type": "application/json", "X-Skydive": "practice",
            "Content-Length": str(len(body)), **headers,
        }
        request.path = path
        request.rfile = BytesIO(body)
        request.wfile = BytesIO()
        request.send_response = Mock()
        request.send_error = Mock()
        request.send_header = Mock()
        request.end_headers = Mock()
        getattr(request, method)()
        if request.send_error.called:
            return request.send_error.call_args.args[0], None, request
        return request.send_response.call_args.args[0], request.wfile.getvalue(), request

    def test_local_config_exposes_profile_and_gripper_tool(self):
        with patch.object(sky, "CONFIG", {"pi": False, "profile": sky.PROFILE}, create=True):
            status, body, _ = self.request("do_GET", "/config")
            self.assertEqual(status, 200)
            data = json.loads(body)
            self.assertEqual(data["practice"]["arm_id"], sky.PROFILE["arm_id"])
            self.assertEqual(set(data["practice"]["scenes"]), {"direct", "crossing", "blocked"})
            self.assertEqual(data["practice"]["lens"]["width"], 800)
            self.assertEqual(sky.geometry()[5]["name"], "gripper")
            self.assertEqual(sky.geometry()[5]["tool_m"], data["practice"]["tool_m"])
            self.assertEqual(self.request("do_GET", "/perception.js")[0], 200)
            with patch.object(sky, "LINK", object()):
                self.assertNotIn("practice", json.loads(self.request("do_GET", "/config")[1]))
                self.assertEqual(self.request("do_GET", "/practice.js")[0], 404)
                self.assertEqual(self.request("do_GET", "/perception.js")[0], 404)
            with patch.object(sky, "CONFIG", {"pi": True}):
                self.assertNotIn("practice", json.loads(self.request("do_GET", "/config")[1]))
            class Peer(sky.Handler):
                remote = True
            self.assertNotIn("practice", json.loads(self.request("do_GET", "/config", handler=Peer)[1]))
            self.assertEqual(self.request("do_GET", "/practice.js", handler=Peer)[0], 404)
            self.assertEqual(self.request("do_GET", "/perception.js", handler=Peer)[0], 404)

    def test_valid_preview_uses_fixed_simulation_process(self):
        result = dict(simulation=True, motion_permitted=False, scene="crossing",
                      arm_id=sky.PROFILE["arm_id"], reason="reached", samples=[])
        with (patch.object(sky, "CONFIG", {"pi": False}, create=True),
              patch.object(Path, "is_file", return_value=True),
              patch.object(sky.subprocess, "run", return_value=SimpleNamespace(
                  returncode=0, stdout=json.dumps(result))) as process):
            body = b'{"scene":"crossing","goal_counts":[2047,2047,2047,2047,2047,2047]}'
            status, payload, response = self.request("do_POST", "/practice/preview", body)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(payload), result)
            self.assertIn(("Content-Type", "application/json"),
                          [c.args for c in response.send_header.call_args_list])
            args = process.call_args.args[0]
            self.assertEqual(args[1:], ["-B", "-m", "sim.so101.planning.skydive"])
            self.assertEqual(process.call_args.kwargs["cwd"], sky.ROOT)
            self.assertEqual(process.call_args.kwargs["timeout"], 30)
            self.assertEqual(json.loads(process.call_args.kwargs["input"]), json.loads(body))
            self.assertFalse(process.call_args.kwargs["check"])
            self.assertTrue(sky.PREVIEW_BUSY.acquire(blocking=False))
            sky.PREVIEW_BUSY.release()

    def test_denies_remote_pi_and_pilot_sessions(self):
        class Peer(sky.Handler):
            remote = True
        body = b'{"scene":"direct"}'
        with (patch.object(sky, "CONFIG", {"pi": False}, create=True),
              patch.object(sky.subprocess, "run") as process):
            cases = (
                dict(handler=Peer), dict(Origin="http://wrong"),
                dict(Host="remote.example"), dict(**{"X-Skydive": "pilot"}),
                dict(**{"Content-Type": "text/plain"}),
            )
            for options in cases:
                self.assertEqual(self.request("do_POST", "/practice/preview", body, **options)[0], 403)
            with patch.object(sky, "LINK", object()):
                self.assertEqual(self.request("do_POST", "/practice/preview", body)[0], 403)
            for flag in ("pi", "peer", "physical"):
                with patch.object(sky, "CONFIG", {flag: True}):
                    self.assertEqual(self.request("do_POST", "/practice/preview", body)[0], 403)
            process.assert_not_called()

    def test_bad_shape_size_and_scene_refuse_before_simulation(self):
        with (patch.object(sky, "CONFIG", {"pi": False}, create=True),
              patch.object(sky.subprocess, "run") as process):
            for body in (b"[]", b"{}", b'{"scene":"elsewhere"}',
                         b'{"scene":"wrist","goal_counts":[1,2,3,4,5,6]}',
                         b'{"scene":"direct","goal_counts":[true,2,3,4,5,6]}',
                         b'{"scene":"direct","extra":1}', b"x" * 1025):
                status, payload, _ = self.request("do_POST", "/practice/preview", body)
                self.assertEqual(status, 400, body[:80])
                self.assertIn("error", json.loads(payload))
            process.assert_not_called()

    def test_busy_missing_environment_invalid_and_timeout(self):
        body = b'{"scene":"direct"}'
        with (patch.object(sky, "CONFIG", {"pi": False}, create=True),
              patch.object(Path, "is_file", return_value=False)):
            status, payload, _ = self.request("do_POST", "/practice/preview", body)
            self.assertEqual(status, 503)
            self.assertIn("practice setup", json.loads(payload)["error"])
        with (patch.object(sky, "CONFIG", {"pi": False}, create=True),
              patch.object(Path, "is_file", return_value=True),
              patch.object(sky.subprocess, "run") as process):
            self.assertTrue(sky.PREVIEW_BUSY.acquire(blocking=False))
            try:
                self.assertEqual(self.request("do_POST", "/practice/preview", body)[0], 429)
            finally:
                sky.PREVIEW_BUSY.release()
            process.return_value = SimpleNamespace(returncode=2, stdout='{"error":"bad pose"}')
            self.assertEqual(self.request("do_POST", "/practice/preview", body)[0], 400)
            process.return_value = SimpleNamespace(returncode=1, stdout="internal output")
            self.assertEqual(self.request("do_POST", "/practice/preview", body)[0], 503)
            process.side_effect = sky.subprocess.TimeoutExpired("simulation", 30)
            self.assertEqual(self.request("do_POST", "/practice/preview", body)[0], 503)


if __name__ == "__main__":
    unittest.main()
