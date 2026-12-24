"""Astra's one-shot SO-101 movement adapter. Default to a synthetic packet bus."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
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


MEASURED = "measured-gripper"
STOP_MAX_AGE_S = 300


def _recent(stamp):
    return 0 <= (datetime.now(timezone.utc) - stamp).total_seconds() <= STOP_MAX_AGE_S


def demo(arm, request, *, measured=False):
    from sim.so101.serial_bus import Bus, ColdGripperBus

    bus = ColdGripperBus(arm) if measured else Bus(arm)
    record = control.capture(arm, request, simulation=True)
    if measured:
        record["startup"] = MEASURED
    controller = control.MeasuredGripper if measured else control.Session
    session = controller(bus, arm, request, record, now=bus.now, sleep=bus.sleep)
    return session.run(lambda _: True)


def _latest_trial(arm, joint=None):
    """Measured starts consume the stop on the very next motion attempt."""
    latest = None
    for folder in so101.OBSERVATIONS.glob("motion-*"):
        capture = so101.load(folder / "capture.json")
        if joint is not None and capture["joint"] != joint:
            continue
        record, stamp, description = so101_training._record(folder, arm)
        if joint is None and so101_training._digest(capture) != record["capture_sha256"]:
            raise ValueError("Motion capture changed during stop review")
        if description.get("kind") != "motion":
            raise ValueError("Unexpected motion record")
        if (joint is None or "startup" in capture or capture["action"] == "stop-test"
                or capture["outcome"] != "complete"):
            if latest and stamp == latest[0]:
                raise ValueError("Ambiguous motion record order")
            if latest is None or stamp > latest[0]:
                latest = stamp, capture, record["capture_sha256"][:20]
    if not latest or latest[1]["reason"] != "stop-tested":
        raise ValueError("A successful restrained stop test on this joint is required first")
    return latest


def _stop_evidence(arm, joint):
    _, capture, token = _latest_trial(arm, joint)
    if "startup" in capture:
        raise ValueError("Ordinary motion requires a separate restrained stop test")
    return token


def _measured_stop(arm, port):
    stamp, prior, token = _latest_trial(arm)
    if (prior.get("startup") != MEASURED or prior.get("adapter") != port
            or prior["joint"] != "gripper" or prior["action"] != "stop-test"
            or prior["outcome"] != "complete" or prior["release"] != "verified-off"
            or prior["issues"] or prior["stop_excursion_counts"] > control.TOL
            or prior["stop_confirmed_s"] - prior["stop_requested_s"] < control.QUIET_S
            or not _recent(stamp)):
        raise ValueError("Need a recent measured gripper stop on this adapter")
    return token, prior


class MacGripper(control.MeasuredGripper):
    """Require intact release feedback before a separately approved follow-up."""

    def __init__(self, *args, prior, **kwargs):
        super().__init__(*args, **kwargs)
        if (self.request.action == "stop-test") != (prior is None):
            raise ValueError("Unexpected measured stop evidence")
        self.prior = prior

    def _preflight(self):
        super()._preflight()
        if self.prior is None:
            return
        # Recheck after the operator prompt as well. Never use historical
        # positions as commands. A power cycle can clear the gripper goal.
        stamp = so101.check_record(self.prior, self.arm)
        if not _recent(stamp):
            raise control.Halt("preflight", "Measured stop expired")
        tail = self.prior["trace"][-len(so101.JOINTS):]
        if tuple(e.get("joint") for e in tail) != so101.JOINTS:
            raise control.Halt("preflight", "Missing final six-joint release check")
        for event in tail:
            name, row = event["joint"], event["reading"]
            if (event["phase"] != "release" or row["torque"]
                    or row["position_counts"] != self.baseline[name]["position_counts"]
                    or any(row[k] != self.expected[name][k] for k in so101.RAM)):
                raise control.Halt("preflight", "Pose or settings changed since measured stop")
        if not self.expected[self.name]["goal_counts"]:
            raise control.Halt("preflight", "Gripper goal lost since measured stop")


def _approve(record, stopped, stop_evidence):
    """Obtain one fresh human decision while all six motors are still off."""
    prompt = secrets.token_hex(2).upper()
    print(f'All six read torque off. {record["joint"]} {record["action"]} '
          f'{record["delta_deg"]:+g} encoder degrees from {record["start_counts"]} '
          f'toward {record["target_counts"]} counts.', file=sys.stderr)
    if record.get("startup") == MEASURED:
        print("Measured gripper startup. The first goal at the freshly measured position "
              "can energize ID 6 immediately. IDs 1–5 remain read-only.", file=sys.stderr)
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


def _live(arm, request, port, *, measured=False):
    if measured and request.joint != "gripper":
        raise ValueError("Measured startup is for the gripper only")
    if not sys.stdin.isatty():
        raise ValueError("Live confirmation requires the attending operator's terminal")
    so101_publish.destination(so101_training.ROOT)
    evidence = prior = None
    if request.action != "stop-test":
        if measured:
            evidence, prior = _measured_stop(arm, port)
        else:
            evidence = _stop_evidence(arm, request.joint)
    so101.OBSERVATIONS.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="motion-", dir=so101.OBSERVATIONS))
    print(f"Private trace folder {folder}", file=sys.stderr, flush=True)
    record = control.capture(arm, request, simulation=False)
    if measured:
        record.update(startup=MEASURED, adapter=port)
    # Establish a writable local destination before opening anything. Preserve
    # an explicit unknown state if the process dies before orderly shutdown.
    so101_training._save(folder / "capture.json",
                         dict(record, release="unconfirmed", issues=["Session did not close"]))
    with _stop_signals() as stopped:
        try:
            with so101_read.open_port(port, arm["baud"]) as stream:
                stream.timeout = stream.write_timeout = .010
                if measured:
                    session = MacGripper(stream, arm, request, record, cancelled=stopped, prior=prior)
                else:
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
    for mode in (offline, live):
        mode.add_argument("--measured-start", action="store_true",
                          help="Gripper only. Treat the first measured goal as actuation.")
    args = parser.parse_args(argv)
    arm = so101.reference()
    raw = getattr(args, "request", None)
    measured = getattr(args, "measured_start", False)
    request = (Request("gripper", "stop-test" if measured else "return", 1.5) if raw is None
               else Request.parse(json.loads(raw, object_pairs_hook=so101.unique)))
    result = (_live(arm, request, args.port, measured=measured) if args.mode == "live"
              else demo(arm, request, measured=measured))
    print(json.dumps({k: v for k, v in result.items() if k not in ("trace", "adapter")},
                     indent=2, allow_nan=False))
    if result.get("publication", {}).get("state") == "pending":
        return 3
    return 0 if result["outcome"] == "complete" else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ImportError, OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"Session unavailable or incomplete. Do not retry motion. {exc}")
