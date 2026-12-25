"""Betaflight MSP v1 reader with an optional disarmed bench interlock."""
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
    if command not in (1, 2, 3, 4, 10, 34, 36, 44, 64, 88, 101, 105, 108, 119, 130):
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


def verify_craft(fd, profile):
    label = query(fd, 10).decode("ascii")
    if not label or label != profile["craft_name"]:
        raise ValueError("unexpected scout name, check the assigned aircraft")
    return label


def receiver_config(features, config):
    mask, = struct.unpack("<I", features)
    inputs = {0: "ppm", 1: "udp", 3: "serial", 13: "pwm", 14: "msp", 25: "spi"}
    enabled = [name for bit, name in inputs.items() if mask & (1 << bit)]
    provider = config[0] if "serial" in enabled else None
    return dict(inputs=enabled, serial_provider_id=provider,
                telemetry_feature_enabled=bool(mask & (1 << 10)),
                spi_provider_id=config[16] if "spi" in enabled else None,
                serial_protocol="CRSF" if provider == 9 else None)


def input_routes(boxes, modes, mapping):
    if not boxes or not modes or len(mapping) < 4 or len(set(mapping[:4])) != 4:
        raise ValueError("invalid receiver routing")
    switches = {"arm": [], "msp_override": []}
    for mode, aux, start, end in struct.iter_unpack("<BBBB", modes):
        if mode in (0, 50) and start < end:
            switches["arm" if mode == 0 else "msp_override"].append(
                dict(aux=aux + 1, start_us=900 + 25 * start, end_us=900 + 25 * end))
    return dict(arm_bit=boxes.index(0) if 0 in boxes and boxes.index(0) < 32 else None,
                msp_override_listed=50 in boxes, switch_ranges=switches,
                input_channels=dict(zip(("roll", "pitch", "yaw", "throttle"),
                                        [n + 1 for n in mapping[:4]])))


def receiver_state(status, channels):
    # MSP_STATUS includes a variable number of extra flight mode bytes.
    offset = 16 + (status[15] & 15)
    count, flags = struct.unpack_from("<BI", status, offset)
    if count < 3 or not 8 <= len(channels) <= 64:
        raise ValueError("invalid receiver status")
    values = struct.unpack(f"<{len(channels)//2}H", channels)
    return dict(rx_loss=bool(flags & 4), arming_disable_mask=flags,
                channel_count=len(values), channels_us=None if flags & 4 else list(values))


@contextmanager
def connect(port, profile, *, inhibit=False):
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
            label = verify_craft(fd, profile)
            version = query(fd, 3)
            firmware = version[4:4+version[3]].decode("ascii")
            kind, band, channel, _, pit, freq, ready = struct.unpack_from("<BBBBBHB", query(fd, 88))
            video = dict(type_id=kind, band_index=band, channel=channel,
                         configured_mhz=freq, ready=bool(ready), pit_mode=bool(pit))

            radio = receiver_config(query(fd, 36), query(fd, 44))

            radio.update(input_routes(query(fd, 119), query(fd, 34), query(fd, 64)))

            def sample():
                status = query(fd, 101)
                state = receiver_state(status, query(fd, 105))
                bit = radio["arm_bit"]
                state["armed"] = None if bit is None else bool(struct.unpack_from("<I", status, 6)[0] & (1 << bit))
                cells, voltage = struct.unpack_from("<B8xH", query(fd, 130))
                roll, pitch, yaw = struct.unpack("<hhh", query(fd, 108))
                return dict(receiver={**radio, **state}, board=name, craft_name=label,
                            firmware=firmware, transmitter=video,
                            detected_cells=cells, reported_v=voltage / 100,
                            roll_deg=roll / 10, pitch_deg=pitch / 10, yaw_deg=yaw)

            if inhibit:
                reading = sample()
                if (reading["receiver"]["armed"] is not False or reading["detected_cells"]
                        or reading["reported_v"] >= 1):
                    raise ValueError("Expected disarmed USB-only aircraft")
                # MSP_SET_ARMING_DISABLED(1). Never send its inverse.
                if os.write(fd, b"$M<\x01\x63\x01\x63") != 7:
                    raise OSError("Short inhibit request")
                time.sleep(.08)
                if not select.select([fd], [], [], .5)[0] or os.read(fd, 64) != b"$M>\x00\x63\x63":
                    raise OSError("Arming inhibit not acknowledged")
            yield sample
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, previous)
    finally:
        os.close(fd)
