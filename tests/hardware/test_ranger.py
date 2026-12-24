import unittest

from adapters.hardware.ranger import crc8, device_name, discovery_frame


class RangerTests(unittest.TestCase):
    def test_crc(self):
        self.assertEqual(crc8(b"123456789"), 0xBC)

    def test_reply(self):
        body = b"\x29\xea\xeeRM Ranger Nano\0" + bytes(14)
        frame = bytes([0xC8, len(body)+1]) + body + bytes([crc8(body)])
        self.assertEqual(device_name(b"noise" + frame), "RM Ranger Nano")
        for invalid in (frame[:-1], frame[:-1] + bytes([frame[-1] ^ 1]),
                        b"\xc8\x05\x28\xee\xea\x00", b"Invalid pin selected"):
            self.assertIsNone(device_name(invalid))

    def test_wire_ping_and_live_response(self):
        self.assertEqual(discovery_frame(115200), bytes.fromhex("ee042800ea54"))
        reply = bytes.fromhex("ea2129eaee524d2052616e676572204e616e6f00454c525300000000000303011f00e8")
        self.assertEqual(device_name(reply), "RM Ranger Nano")

    def test_link_requires_both_directions(self):
        from coordination.astra.whoosh import link_confirmed
        link = {"devices": {"0xc8": "Betaflight 2026.6.0-alpha: G473"}, "attitude_count": 1}
        self.assertTrue(link_confirmed("RM Ranger Nano", link, 3))
        self.assertFalse(link_confirmed("RM Ranger Nano", link, 0))
        self.assertFalse(link_confirmed("RM Ranger Nano", {"link_stats_count": 50}, 10))
        self.assertFalse(link_confirmed("RM Ranger Nano", dict(link, attitude_count=0), 10))
        self.assertFalse(link_confirmed(None, link, 3))
