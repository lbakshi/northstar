"""Bench-only Betaflight MSP v1 reader. No payload or actuator requests."""
import fcntl
import os
import select
import struct
import termios
import time
import tty
from contextlib import contextmanager
from functools import reduce
from operator import xor


def query(fd, command):
    if command not in (1, 2, 3, 4, 88, 108, 130):
        raise ValueError("unsupported telemetry request")
    deadline = time.monotonic() + 0.5

    def receive(size):
        data = bytearray()
        while len(data) < size:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
                raise TimeoutError(f"MSP {command} timed out")
            chunk = os.read(fd, size - len(data))
            if not chunk:
                raise OSError("controller disconnected")
            data.extend(chunk)
        return bytes(data)

    if os.write(fd, b"$M<" + bytes((0, command, command))) != 6:
        raise OSError("short MSP write")
    header = receive(5)
    if header[:3] != b"$M>" or header[4] != command:
        raise ValueError(f"unexpected MSP reply for {command}")
    payload = receive(header[3])
    if receive(1)[0] != reduce(xor, header[3:] + payload):
        raise ValueError("bad MSP checksum")
    return payload


@contextmanager
def connect(port, profile):
    if port != profile["port"]:
        raise ValueError("port does not match assigned scout")
    fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            attrs = termios.tcgetattr(fd)
            attrs[4] = attrs[5] = termios.B115200
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
            time.sleep(.2)
            termios.tcflush(fd, termios.TCIFLUSH)
            if query(fd, 2) != b"BTFL" or query(fd, 1) != bytes((0, 1, 48)):
                raise ValueError("expected Betaflight API 1.48")
            board = query(fd, 4)
            offset = 9 + board[8]
            name = board[offset+1:offset+1+board[offset]].decode("ascii")
            if name != profile["board"]:
                raise ValueError("unexpected board")
            version = query(fd, 3)
            firmware = version[4:4+version[3]].decode("ascii")
            kind, band, channel, _, pit, freq, ready = struct.unpack_from("<BBBBBHB", query(fd, 88))
            video = dict(type_id=kind, band_index=band, channel=channel,
                         configured_mhz=freq, ready=bool(ready), pit_mode=bool(pit))

            def sample():
                cells, voltage = struct.unpack_from("<B8xH", query(fd, 130))
                roll, pitch, yaw = struct.unpack("<hhh", query(fd, 108))
                return dict(board=name, firmware=firmware, transmitter=video,
                            detected_cells=cells, reported_v=voltage / 100,
                            roll_deg=roll / 10, pitch_deg=pitch / 10, yaw_deg=yaw)

            yield sample
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, previous)
    finally:
        os.close(fd)
