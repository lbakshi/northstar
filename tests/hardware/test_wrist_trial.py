import unittest
from unittest.mock import Mock

from adapters.hardware.so101_wrist_trial import send


class WristPackets(unittest.TestCase):
    def test_scope(self):
        port = Mock(in_waiting=0)
        for address, value in [(40, 1), (42, 0), (42, 3193), (48, 1000), (5, 6)]:
            with self.assertRaises(ValueError):
                send(port, address, value)
        port.write.assert_not_called()

    def test_ack(self):
        port = Mock(in_waiting=0)
        port.write.side_effect = len
        port.read.return_value = bytes.fromhex("ffff040200f9")
        send(port, 40, 0)
        port.write.assert_called_once_with(bytes.fromhex("ffff0404032800cc"))
        port.read.return_value = bytes.fromhex("ffff060200f7")
        with self.assertRaises(RuntimeError):
            send(port, 42, 2047)
