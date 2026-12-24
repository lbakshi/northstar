"""Synthetic bus tests. Never enumerate or open a host device."""

import sys
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import Mock, patch

from adapters.hardware import so101_read as transport
from adapters.hardware import so101_pi_read


class PiAdapter(TestCase):
    def test_selects_only_identified_adapter_without_opening_it(self):
        device = SimpleNamespace(vid=0x1a86, pid=0x55d3, serial_number="TEST", device="/dev/ttyACM0")
        ports = SimpleNamespace(comports=lambda: [device])
        constructor = Mock()
        path = "/dev/serial/by-id/usb-1a86_USB_Single_Serial_TEST-if00"
        with patch.dict(sys.modules, {"serial": SimpleNamespace(Serial=constructor),
                                      "serial.tools": SimpleNamespace(list_ports=ports)}), \
                patch.object(so101_pi_read.os.path, "realpath", return_value=device.device):
            with self.assertRaises(ValueError):
                so101_pi_read.open_adapter(path.replace("TEST", "OTHER"))
            constructor.assert_not_called()
            port = so101_pi_read.open_adapter(path)
        constructor.assert_called_once_with(None, 1_000_000, timeout=.010, write_timeout=.010,
                                            exclusive=True)
        self.assertEqual(port.port, path)
        self.assertFalse(port.dtr or port.rts)
        port.open.assert_not_called()
        port.write.assert_not_called()


def packet(servo_id=1, status=0, data=None):
    if data is None:
        data = bytes(range(71))
    fields = bytes((servo_id, len(data) + 2, status)) + data
    return b"\xff\xff" + fields + bytes((transport._checksum(fields),))


class FakeStream:
    def __init__(self, reply=b"", chunk=1000, initial=b""):
        self.pending = bytearray(initial)
        self.reply = reply
        self.chunk = chunk
        self.writes = []

    @property
    def in_waiting(self):
        return len(self.pending)

    def write(self, data):
        self.writes.append(data)
        self.pending.extend(self.reply)
        return len(data)

    def read(self, count):
        size = min(count, self.chunk, len(self.pending))
        result = bytes(self.pending[:size])
        del self.pending[:size]
        return result


class ReadTransportTests(TestCase):
    def test_exact_read_request_and_fragmented_reply(self):
        stream = FakeStream(packet(3), chunk=3)
        self.assertEqual(transport.read_servo(stream, 3), bytes(range(71)))
        self.assertEqual(stream.writes, [b"\xff\xff\x03\x04\x02\x00\x47\xaf"])

    def test_invalid_ids_do_not_send_anything(self):
        for bad in (0, 7, 254, True, 1.0, None, "1"):
            stream = FakeStream(packet())
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                transport.read_servo(stream, bad)
            self.assertEqual(stream.writes, [])

    def test_malformed_status_is_rejected(self):
        cases = (packet(2), packet(1, status=1), packet(1)[:-1],
                 packet(1) + b"x", b"x" + packet(1),
                 packet(1, data=b"x"), packet(1)[:-1] + b"x")
        for reply in cases:
            with self.subTest(reply=reply[:8]), self.assertRaises((RuntimeError, TimeoutError)):
                transport.read_servo(FakeStream(reply), 1)
        stream = FakeStream(packet(), initial=b"stale")
        with self.assertRaisesRegex(RuntimeError, "Stale"):
            transport.read_servo(stream, 1)
        self.assertEqual(stream.writes, [])

    def test_short_write_fails_closed(self):
        class ShortWrite(FakeStream):
            def write(self, data):
                self.writes.append(data)
                return len(data) - 1
        with self.assertRaisesRegex(OSError, "Incomplete"):
            transport.read_servo(ShortWrite(), 1)

    def test_usb_listing_filters_non_usb_and_non_callout(self):
        entries = [SimpleNamespace(device=device, vid=vid, pid=pid) for device, vid, pid in
                   (("/dev/cu.usbmodemB", 1, 2), ("/dev/cu.usbserialA", 3, 4),
                    ("/dev/tty.usbserialA", 3, 4), ("/dev/cu.Bluetooth", None, None))]
        fake_ports = SimpleNamespace(comports=lambda: entries)
        with patch.dict(sys.modules, {"serial": SimpleNamespace(tools=SimpleNamespace(list_ports=fake_ports)),
                                      "serial.tools": SimpleNamespace(list_ports=fake_ports),
                                      "serial.tools.list_ports": fake_ports}):
            self.assertEqual(transport.usb_ports(), ["/dev/cu.usbmodemB", "/dev/cu.usbserialA"])

    def test_port_requires_explicit_listing_and_does_not_raise_dtr(self):
        streams = []
        class Serial:
            def __init__(self, **kw):
                self.kw = kw
                self.dtr = self.rts = True
                self.opened = self.closed = False
                streams.append(self)
            def open(self):
                self.opened = True
                self.assertions = (self.dtr, self.rts)
            def close(self):
                self.closed = True
        with patch.object(transport, "usb_ports", return_value=["/dev/cu.usbserialA"]), \
             patch.dict(sys.modules, {"serial": SimpleNamespace(Serial=Serial)}):
            for port, baud in (("/dev/tty.usbserialA", 1_000_000),
                               ("/dev/cu.usbserialA", 115_200)):
                with self.assertRaises(ValueError):
                    with transport.open_port(port, baud):
                        pass
            self.assertEqual(streams, [])
            with transport.open_port("/dev/cu.usbserialA", 1_000_000) as stream:
                self.assertTrue(stream.opened)
                self.assertEqual(stream.assertions, (False, False))
                self.assertEqual(stream.kw["timeout"], 0.2)
                self.assertEqual(stream.kw["write_timeout"], 0.2)
                self.assertTrue(stream.kw["exclusive"])
            self.assertTrue(stream.closed)


if __name__ == "__main__":
    main()
