"""macOS CRSF transmitter discovery only. Never send channels or binding commands."""
from contextlib import contextmanager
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


def frames(data):
    while len(data) >= 4:
        size = data[1]
        if data[0] not in (0xC8, 0xEA) or not 2 <= size <= 62:
            del data[0]
            continue
        if len(data) < size + 2:
            return
        frame = bytes(data[:size + 2])
        if crc8(frame[2:-1]) != frame[-1]:
            del data[0]
            continue
        del data[:size + 2]
        yield frame


def identity(frame):
    if frame[2:4] != b"\x29\xea" or len(frame) < 21:
        return None
    name, separator, info = frame[5:-1].partition(b"\0")
    if separator and len(info) == 14 and name and all(32 <= b <= 126 for b in name):
        return name.decode("ascii")
    return None


def device_name(data):
    for frame in frames(bytearray(data)):
        if frame[4] == 0xEE and identity(frame):
            return identity(frame)
    return None


def discovery_frame(baud, local=False):
    body = bytes([0x28, 0xEE if local else 0, 0xEA])
    return bytes([0xC8 if baud == 460800 else 0xEE, len(body) + 1]) + body + bytes([crc8(body)])


@contextmanager
def connection(port, baud, restart=False):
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
            yield fd
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, previous)
    finally:
        os.close(fd)


def discover(port, baud, restart=False, link=None):
    with connection(port, baud, restart) as fd:
        ping = discovery_frame(baud)
        local_ping = discovery_frame(baud, local=True)
        next_probe = 0
        data = bytearray()
        name = None
        deadline = time.monotonic() + (25 if link is not None else 9)
        while time.monotonic() < deadline:
            time.sleep(.02 if name else .006)
            packet = local_ping
            if not name or time.monotonic() >= next_probe:
                packet = ping
                next_probe = time.monotonic() + 2
            if os.write(fd, packet) != len(packet):
                raise OSError("short device ping")
            if select.select([fd], [], [], .012 if name else .001)[0]:
                chunk = os.read(fd, 4096)
                if not chunk:
                    raise OSError("radio disconnected")
                data.extend(chunk)
                for frame in frames(data):
                    label = identity(frame)
                    if label and frame[4] == 0xEE:
                        name = label
                        if link is None:
                            return name
                    if link is not None:
                        if label:
                            link.setdefault("devices", {})[hex(frame[4])] = label
                            if frame[4] == 0xC8:
                                # Keep handset traffic local once the FC has answered.
                                ping = local_ping
                        if frame[2] == 0x1E and len(frame) == 10:
                            link["attitude_count"] = link.get("attitude_count", 0) + 1
                            link["attitude_received_ns"] = time.time_ns()
                            link["pitch_roll_yaw_rad"] = [
                                x / 10000 for x in struct.unpack(">hhh", frame[3:-1])]
                        if frame[2] == 0x14 and len(frame) == 14:
                            link["link_stats_count"] = link.get("link_stats_count", 0) + 1
        return name


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port")
    parser.add_argument("--baud", type=int, choices=(400000, 115200, 460800), default=115200)
    parser.add_argument("--restart", action="store_true", help="restart an idle Ranger before discovery")
    parser.add_argument("--link", action="store_true", help="listen for remote devices and attitude for 25 seconds")
    args = parser.parse_args()
    link = {} if args.link else None
    name = discover(args.port, args.baud, args.restart, link)
    print(json.dumps(dict(transmitter=name, baud=args.baud, crsf_reply=name is not None, link=link)))
    raise SystemExit(0 if name else 1)
