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
import time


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


def discovery_frame(baud):
    body = bytes([0x28, 0, 0xEA])
    return bytes([0xC8 if baud == 460800 else 0xEE, len(body) + 1]) + body + bytes([crc8(body)])


def discover(port, baud, restart=False):
    fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            # macOS IOSSIOSPEED uses a 32-bit speed.
            fcntl.ioctl(fd, 0x80045402, struct.pack("I", baud))
            if restart:
                # Restart out of automatic Wi-Fi mode with boot selection deasserted.
                for flag, action in ((termios.TIOCM_DTR, termios.TIOCMBIC),
                                     (termios.TIOCM_RTS, termios.TIOCMBIS)):
                    fcntl.ioctl(fd, action, struct.pack("I", flag))
                time.sleep(.15)
                fcntl.ioctl(fd, termios.TIOCMBIC, struct.pack("I", termios.TIOCM_RTS))
                time.sleep(1.7)
                termios.tcflush(fd, termios.TCIFLUSH)
            ping = discovery_frame(baud)
            data = b""
            deadline = time.monotonic() + 9
            while time.monotonic() < deadline:
                time.sleep(.006)
                if os.write(fd, ping) != len(ping):
                    raise OSError("short device ping")
                if select.select([fd], [], [], .001)[0]:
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
    parser.add_argument("--baud", type=int, choices=(400000, 115200, 460800), default=115200)
    parser.add_argument("--restart", action="store_true", help="restart an idle Ranger before discovery")
    args = parser.parse_args()
    name = discover(args.port, args.baud, args.restart)
    print(json.dumps(dict(transmitter=name, baud=args.baud, crsf_reply=name is not None)))
    raise SystemExit(0 if name else 1)
