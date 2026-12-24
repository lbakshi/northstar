"""Pi six-axis support and bounded return-to-origin checks."""
import argparse
import sys
import json
from pathlib import Path
import time

from . import so101, so101_observe, so101_pi_read
from .so101_hold import Hold
from .so101_return import advance, measured
from . import so101_pulse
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


def check(port, log, execute, axis=None, approach=0, *, pulse=None, stop=lambda: False):
    if axis is not None and axis not in LOAD_AXES and not (approach and axis == "wrist_flex"):
        raise ValueError("Expected a supported axis")
    arm = so101.reference()

    def read():
        sample = so101_observe.collect(port, arm)
        log.append(sample)
        return sample

    samples = [read() for _ in range(40)]
    hold = prepare(arm, samples, clock())
    if pulse is not None:
        if axis is not None:
            raise ValueError("Conflicting modes")
        frames, interval = pulse.plan(arm, hold.origin)
        log.append(dict(phase="plan", ns=clock(), pace=pulse.pace, delta=pulse.delta,
                        origin=hold.origin, steps=len(frames), interval_ns=interval))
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
                if pulse is not None:
                    def sweep():
                        row = measured(port, arm, clock)
                        log.append(row)
                        return row

                    displaced = True
                    release_pose = so101_pulse.run(pulse, arm, hold.origin, sweep, position,
                                                    log, clock, stop)
                    displaced = False
                    break
                if axis is not None:
                    if approach:
                        displaced = True
                        release_pose = advance(port, log, hold.origin, axis, approach)
                    else:
                        round_trip(hold, axis, read, clock, position, log)
                    displaced = False
                    break
                hold.stop(clock())
        if axis is None and pulse is None:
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
    mode.add_argument("--empty-pulse", type=json.loads, help="JSON with pace, expected and delta")
    parser.add_argument("--observe-after", action="store_true")
    parser.add_argument("--reference-image", type=Path)
    args = parser.parse_args()
    pulse = so101_pulse.Pulse(**args.empty_pulse) if args.empty_pulse is not None else None
    folder = Path.home()/".local/state/northstar"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    import signal
    interrupted = False

    def interrupt(*_):
        global interrupted
        interrupted = True

    if pulse:
        signal.signal(signal.SIGUSR1, interrupt)
    trace = [dict(identity=so101.identity(so101.reference()), utc_ns=time.time_ns(), ns=clock(), arm="so101-bench-01")]
    try:
        with so101_pi_read.open_adapter(args.port) as stream:
            if args.reference_image is not None:
                from .so101_skills import check_scene
                from .so101_wrist_scene import Scene
                before = folder/f"before-{trace[0]['utc_ns']}.jpg"
                Scene(so101.reference()).observe(stream, before)
                print(before, flush=True)
                check_scene(args.reference_image, before)
            pose = check(stream, trace, args.execute, args.round_trip or args.empty_approach,
                        args.counts if args.empty_approach else 0, pulse=pulse,
                        stop=lambda: interrupted)
            print(pose)
            if pulse and args.execute:
                trace.append(dict(phase="passive", ns=clock()))
            if args.observe_after:
                from .so101_wrist_scene import Scene
                base = folder/f"view-{trace[0]['utc_ns']}"
                frame = Scene(so101.reference()).observe(stream, base.with_suffix(".jpg"))
                base.with_suffix(".json").write_text(json.dumps(frame))
                print(base.with_suffix(".json"))
                if frame["measured_counts"] != pose:
                    raise ValueError("Post-release pose changed")
            for event in trace:
                if "phase" in event:
                    print(json.dumps(event))
    finally:
        (folder/f"trial-{trace[0]['utc_ns']}.json").write_text(json.dumps(trace))
        summary = so101_pulse.experience(trace)
        if summary and args.execute:
            with (folder/"pulse-v1.jsonl").open("a") as out:
                print(json.dumps(summary), file=out)
