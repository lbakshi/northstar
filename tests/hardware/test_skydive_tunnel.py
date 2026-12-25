import json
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
