"""The optional scene relay cannot send commands or change a supervised stream."""

from contextlib import nullcontext
import json
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from adapters.skydive import astra_peer


class FakeStream:
    def __init__(self, socket, stop, *, permitted, slow_scan, observer):
        self.socket = socket
        self.observer = observer
        self.permitted = permitted

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class SceneSenderTests(unittest.TestCase):
    def setUp(self):
        self.stamp = int(time.time() * 1000)
        self.scene = {
            "device_id": astra_peer.ARM,
            "frame": "nominal_arm_base_mm",
            "capture_ms": self.stamp,
            "points": [[-1.2, 2, 3.5, 20, 30, 40, self.stamp - 1000]],
        }
        self.feeds = []

        def connect(*args, **kwargs):
            feed = SimpleNamespace(send=Mock())
            self.feeds.append(feed)
            return nullcontext(feed)

        for target, replacement in (
            ("websockets.sync.client.connect", connect),
            ("adapters.skydive.astra_peer.Stream", FakeStream),
        ):
            active = patch(target, replacement)
            active.start()
            self.addCleanup(active.stop)
        self.https = patch.object(astra_peer, "HTTPSConnection")
        self.client = self.https.start()
        self.addCleanup(self.https.stop)
        self.client.return_value.getresponse.return_value.status = 204

    def test_permitted_connection_sends_only_geometry_to_fixed_https_endpoint(self):
        with astra_peer.connection("synthetic-password", permitted=True) as session:
            self.assertTrue(session.publish_scene(self.scene))
            self.assertIs(session.socket, self.feeds[0])
            self.assertIs(session.observer, self.feeds[1])
        self.client.assert_called_once_with(astra_peer.HOST, timeout=1)
        args, kwargs = self.client.return_value.request.call_args
        self.assertEqual(args[:2], ("POST", "/astra/scene"))
        self.assertEqual(json.loads(args[2]), self.scene)
        self.assertEqual(set(json.loads(args[2])),
                         {"device_id", "frame", "capture_ms", "points"})
        self.assertEqual(kwargs["headers"]["X-Skydive"], "scene")
        self.assertEqual(kwargs["headers"]["Origin"], astra_peer.ORIGIN)
        self.assertEqual(kwargs["headers"]["Authorization"],
                         astra_peer.peer_headers("synthetic-password")["Authorization"])
        self.assertNotIn(b"synthetic-password", args[2])
        self.assertFalse(any(feed.send.called for feed in self.feeds))
        self.client.return_value.close.assert_called_once()

    def test_unpermitted_connection_has_no_publisher(self):
        with astra_peer.connection("synthetic-password", permitted=False) as session:
            self.assertFalse(hasattr(session, "publish_scene"))
        self.client.assert_not_called()
        self.assertEqual(len(self.feeds), 1)

    def test_invalid_or_oversized_payload_is_never_sent(self):
        invalid = (
            dict(self.scene, jpeg="private-image"),
            dict(self.scene, goal="move"),
            dict(self.scene, points=[[1, 2, 3, 20, 30, 40, self.stamp, "move"]]),
            dict(self.scene, points=[[float("nan"), 2, 3, 20, 30, 40, self.stamp]]),
            dict(self.scene, points=[[1, 2, 3, 20, 30, 40, self.stamp]] * 4097),
            dict(self.scene, capture_ms=self.stamp - 120_001),
        )
        with astra_peer.connection("synthetic-password", permitted=True) as session:
            for payload in invalid:
                with self.subTest(payload=str(payload)[:60]):
                    self.assertFalse(session.publish_scene(payload))
        self.client.assert_not_called()
        self.assertFalse(any(feed.send.called for feed in self.feeds))

    def test_unsupported_and_failed_relay_never_raise_or_send_stream_commands(self):
        with astra_peer.connection("synthetic-password", permitted=True) as session:
            for status in (401, 403, 404, 409, 500):
                self.client.return_value.getresponse.return_value.status = status
                self.assertFalse(session.publish_scene(self.scene))
            self.client.return_value.request.side_effect = OSError("offline")
            self.assertFalse(session.publish_scene(self.scene))
        self.assertEqual(self.client.return_value.close.call_count, 6)
        self.assertFalse(any(feed.send.called for feed in self.feeds))


if __name__ == "__main__":
    unittest.main()
