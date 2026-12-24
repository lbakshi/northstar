"""macOS CRSF transmitter discovery only. Never send channels or binding commands."""
import argparse
import fcntl
import json
import os
import select
import struct
import termios
import time
import tty


def crc8(data):
    value = 0
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = ((value << 1) ^ (0xD5 if value & 128 else 0)) & 255
    return value


def device_name(data):
    # Reject truncated packets, echoes and responses from other nodes.
    for index in range(len(data) - 1):
        size = data[index + 1]
        frame = data[index:index + size + 2]
        if not 19 <= size <= 62 or len(frame) != size + 2:
            continue
        if frame[0] not in (0xC8, 0xEA) or frame[2:5] != b"\x29\xea\xee":
            continue
        if crc8(frame[2:-1]) != frame[-1]:
            continue
        name, separator, info = frame[5:-1].partition(b"\0")
        if separator and len(info) == 14 and name and all(32 <= b <= 126 for b in name):
            return name.decode("ascii")
    return None


def discover(port, baud):
    fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            # macOS IOSSIOSPEED uses a 32-bit speed.
            fcntl.ioctl(fd, 0x80045402, struct.pack("I", baud))
            body = b"\x28\xee\xea"
            ping = bytes([0xC8 if baud == 460800 else 0xEE, 5]) + body + bytes([crc8(body)])
            data = b""
            for _ in range(20):
                if os.write(fd, ping) != len(ping):
                    raise OSError("short device ping")
                if select.select([fd], [], [], .1)[0]:
                    chunk = os.read(fd, 4096)
                    if not chunk:
                        raise OSError("radio disconnected")
                    data = data[-63:] + chunk
                    name = device_name(data)
                    if name:
                        return name
            return None
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, previous)
    finally:
        os.close(fd)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port")
    parser.add_argument("--baud", type=int, choices=(400000, 115200, 460800), default=460800)
    args = parser.parse_args()
    name = discover(args.port, args.baud)
    print(json.dumps(dict(transmitter=name, baud=args.baud, crsf_reply=name is not None)))
    raise SystemExit(0 if name else 1)
