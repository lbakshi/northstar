"""Pi joint support check at a passive rest pose. No trajectory or load release."""
import argparse
import json
from pathlib import Path
import time

from . import so101, so101_observe, so101_pi_read
from .so101_hold import Hold
from .so101_wrist_trial import SET, _packet, verify_release

clock = time.monotonic_ns


def prepare(arm, samples, now):
    settings = {n: dict(SET.values()) for n in so101.JOINTS}
    hold = Hold(arm, samples, now, settings)
    for n, row in samples[-1].items():
        if any(row[k] != v for k, v in settings[n].items()):
            raise ValueError(f"{n}: unexpected drive settings")
    return hold


def check(port, log, execute):
    arm = so101.reference()

    def read():
        sample = so101_observe.collect(port, arm)
        log.append(sample)
        return sample

    samples = [read() for _ in range(40)]
    hold = prepare(arm, samples, clock())
    if not execute:
        return hold.origin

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
                hold.stop(clock())
        log.append(dict(stop=hold.stop_evidence(clock())))
    finally:
        # Only the measured passive pose was commanded. Never use this
        # cleanup path after a trajectory or with a suspended payload.
        errors = []
        for n in reversed(touched):
            log.append(dict(ns=clock(), axis=n, address=40, value=0))
            try:
                _packet(port, 40, 0, n)
            except Exception as exc:
                errors.append((n, str(exc)))
        released = [read() for _ in range(60)]
        pose = verify_release(arm, samples[-1], released)
        if errors:
            raise RuntimeError(f"Release ACK errors: {errors}")
    return pose


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    folder = Path.home()/".local/state/northstar"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    trace = [dict(utc_ns=time.time_ns(), ns=clock(), arm="so101-bench-01")]
    try:
        with so101_pi_read.open_adapter(args.port) as stream:
            print(check(stream, trace, args.execute))
    finally:
        (folder/f"trial-{trace[0]['utc_ns']}.json").write_text(json.dumps(trace))
