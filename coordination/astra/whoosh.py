"""Astra scout observation session. Default to a synthetic bench scene."""
import argparse
import json
import struct
import subprocess
import sys
import termios

import time
from pathlib import Path
from uuid import uuid4

from interfaces.commands.whoosh import validate


def observe(profile, sample, source):
    started = time.monotonic()
    reading = sample()
    elapsed = time.monotonic() - started
    if elapsed > .5:
        raise TimeoutError("stale scout reading")
    return dict(vehicle_id=profile["vehicle_id"], profile_revision=profile["revision"],
                observation_id=uuid4().hex, source=source, received_unix_ns=time.time_ns(),
                acquisition_ms=round(elapsed * 1000, 2), frame=profile["frame"],
                actions=profile["actions"], telemetry=reading, fpv_frame=None,
                position_m=None, flight_enabled=False)


def session(profile, sample, source, count, receiver=None):
    for index in range(count or 300):
        if index and count:
            time.sleep(.2)
        frame = None
        if receiver:
            from adapters.hardware.whoosh_video import capture
            frame = capture(receiver)
        current = observe(profile, sample, source)
        current["fpv_frame"] = frame
        print(json.dumps(current, allow_nan=False), flush=True)
        if count is None and index < 299:
            line = sys.stdin.readline()
            if not line or validate(json.loads(line), current) == "stop":
                return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--usb", action="store_true", help="read assigned bench controller")
    parser.add_argument("--receiver", help="external FPV capture device name on macOS")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--interactive", action="store_true")
    modes.add_argument("--count", type=int, default=1)
    args = parser.parse_args()
    if not 1 <= args.count <= 300:
        parser.error("count must be 1 to 300")
    if args.receiver is not None and (not args.usb or not args.receiver):
        parser.error("receiver requires USB and a device name")
    count = None if args.interactive else args.count
    path = Path(__file__).resolve().parents[2] / "adapters/hardware/whoosh-v2.json"
    profile = json.loads(path.read_text())
    if args.usb:
        from adapters.hardware.whoosh import connect
        with connect(profile["port"], profile) as sample:
            session(profile, sample, "usb", count, args.receiver)
    else:
        def synthetic():
            return dict(board=profile["board"], craft_name=profile["craft_name"],
                        firmware=None, transmitter=None, receiver=None,
                        detected_cells=0, reported_v=0, roll_deg=0, pitch_deg=0, yaw_deg=0)
        session(profile, synthetic, "synthetic", count)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, IndexError, struct.error, termios.error, subprocess.SubprocessError) as error:
        sys.exit(f"Whoosh stopped: {error}")
