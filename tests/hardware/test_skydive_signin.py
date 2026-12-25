import http.client
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from adapters.skydive import peer, signin


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


class PeerSignIn(unittest.TestCase):
    def setUp(self):
        gate = peer.gateway_handler(Handler, "example.test", "test-only")
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), gate)
        self.addCleanup(self.http.server_close)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.shutdown)
        access = patch.object(peer, "ACCESS")
        self.access = access.start()
        self.access.is_file.return_value = True
        self.addCleanup(access.stop)

    def request(self, path, body=None, cookie="", origin="https://example.test"):
        c = http.client.HTTPConnection(*self.http.server_address, timeout=2)
        c.request(
            "GET" if body is None else "POST",
            path,
            body,
            headers={
                "Host": "example.test",
                "X-Forwarded-Proto": "https",
                "Origin": origin,
                "Content-Type": "application/x-www-form-urlencoded",
                "Cookie": cookie,
            },
        )
        result = c.getresponse()
        result.read()
        c.close()
        return result

    def test_remember_and_revoke(self):
        login = "username=peer&password=test-only&remember=on"
        self.assertEqual(self.request("/live").status, 401)
        self.assertEqual(
            self.request("/login", login, origin="https://other.test").status, 403
        )
        self.assertEqual(
            self.request("/login", "username=peer&password=bad").status, 401
        )
        result = self.request("/login", login)
        self.assertEqual(result.status, 303)
        header = result.getheader("Set-Cookie")
        for flag in ["HttpOnly", "Secure", "SameSite=Lax", "Max-Age=604800", "Path=/"]:
            self.assertIn(flag, header)
        self.assertNotIn("test-only", header)
        token = header.split(";")[0]
        self.assertEqual(self.request("/live", cookie=token).status, 204)
        self.assertEqual(self.request("/cutlery/private", cookie=token).status, 404)
        self.access.is_file.return_value = False
        self.assertEqual(self.request("/live", cookie=token).status, 403)
        self.access.is_file.return_value = True
        self.assertEqual(self.request("/logout", "action=forget", token).status, 303)
        self.assertEqual(self.request("/live", cookie=token).status, 401)

    def test_session_expiry(self):
        login = "username=peer&password=test-only"
        header = self.request("/login", login).getheader("Set-Cookie")
        self.assertNotIn("Max-Age", header)
        token = header.split(";")[0]
        with patch.object(signin.time, "monotonic", return_value=10**12):
            self.assertEqual(self.request("/live", cookie=token).status, 401)
