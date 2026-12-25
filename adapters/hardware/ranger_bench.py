"""One measured, disarmed CRSF receiver check. No binding or flight mode."""
import json
import os
import select
import time
from pathlib import Path

from . import ranger, whoosh

PROFILE = json.loads(Path(__file__).with_name("ranger-bench-v1.json").read_text())
AXES = ("roll", "pitch", "yaw")
ACTIONS = {axis + sign: (axis, step) for axis in AXES for sign, step in (("-", -1), ("+", 1))}


def packet(action=None):
    values = [992, 992, 172, 992] + [172] * 12
    if action is not None:
        axis, step = ACTIONS[action]
        values[PROFILE["inputs"][axis] - 1] += step * 128
    if values[2] != 172 or values[4:] != [172] * 12:
        raise ValueError("Invalid channel routing")
    packed = sum(n << (11 * i) for i, n in enumerate(values))
    body = bytes([0x16]) + packed.to_bytes(22, "little")
    return bytes([0xEE, 24]) + body + bytes([ranger.crc8(body)])


def checked(sample):
    start = time.monotonic()
    reading = sample()
    rx = reading["receiver"]
    if (time.monotonic() - start > .25 or reading["detected_cells"] or reading["reported_v"] >= 1
            or rx["armed"] is not False or not rx["arming_disable_mask"] & (1 << 16)
            or rx["input_channels"] != PROFILE["inputs"] or rx["switch_ranges"]["arm"] != PROFILE["arm"]
            or rx["serial_protocol"] != "CRSF"):
        raise ValueError("USB power, arming lock, freshness or input mapping failed")
    return rx["channels_us"]


def transmit(fd, data):
    if os.write(fd, data) != len(data):
        raise OSError("Short radio write")
    if select.select([fd], [], [], 0)[0]:
        if not os.read(fd, 4096):
            raise OSError("Radio disconnected")


def identify(fd, cancel):
    deadline = time.monotonic() + 8
    buffer = bytearray()
    while time.monotonic() < deadline and not cancel.wait(.006):
        ping = ranger.discovery_frame(PROFILE["baud"])
        if os.write(fd, ping) != len(ping):
            raise OSError("Short ping")
        if select.select([fd], [], [], .002)[0]:
            buffer.extend(os.read(fd, 4096))
            for frame in ranger.frames(buffer):
                if frame[4] == 0xee and ranger.identity(frame) == PROFILE["transmitter"]:
                    return
    raise ValueError("Cancelled or no verified Ranger")


def wait_receiver(fd, sample, cancel):
    # The transmitter responds before its over-air startup has completed.
    deadline = time.monotonic() + 14
    next_read = 0
    while time.monotonic() < deadline and not cancel.wait(.018):
        transmit(fd, ranger.discovery_frame(PROFILE["baud"], local=True))
        if time.monotonic() >= next_read:
            if checked(sample) is not None:
                return
            next_read = time.monotonic() + .12
    raise ValueError("Cancelled or no receiver link. No stick input sent.")


def exercise(sample, fd, action, cancel):
    axis, sign = ACTIONS[action]
    index = AXES.index(axis)
    neutral = packet()
    measured = None
    checked(sample)
    try:
        for phase in ("link", "check", "center"):
            deadline = time.monotonic() + (1.5 if phase == "link" else .85)
            target = [1500] * 3
            if phase == "check":
                target[index] += sign * PROFILE["offset_us"]
            data = packet(action if phase == "check" else None)
            matches = 0
            while time.monotonic() < deadline:
                if cancel.is_set():
                    raise ValueError("Cancelled")
                transmit(fd, data)
                row = checked(sample)
                if row is None and phase == "link":
                    continue
                if row is None or len(row) < 5 or row[3] > 1050 or row[4] > 1100:
                    raise ValueError("Receiver lost or throttle / arm not low")
                ok = all(abs(v - t) <= 12 for v, t in zip(row[:3], target))
                matches = matches + 1 if ok else 0
                if matches == 4:
                    if phase == "check":
                        measured = row[index]
                    break
            else:
                raise ValueError("No verified " + phase)
        return f"{axis.title()} measured {measured} µs · Center verified · Disarmed"
    finally:
        for _ in range(5):
            transmit(fd, neutral)
            time.sleep(.012)


def run(profile, action, cancel):
    if action not in ACTIONS or profile["vehicle_id"] != PROFILE["vehicle_id"]:
        raise ValueError("Unexpected receiver request")
    with whoosh.connect(profile["port"], profile, inhibit=True) as sample:
        checked(sample)
        with ranger.connection(PROFILE["port"], PROFILE["baud"], True) as fd:
            identify(fd, cancel)
            wait_receiver(fd, sample, cancel)
            return exercise(sample, fd, action, cancel)
