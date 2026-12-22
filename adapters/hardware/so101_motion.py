"""Astra's one-shot SO-101 movement adapter. Default to a synthetic packet bus."""

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import secrets
import select
import signal
import sys
import tempfile
import time

from interfaces.commands.so101 import Request
from . import so101, so101_control as control, so101_publish, so101_read, so101_training


def demo(arm, request):
    from sim.so101.serial_bus import Bus

    bus = Bus(arm)
    record = control.capture(arm, request, simulation=True)
    session = control.Session(bus, arm, request, record, now=bus.now, sleep=bus.sleep)
    return session.run(lambda _: True)


def _stop_evidence(arm, joint):
    """Require a local, intact stop trial since the last unsuccessful motion."""
    latest = None
    for folder in so101.OBSERVATIONS.glob("motion-*"):
        capture = so101.load(folder / "capture.json")
        if capture["joint"] != joint:
            continue
        record, stamp, description = so101_training._record(folder, arm)
        if description.get("kind") != "motion":
            raise ValueError("Unexpected motion record")
        if capture["action"] == "stop-test" or capture["outcome"] != "complete":
            if latest is None or stamp > latest[0]:
                latest = stamp, capture, record["capture_sha256"][:20]
    if not latest or latest[1]["reason"] != "stop-tested":
        raise ValueError("A successful restrained stop test on this joint is required first")
    return latest[2]


def _approve(record, stopped, stop_evidence):
    """Obtain one fresh human decision while all six motors are still off."""
    prompt = secrets.token_hex(2).upper()
    print(f'All six read torque off. {record["joint"]} {record["action"]} '
          f'{record["delta_deg"]:+g} encoder degrees from {record["start_counts"]} '
          f'toward {record["target_counts"]} counts.', file=sys.stderr)
    if stop_evidence:
        print(f'Confirm you reviewed the restrained stop and speed trace for {stop_evidence} '
              'on this unchanged setup.', file=sys.stderr)
    print('Bench operator only. Confirm the same unloaded arm, restraint against falls, '
          'clear travel, accessible power cutoff and approval for this one action. '
          f'Enter {prompt} within 30 seconds to move. Anything else cancels. '
          'Ctrl-C stops the session.', file=sys.stderr, flush=True)
    deadline = time.monotonic() + 30
    while not stopped() and time.monotonic() < deadline:
        if select.select([sys.stdin], [], [], .1)[0]:
            line = sys.stdin.readline(64)
            return line == prompt + "\n" and time.monotonic() < deadline and not stopped()
    return False


@contextmanager
def _stop_signals():
    # Latch instead of raising in the middle of a serial packet or cleanup.
    requested = False

    def stop(*_):
        nonlocal requested
        requested = True

    previous = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            previous[sig] = signal.signal(sig, stop)
        yield lambda: requested
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def _live(arm, request, port):
    if not sys.stdin.isatty():
        raise ValueError("Live confirmation requires the attending operator's terminal")
    so101_publish.destination(so101_training.ROOT)
    evidence = None if request.action == "stop-test" else _stop_evidence(arm, request.joint)
    so101.OBSERVATIONS.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="motion-", dir=so101.OBSERVATIONS))
    print(f"Private trace folder {folder}", file=sys.stderr, flush=True)
    record = control.capture(arm, request, simulation=False)
    # Establish a writable local destination before opening anything. Preserve
    # an explicit unknown state if the process dies before orderly shutdown.
    so101_training._save(folder / "capture.json",
                         dict(record, release="unconfirmed", issues=["Session did not close"]))
    with _stop_signals() as stopped:
        try:
            with so101_read.open_port(port, arm["baud"]) as stream:
                stream.timeout = stream.write_timeout = .010
                session = control.Session(stream, arm, request, record, cancelled=stopped)
                session.run(lambda r: _approve(r, stopped, evidence))
        except (Exception, KeyboardInterrupt) as exc:
            control.failure(record, exc)
        # No disk, network or operator I/O in the powered loop. Close first.
        so101_training._save(folder / "capture.json", record)
        if record["release"] == "unconfirmed":
            print("TORQUE UNKNOWN. Keep clear. Use the independent cutoff with the arm supported.",
                  file=sys.stderr, flush=True)
        record["publication"] = so101_training.finish(folder, arm)
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest="mode")
    offline = modes.add_parser("demo", help="Exercise synthetic packets only", allow_abbrev=False)
    offline.add_argument("--request", help="One Astra JSON request")
    live = modes.add_parser("live", help="Supervised hardware session only", allow_abbrev=False)
    live.add_argument("--port", required=True)
    live.add_argument("--supported", action="store_true", required=True)
    live.add_argument("--approve-read", action="store_true", required=True)
    live.add_argument("--request", required=True, help="One Astra JSON request")
    args = parser.parse_args(argv)
    arm = so101.reference()
    raw = getattr(args, "request", None)
    request = (Request("gripper", "return", 1.5) if raw is None
               else Request.parse(json.loads(raw, object_pairs_hook=so101.unique)))
    result = _live(arm, request, args.port) if args.mode == "live" else demo(arm, request)
    print(json.dumps({k: v for k, v in result.items() if k != "trace"}, indent=2, allow_nan=False))
    if result.get("publication", {}).get("state") == "pending":
        return 3
    return 0 if result["outcome"] == "complete" else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ImportError, OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"Session unavailable or incomplete. Do not retry motion. {exc}")
