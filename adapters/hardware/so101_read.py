"""Addressed STS3215 READ transport. No write, torque or calibration operations.

Packet format follows Feetech's serial bus communication protocol:
https://files.seeedstudio.com/wiki/robotics/Actuator/feetech/Communication_Protocol_Manual.pdf
The register span follows LeRobot's versioned STS/SMS table:
https://github.com/huggingface/lerobot/blob/v0.4.4/src/lerobot/motors/feetech/tables.py
Only the six IDs recorded for Northstar may be queried.
This module is untested on a physical board. Opening a serial port can affect
control lines even when the only packets sent are READ requests.
"""

from contextlib import contextmanager
import time


REGISTER_COUNT = 71  # Addresses 0 through 70, inclusive.
REPLY_LENGTH = REGISTER_COUNT + 6


def _checksum(fields):
    return (~sum(fields)) & 0xFF


class ReplyTimeout(TimeoutError):
    """Distinguish silence from a truncated reply without accepting partial data."""

    def __init__(self, received):
        super().__init__("Incomplete servo status packet")
        self.received = received


class InvalidReply(RuntimeError):
    """The request was sent, but the response cannot supply telemetry."""


class StatusError(InvalidReply):
    """A checksum-verified packet reported a servo error."""


def _read_exact(stream, size, *, preceding=0):
    result = bytearray()
    deadline = time.monotonic() + 2.0
    while len(result) < size:
        if time.monotonic() >= deadline:
            raise ReplyTimeout(preceding + len(result))
        chunk = stream.read(size - len(result))
        if not chunk:
            raise ReplyTimeout(preceding + len(result))
        if len(chunk) > size - len(result):
            raise InvalidReply("Overlong servo status packet")
        result.extend(chunk)
    return bytes(result)


def read_servo(stream, servo_id):
    """Read exactly one addressed register image. Reject ambiguous responses."""
    if type(servo_id) is not int or not 1 <= servo_id <= 6:
        raise ValueError("Expected one Northstar servo ID from 1 through 6")
    if getattr(stream, "in_waiting", 0):
        raise RuntimeError("Stale bytes before servo request")
    fields = bytes((servo_id, 4, 2, 0, REGISTER_COUNT))
    request = b"\xff\xff" + fields + bytes((_checksum(fields),))
    if stream.write(request) != len(request):
        raise OSError("Incomplete READ packet write")
    header = _read_exact(stream, 4)
    if header[:2] != b"\xff\xff" or header[2] != servo_id:
        raise InvalidReply("Unexpected servo packet header or ID")
    if header[3] != REGISTER_COUNT + 2:
        raise InvalidReply("Unexpected servo packet length")
    tail = _read_exact(stream, REPLY_LENGTH - 4, preceding=len(header))
    packet = header + tail
    if packet[-1] != _checksum(packet[2:-1]):
        raise InvalidReply("Servo packet checksum mismatch")
    if packet[4]:
        raise StatusError(f"Servo reported status error {packet[4]}")
    if getattr(stream, "in_waiting", 0):
        raise InvalidReply("Extra bytes after servo response")
    return packet[5:-1]


def usb_ports():
    """List named USB callout ports without opening or probing a device."""
    from serial.tools import list_ports

    return sorted({p.device for p in list_ports.comports()
                   if p.device.startswith("/dev/cu.") and p.vid is not None
                   and p.pid is not None})


@contextmanager
def open_port(port, baud):
    """Open one explicitly selected USB callout port with bounded I/O."""
    if type(port) is not str or port not in usb_ports():
        raise ValueError("Select one listed USB callout port")
    if type(baud) is not int or baud != 1_000_000:
        raise ValueError("Northstar bus rate is 1,000,000 bit/s")
    import serial

    stream = serial.Serial(port=None, baudrate=baud, timeout=0.2,
                           write_timeout=0.2, exclusive=True)
    try:
        stream.dtr = False
        stream.rts = False
        stream.port = port
        stream.open()
        yield stream
    finally:
        stream.close()
