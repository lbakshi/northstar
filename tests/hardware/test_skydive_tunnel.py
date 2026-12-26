import json
import io
from unittest.mock import patch, Mock
from adapters.skydive import peer
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

from adapters.skydive.delivery.tunnel import prepare
from adapters.skydive.peer import peer_password


class TunnelTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.host = "skydive.example.com"
        self.uid = str(uuid4())
        self.access = self.home / "peer-access.txt"
        self.access.write_text(
            "https://temporary.example.com\npeer\n" + "x" * 32 + "\n"
        )
        self.access.chmod(0o600)
        self.cred = self.home / "connector.json"
        self.cred.write_text(json.dumps({"TunnelID": self.uid}))
        self.cred.chmod(0o600)
        (self.home / "tunnel.json").write_text(
            json.dumps({"id": self.uid, "hostname": self.host})
        )

    def test_temporary_password_reuse(self):
        self.assertEqual(peer_password(self.access), "x" * 32)
        self.access.chmod(0o644)
        with self.assertRaises(PermissionError):
            peer_password(self.access)

    def test_restart(self):
        for port in [30001, 30002]:
            self.assertEqual(prepare(self.home, port), (self.host, "x" * 32))
            self.assertEqual(
                self.access.read_text().splitlines(),
                ["https://" + self.host, "peer", "x" * 32],
            )
            self.assertEqual(self.access.stat().st_mode & 0o777, 0o600)
            config = json.loads((self.home / "ingress.yml").read_text())
            self.assertEqual(
                config["ingress"],
                [
                    {"hostname": self.host, "service": f"http://127.0.0.1:{port}"},
                    {"service": "http_status:404"},
                ],
            )

    def test_invalid_credentials(self):
        self.cred.chmod(0o644)
        with self.assertRaises(PermissionError):
            prepare(self.home, 30001)
        self.cred.chmod(0o600)
        self.cred.write_text(json.dumps({"TunnelID": str(uuid4())}))
        with self.assertRaises(ValueError):
            prepare(self.home, 30001)

    def test_missing_access_stays_revoked(self):
        self.access.unlink()
        with self.assertRaises(FileNotFoundError):
            prepare(self.home, 30001)
        self.assertFalse(self.access.exists())

    def test_discarded_tunnel_replaced_without_rotating_login(self):
        def connector(name):
            process = Mock()
            process.stderr = io.StringIO(
                f"https://{name}.trycloudflare.com\n"
                "ERR Unauthorized: Tunnel not found\n"
                "must not wait for EOF\n"
            )
            return process

        old, new = connector("first"), connector("second")
        with (
            patch.object(peer, "ACCESS", self.access),
            patch.object(peer.subprocess, "Popen", side_effect=[old, new]) as spawn,
            patch.object(peer.time, "sleep", side_effect=[None, InterruptedError]),
            patch.object(peer, "ThreadingHTTPServer") as server,
            patch.object(peer, "gateway_handler") as handler,
            patch.object(peer.threading, "Thread"),
            self.assertRaises(InterruptedError),
        ):
            peer.launch(object, reuse=True)
        self.assertEqual(spawn.call_count, 2)
        self.assertEqual(
            server.return_value.__enter__.return_value.shutdown.call_count, 2
        )
        self.assertEqual(handler.call_count, 2)
        for process in old, new:
            process.terminate.assert_called_once()
            process.wait.assert_called_once()
        self.assertEqual(peer_password(self.access), "x" * 32)
        self.assertEqual(
            self.access.read_text().splitlines()[0], "https://second.trycloudflare.com"
        )

    def test_revocation_during_backoff_stops_replacement(self):
        with (
            patch.object(peer, "ACCESS", self.access),
            patch.object(peer, "run_tunnel") as run,
            patch.object(peer.time, "sleep", side_effect=lambda _: self.access.unlink()),
        ):
            peer.launch(object, reuse=True)
        run.assert_called_once()
        self.assertFalse(self.access.exists())
