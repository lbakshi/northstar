"""The tabletop comparison is a local, synthetic Skydive practice page."""

from io import BytesIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from adapters.skydive import server as sky


class WorkspacePortalTests(TestCase):
    def get_workspace(self, handler=sky.Handler):
        request = handler.__new__(handler)
        request.server = SimpleNamespace(server_port=8765)
        request.headers = {"Host": "127.0.0.1:8765"}
        request.path = "/workspace"
        request.wfile = BytesIO()
        request.send_response = Mock()
        request.send_error = Mock()
        request.send_header = Mock()
        request.end_headers = Mock()
        request.do_GET()
        if request.send_error.called:
            return request.send_error.call_args.args[0], b"", None
        self.assertEqual(request.send_response.call_count, 1)
        mime = next(
            call.args[1] for call in request.send_header.call_args_list
            if call.args[0] == "Content-Type"
        )
        return request.send_response.call_args.args[0], request.wfile.getvalue(), mime

    def test_local_practice_page_uses_generated_synthetic_comparison(self):
        with patch.object(sky, "LINK", None), patch.object(sky, "CONFIG", {"pi": False}, create=True):
            status, body, mime = self.get_workspace()
        self.assertEqual(status, 200)
        self.assertEqual(mime, "text/html; charset=utf-8")
        self.assertIn(b"Active perception", body)
        self.assertIn(b'id="scene"', body)
        self.assertIn(b'id="camera"', body)
        self.assertNotIn(b"__WORKSPACE_JSON__", body)
        self.assertNotIn(b"/pilot", body)

    def test_pi_mode_and_peer_cannot_open_comparison(self):
        class Peer(sky.Handler):
            remote = True

        with patch.object(sky, "LINK", None), patch.object(sky, "CONFIG", {"pi": True}, create=True):
            self.assertEqual(self.get_workspace()[0], 404)
        with patch.object(sky, "LINK", object()), patch.object(sky, "CONFIG", {"pi": False}, create=True):
            self.assertEqual(self.get_workspace()[0], 404)
        with patch.object(sky, "LINK", None), patch.object(sky, "CONFIG", {"pi": False}, create=True):
            self.assertEqual(self.get_workspace(Peer)[0], 404)

    def test_comparison_has_no_write_route(self):
        request = sky.Handler.__new__(sky.Handler)
        request.server = SimpleNamespace(server_port=8765)
        request.headers = {"Host": "127.0.0.1:8765"}
        request.path = "/workspace"
        request.send_error = Mock()
        with patch.object(sky, "LINK", None):
            request.do_POST()
        request.send_error.assert_called_once_with(403)
