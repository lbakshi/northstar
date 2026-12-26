"""The bench scene relay is a passive, authenticated, process-local snapshot."""

import base64
from io import BytesIO
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from adapters.skydive import peer, server


class SceneRelayTests(unittest.TestCase):
    def setUp(self):
        # The clearing frame is one millisecond newer and must never be future-dated.
        self.stamp = int(time.time() * 1000) - 1
        self.scene = {
            "device_id": server.PROFILE["arm_id"],
            "frame": "nominal_arm_base_mm",
            "capture_ms": self.stamp,
            "points": [[1.25, -2, 3, 200, 100, 0, self.stamp]],
        }
        for name, value in (("LINK", object()), ("CONFIG", {"pi": True}), ("SCENE", None)):
            active = patch.object(server, name, value, create=True)
            active.start()
            self.addCleanup(active.stop)
        access = patch.object(peer, "ACCESS")
        access_file = access.start()
        access_file.is_file.return_value = True
        self.addCleanup(access.stop)
        sessions = patch.object(peer.signin, "Sessions", return_value=SimpleNamespace(
            valid=lambda request: request.headers.get("Cookie") == "viewer"))
        sessions.start()
        self.addCleanup(sessions.stop)
        self.local = server.Handler
        self.remote = peer.gateway_handler(
            server.Handler, "example.test", "test-only"
        )

    def request(self, http, path, *, method="GET", scene=None, headers=None):
        remote = http is self.remote
        host = "example.test" if remote else "127.0.0.1:8765"
        origin = ("https://" if remote else "http://") + host
        given = {
            "Host": host, "Origin": origin, "Content-Type": "application/json",
            "X-Skydive": "scene",
        }
        if remote:
            given.update({
                "X-Forwarded-Proto": "https",
                "Authorization": "Basic " + base64.b64encode(b"peer:test-only").decode(),
            })
        if headers:
            given.update(headers)
        body = None if scene is None else (
            scene if isinstance(scene, bytes) else json.dumps(scene).encode()
        )
        if body is not None:
            given["Content-Length"] = str(len(body))
        request = http.__new__(http)
        request.server = SimpleNamespace(server_port=8765)
        request.headers = given
        request.path = path
        request.command = method
        request.rfile = BytesIO(body or b"")
        request.wfile = BytesIO()
        request.send_response = Mock()
        request.send_error = Mock()
        request.send_header = Mock()
        request.end_headers = Mock()
        getattr(request, "do_" + method)()
        if request.send_error.called:
            status = request.send_error.call_args.args[0]
        else:
            status = request.send_response.call_args.args[0]
        return status, request.wfile.getvalue(), [c.args for c in request.send_header.call_args_list]

    def test_remote_publish_and_late_local_or_remote_viewer(self):
        self.assertEqual(self.request(self.local, "/astra/scene")[0], 200)
        self.assertEqual(json.loads(self.request(self.local, "/astra/scene")[1]), None)
        self.assertEqual(self.request(self.remote, "/astra/scene", method="POST",
                                      scene=self.scene)[0], 204)
        for http in (self.local, self.remote):
            status, body, headers = self.request(http, "/astra/scene")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body), self.scene)
            self.assertIn(("Cache-Control", "no-store"), headers)
            config = json.loads(self.request(http, "/config")[1])
            self.assertTrue(config["scene_v1"])
        cleared = dict(self.scene, capture_ms=self.stamp + 1, points=[])
        self.assertEqual(self.request(self.remote, "/astra/scene", method="POST",
                                      scene=cleared)[0], 204)
        self.assertEqual(json.loads(self.request(self.local, "/astra/scene")[1]), cleared)
        self.assertEqual(self.request(self.remote, "/astra/scene", method="POST",
                                      scene=dict(self.scene, capture_ms=self.stamp + 1))[0], 409)

    def test_cookie_only_local_pilot_and_wrong_headers_cannot_publish(self):
        self.assertEqual(self.request(self.local, "/astra/scene", method="POST",
                                      scene=self.scene)[0], 403)
        self.assertEqual(self.request(self.remote, "/astra/scene", method="POST",
                                      scene=self.scene, headers={"Authorization": "", "Cookie": "viewer"})[0], 403)
        for headers in ({"Origin": "https://wrong.test"},
                        {"Content-Type": "text/plain"},
                        {"X-Skydive": "pilot"}):
            self.assertEqual(self.request(self.remote, "/astra/scene", method="POST",
                                          scene=self.scene, headers=headers)[0], 403)
        self.assertIsNone(json.loads(self.request(self.local, "/astra/scene")[1]))

    def test_rejects_bad_geometry_and_out_of_order_capture(self):
        self.assertEqual(self.request(self.remote, "/astra/scene", method="POST",
                                      scene=self.scene)[0], 204)
        bad = [
            dict(self.scene, device_id="other"),
            dict(self.scene, frame="camera"),
            dict(self.scene, points=[[1, 2, 3001, 1, 2, 3, self.stamp]]),
            dict(self.scene, points=[[1, 2, 3, True, 2, 3, self.stamp]]),
            dict(self.scene, points=[[1, 2, 3, 1, 2, 3, self.stamp + 1]]),
            dict(self.scene, points=[[1, 2, 3, 1, 2, 3, self.stamp, "image"]]),
            dict(self.scene, points=[[1, 2, 3, 1, 2, 3, self.stamp]], pilot=True),
            dict(self.scene, capture_ms=self.stamp - 120_001),
            dict(self.scene, capture_ms=self.stamp + 120_000),
            dict(self.scene, points=[[1, 2, 3, 1, 2, 3, self.stamp]] * 4097),
            b'{"device_id":"x","frame":"nominal_arm_base_mm","capture_ms":NaN,"points":[]}',
            b"x" * (server.SCENE_MAX_BYTES + 1),
        ]
        for scene in bad:
            with self.subTest(scene=str(scene)[:80]):
                self.assertEqual(self.request(self.remote, "/astra/scene", method="POST",
                                              scene=scene)[0], 400)
        older = dict(self.scene, capture_ms=self.stamp - 1, points=[])
        self.assertEqual(self.request(self.remote, "/astra/scene", method="POST",
                                      scene=older)[0], 409)
        self.assertEqual(json.loads(self.request(self.local, "/astra/scene")[1]), self.scene)

    def test_no_link_has_no_scene_endpoint_or_advertisement(self):
        with patch.object(server, "LINK", None):
            self.assertEqual(self.request(self.local, "/astra/scene")[0], 404)
            self.assertEqual(self.request(self.remote, "/astra/scene", method="POST",
                                          scene=self.scene)[0], 403)
            self.assertNotIn("scene_v1", json.loads(self.request(self.local, "/config")[1]))
            self.assertNotIn("scene_v1", json.loads(self.request(self.remote, "/config")[1]))

    def test_transport_accepts_at_most_two_minutes_of_capture_age(self):
        with patch.object(server.time, "time", return_value=(self.stamp + 120_000) / 1000):
            self.assertEqual(self.request(self.remote, "/astra/scene", method="POST",
                                          scene=self.scene)[0], 204)
        with patch.object(server.time, "time", return_value=(self.stamp + 120_001) / 1000):
            self.assertEqual(self.request(self.remote, "/astra/scene", method="POST",
                                          scene=self.scene)[0], 400)

    def test_same_pair_support_and_appearance_only(self):
        rows = [[i, 0, 0, 255, 0, 0, self.stamp] for i in range(4)]
        scene = dict(self.scene, points=rows, patches=[[0, 1, 2]],
                     objects=[dict(kind="red", indices=[0, 1, 2, 3])])
        self.assertEqual(self.request(self.remote, "/astra/scene", method="POST", scene=scene)[0], 204)
        self.assertEqual(json.loads(self.request(self.local, "/astra/scene")[1]), scene)
        for invalid in (dict(scene, patches=[[0, 1, 4]]), dict(scene, patches=[[0, 1, 1]]),
                        dict(scene, objects=[dict(kind="private label", indices=[0, 1, 2, 3])]),
                        dict(scene, points=[[*rows[0][:6], self.stamp - 10], *rows[1:]])):
            self.assertEqual(self.request(self.remote, "/astra/scene", method="POST", scene=invalid)[0], 400)

    def test_optional_recognition_round_trips_without_changing_old_messages(self):
        self.assertEqual(self.request(self.remote, "/astra/scene", method="POST",
                                      scene=self.scene)[0], 204)
        self.assertEqual(json.loads(self.request(self.local, "/astra/scene")[1]), self.scene)
        for status in ("recognized", "distinct", "inconclusive", "learning"):
            for environment in (None, "0123456789abcdef"):
                with self.subTest(status=status, environment=environment):
                    scene = dict(self.scene, recognition={
                        "status": status, "environment": environment,
                        "confidence": 0 if environment is None else 1.0,
                    })
                    self.assertEqual(self.request(self.remote, "/astra/scene", method="POST",
                                                  scene=scene)[0], 204)
                    self.assertEqual(json.loads(self.request(self.local, "/astra/scene")[1]), scene)

    def test_rejects_unbounded_or_malformed_recognition(self):
        accepted = dict(self.scene, recognition={
            "status": "recognized", "environment": "0123456789abcdef", "confidence": 0.7,
        })
        self.assertEqual(self.request(self.remote, "/astra/scene", method="POST",
                                      scene=accepted)[0], 204)
        bad = (
            None, [], {},
            {"status": "known", "environment": None, "confidence": 0.5},
            {"status": "recognized", "environment": "0123456789abcdeF", "confidence": 0.5},
            {"status": "recognized", "environment": "0123456789abcde", "confidence": 0.5},
            {"status": "recognized", "environment": "environment name", "confidence": 0.5},
            {"status": "recognized", "environment": None, "confidence": True},
            {"status": "recognized", "environment": None, "confidence": -0.01},
            {"status": "recognized", "environment": None, "confidence": 1.01},
            {"status": "recognized", "environment": None, "confidence": float("nan")},
            {"status": "recognized", "environment": None, "confidence": float("inf")},
            {"status": "recognized", "environment": None, "confidence": 0.5,
             "label": "private text"},
        )
        for recognition in bad:
            with self.subTest(recognition=str(recognition)):
                scene = dict(self.scene, recognition=recognition)
                self.assertEqual(self.request(self.remote, "/astra/scene", method="POST",
                                              scene=scene)[0], 400)
                self.assertEqual(json.loads(self.request(self.local, "/astra/scene")[1]), accepted)


if __name__ == "__main__":
    unittest.main()
