"""Pi six-axis support and bounded return-to-origin checks."""
import argparse
import sys
import json
from pathlib import Path
import time

from . import so101, so101_observe, so101_pi_read
from .so101_hold import Hold
from .so101_return import advance
from .so101_supported_step import round_trip, monitor_rest, LOAD_AXES
from .so101_wrist_trial import SET, _packet, verify_release

clock = time.monotonic_ns


def prepare(arm, samples, now):
    settings = {n: dict(SET.values()) for n in so101.JOINTS}
    hold = Hold(arm, samples, now, settings)
    for n, row in samples[-1].items():
        if any(row[k] != v for k, v in settings[n].items()):
            raise ValueError(f"{n}: unexpected drive settings")
    return hold


def check(port, log, execute, axis=None, approach=0):
    if axis is not None and axis not in LOAD_AXES and not (approach and axis == "wrist_flex"):
        raise ValueError("Expected a supported axis")
    arm = so101.reference()

    def read():
        sample = so101_observe.collect(port, arm)
        log.append(sample)
        return sample

    samples = [read() for _ in range(40)]
    hold = prepare(arm, samples, clock())
    if not execute:
        return hold.origin

    def position(name, value):
        nonlocal displaced
        displaced = True
        log.append(dict(ns=clock(), axis=name, address=42, value=value))
        _packet(port, 42, value, name)

    displaced = False
    release_pose = samples[-1]
    touched = []
    try:
        for n in so101.JOINTS:
            hold.watchdog(clock())
            touched.append(n)
            log.append(dict(ns=clock(), axis=n, address=42, value=hold.origin[n]))
            _packet(port, 42, hold.origin[n], n)
        time.sleep(.002)
        while hold.state != "stopped":
            if hold.update(read(), clock()) is not None:
                raise RuntimeError("Unexpected motion request")
            if hold.state == "holding":
                if axis is not None:
                    if approach:
                        displaced = True
                        release_pose = advance(port, log, hold.origin, axis, approach)
                    else:
                        round_trip(hold, axis, read, clock, position, log)
                    displaced = False
                    break
                hold.stop(clock())
        if axis is None:
            log.append(dict(stop=hold.stop_evidence(clock())))
    finally:
        # Once a travel write was attempted, never release on an exception.
        # Continue local telemetry until measured origin and goals agree.
        if displaced:
            print("FAULT: progression stopped, retaining support", str(sys.exc_info()[1]), flush=True)
            path = Path.home()/".local/state/northstar/support-watch.jsonl"
            if log and "utc_ns" in log[0]:
                (path.parent/f"trial-{log[0]['utc_ns']}.json").write_text(json.dumps(log))
            while True:
                try:
                    rows = [so101_observe.collect(port, arm) for _ in range(60)]
                    if monitor_rest(rows, hold.origin, hold.settings):
                        log.extend(rows)
                        break
                    with path.open("a") as stream:
                        print(json.dumps([time.time_ns(), rows[-1]]), file=stream)
                except (OSError, RuntimeError) as error:
                    print(clock(), str(error), flush=True)
                    time.sleep(.1)
        errors = []
        for n in reversed(touched):
            log.append(dict(ns=clock(), axis=n, address=40, value=0))
            try:
                _packet(port, 40, 0, n)
            except Exception as exc:
                errors.append((n, str(exc)))
        released = [read() for _ in range(60)]
        pose = verify_release(arm, release_pose, released)
        if errors:
            raise RuntimeError(f"Release ACK errors: {errors}")
    return pose


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--execute", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--round-trip", choices=LOAD_AXES)
    mode.add_argument("--empty-approach", choices=(*LOAD_AXES, "wrist_flex"))
    parser.add_argument("--counts", type=int, choices=[i for i in range(-90,91) if i], default=2)
    args = parser.parse_args()
    folder = Path.home()/".local/state/northstar"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    trace = [dict(utc_ns=time.time_ns(), ns=clock(), arm="so101-bench-01")]
    try:
        with so101_pi_read.open_adapter(args.port) as stream:
            print(check(stream, trace, args.execute, args.round_trip or args.empty_approach,
                        args.counts if args.empty_approach else 0))
    finally:
        (folder/f"trial-{trace[0]['utc_ns']}.json").write_text(json.dumps(trace))
