import unittest

from adapters.hardware.ranger import crc8, device_name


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
