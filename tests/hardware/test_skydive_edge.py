import unittest
from unittest.mock import patch

from adapters.skydive.delivery.edge import renew


class GatewayTests(unittest.TestCase):
    origin = "https://example.trycloudflare.com"

    def test_requires_matching_public_answers(self):
        for second in ("1.1.1.1", "127.0.0.1"):
            with patch.object(
                renew.subprocess, "check_output", side_effect=["127.0.0.1", second]
            ) as run:
                with self.assertRaises(ValueError):
                    renew.check_tunnel_dns(self.origin)
                self.assertEqual(run.call_count, 2)

    def test_requires_exact_auth_challenge_and_preserves_tls_hostname(self):
        for result in (
            "200 OK",
            '401 Basic realm="Other"',
            '401 Basic realm="Skydive"',
        ):
            with patch.object(
                renew.subprocess, "check_output", side_effect=["1.1.1.1"] * 2 + [result]
            ) as run:
                if result.endswith('"Skydive"'):
                    renew.check_tunnel_dns(self.origin)
                else:
                    with self.assertRaises(ValueError):
                        renew.check_tunnel_dns(self.origin)
                args = run.call_args.args[0]
                self.assertEqual(args[-1], self.origin + "/config")
                self.assertIn("example.trycloudflare.com:443:1.1.1.1", args)
