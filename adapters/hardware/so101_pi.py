"""Pi-local restrained gripper trials. Default to read-only observations."""
import argparse
import json
import math
import os
from pathlib import Path
import select
import sys
import termios
import time
import tty
import tempfile

from interfaces.commands.so101 import Request
from . import so101, so101_control as control, so101_motion as motion, so101_training

TEST = Request("gripper", "stop-test", 1.5)


def travel_counts(degrees):
    """A single calibrated gripper sweep. Round toward zero."""
    if not math.isfinite(degrees) or not 1 <= abs(degrees) <= 12:
        raise ValueError("Gripper travel must be signed 1 to 12 encoder degrees")
    return int(degrees * 4096 / 360)


def waypoints(origin, offset, joint):
    lower = joint["range_min"] + control.MAX_LAG
    upper = joint["range_max"] - control.MAX_LAG
    if not (lower <= origin <= upper and lower <= origin + offset <= upper):
        raise control.Halt("preflight", "Insufficient margin inside saved limits")
    count = math.ceil(abs(offset) / 20)
    return [origin + round(offset * i / count) for i in range(1, count + 1)]


def check_stop(root, arm, port):
    """Only the most recent powered session can authorize a follow-up."""
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    for path in sorted(root.glob("gripper-*/capture.json"),
                       key=lambda p: p.stat().st_mtime_ns, reverse=True):
        r = so101.load(path)
        if r["kind"] == "pi-read-only":
            continue
        age = time.monotonic() - r.get("finished_s", -1e9)
        if (r["kind"] == "pi-stop-test" and r.get("boot") == boot and 0 <= age <= 300
                and r.get("port") == port and r["simulation"] is False
                and r["joint"] == "gripper" and r["outcome"] == "complete"
                and r["reason"] == "stop-tested" and not r["issues"]
                and r["release"] == "verified-off" and r["stop_excursion_counts"] <= control.TOL
                and r["stop_confirmed_s"] - r["stop_requested_s"] >= control.QUIET_S
                and all(r.get(k) == v for k, v in so101.identity(arm).items())):
            return r
        break
    raise ValueError("No recent verified restrained stop on this Pi and adapter")


class ColdGripper(control.Session):
    """Zero is never a target. Only ID 6 can receive a write."""

    def __init__(self, stream, arm, record, **kwargs):
        super().__init__(stream, arm, TEST, record, **kwargs)
        self.engaged = False
        self.motor_busy = False
        self.busy_since = None
        self.wait_started = None

    def _wait_for_feedback(self, previous, goal, stamp):
        # Pause only the ramp clock. Wall time, telemetry and every stop
        # condition continue to run. Never catch up with a larger step.
        gap = abs(previous - self.position)
        if gap > control.MAX_LAG or abs(goal - previous) > control.TOL:
            raise control.Halt("tracking", "Measured lag or requested step exceeded limit")
        if self.wait_started is not None and stamp - self.wait_started >= .100:
            raise control.Halt("tracking", "Gripper did not catch up within 100 ms")
        # Speed and the moving flag can disagree. Do not advance the
        # command while either still indicates the previous step is moving.
        if self.busy_since is not None and stamp - self.busy_since >= .100:
            raise control.Halt("tracking", "No verified rest within 100 ms")
        if self.motor_busy and (previous != goal or self.busy_since is not None):
            if self.busy_since is None:
                self.busy_since = stamp
                self._event(wait_for_rest=True, gap_counts=gap)
            return True
        self.busy_since = None
        if self.wait_started is not None and gap >= self.wait_gap:
            # A shorter sample interval can round back to the old target.
            # That is not evidence of encoder progress.
            return True
        if abs(goal - self.position) <= control.MAX_LAG:
            self.wait_started = None
            return False
        if self.wait_started is None:
            self.wait_gap = gap
            self.wait_started = stamp
            self._event(wait_for_feedback=True, gap_counts=gap)
        return True

    def _inactive_zero(self, name, row):
        if name == self.name and self.engaged:
            return False
        # A released gripper may retain its last target. It must pass the
        # ordinary saved-range and tracking checks, never the zero exception.
        aligned = name == self.name and row["goal_counts"] != 0
        if (row["goal_counts"] and not aligned) or row["torque"] or row["goal_time_raw"]:
            raise control.Halt("preflight", f"{name}: expected inactive zero goal")
        if name in self.baseline and row["position_counts"] != self.baseline[name]["position_counts"]:
            raise control.Halt("tracking", f"{name}: moved while inactive")
        return not aligned

    def _gap_error(self, name, position, goal, reason):
        if self.phase != "release" or name != self.name:
            return super()._gap_error(name, position, goal, reason)
        # A stale target still fails the session. Finish observing actual
        # torque and rest for the whole release window, independently.
        if "release_gap_counts" not in self.record:
            self.record["release_gap_counts"] = goal - position
            self.release_origin = getattr(self, "release_origin", position)
            control.failure(self.record, control.Halt("tracking", "Gripper release goal mismatch"))

    def _validate(self, name, row, stamp):
        super()._validate(name, row, stamp)
        if name == self.name:
            self.motor_busy = bool(row["moving"] or row["speed_raw"])
        if name == self.name and self.phase == "release":
            if not hasattr(self, "release_origin"):
                self.release_origin = self.position
            if abs(self.position - self.release_origin) > 1:
                raise control.Halt("release", "Drift during release verification")

    def _engage(self):
        # A goal can itself turn torque on. Never enable against the zero goal.
        self._check_cancel()
        self._check_time(self.last)
        if (self.position != self.origin or self.servo_id != 6 or self.engaged
                or any(self.expected[self.name][key] != value
                       for key, value in control.SETTINGS.values())):
            raise control.Halt("preflight", "Gripper pose or limits changed")
        self._event(address=42, value=self.position)
        self.written = self.engaged = True
        self.expected[self.name]["goal_counts"] = self.position
        control._write(self.stream, 6, 42, self.position)
        self.powered = True
        self._check_time(self.last)
        # Require actual torque-on feedback before any ramp. No fallback enable.
        self._sweep()


class SyncGripper(ColdGripper):
    """Attended zero-travel recovery only. Never chase a moving encoder."""

    def __init__(self, stream, arm, record, **kwargs):
        super().__init__(stream, arm, record, **kwargs)
        self.offset = 0
        record.update(action="sync", delta_deg=0)

    def _gap_error(self, name, position, goal, reason):
        if (self.phase == "preflight" and not self.engaged and name == self.name
                and 0 < abs(position - goal) <= control.MAX_LAG):
            return
        raise control.Halt(reason, f"{name} outside recovery window")

    def _validate(self, name, row, stamp):
        super()._validate(name, row, stamp)
        if name != self.name:
            return
        if any(row[key] != value for key, value in control.SETTINGS.values()):
            raise control.Halt("preflight", "Expected verified low limits from the previous trial")
        if row["position_counts"] != self.baseline[name]["position_counts"] or row["speed_raw"]:
            raise control.Halt("tracking", "Unexpected movement during synchronization")
        if self.engaged and (row["moving"] or row["position_counts"] != row["goal_counts"]):
            raise control.Halt("tracking", "Synchronization did not settle at the original count")

    def _preflight(self):
        super()._preflight()
        start = self.now()
        while self.now() - start < control.QUIET_S:
            self._sweep()
        self.record["prior_goal"] = self.expected[self.name]["goal_counts"]
        if not self.record["prior_goal"]:
            raise control.Halt("preflight", "Zero goal requires normal startup checks")

    def run(self, approve):
        if self.used:
            raise ValueError("A session cannot be replayed")
        self.used = True
        try:
            self._preflight()
            if self.record["prior_goal"] == self.position:
                self.record.update(outcome="complete", reason="already-aligned")
                return self.record
            if approve(self.record) is not True:
                raise control.Halt("cancelled", "No recovery approval")
            self.last = self.previous = None
            self.received.clear()
            self.history.clear()
            self._preflight()
            self.phase = "hold"
            self._engage()
            self._settle()
            self._check_cancel()
            self.record.update(outcome="complete", reason="synchronized")
        except (Exception, KeyboardInterrupt) as exc:
            control.failure(self.record, exc)
        finally:
            if self.written:
                try:
                    self._release()
                except (Exception, KeyboardInterrupt) as exc:
                    control.failure(self.record, control.Halt("release", f"Release unconfirmed. {exc}"))
        return self.record


class Sweep(ColdGripper):
    """One approved envelope with fresh feedback throughout each short leg."""

    def __init__(self, stream, arm, record, degrees, stop, **kwargs):
        super().__init__(stream, arm, record, **kwargs)
        self.request = Request("gripper", "step", 1)
        self.offset = travel_counts(degrees)
        record.update(action="sweep", delta_deg=degrees, stop_utc=stop["captured_utc"])
        self.expires = stop["finished_s"] + 300
        self.stop_pose = {e["joint"]: e["reading"]["position_counts"]
                          for e in stop["trace"] if e["phase"] == "release" and "reading" in e}

    def _preflight(self):
        super()._preflight()
        if self.now() >= self.expires:
            raise control.Halt("preflight", "Stop evidence expired")
        self.targets = waypoints(self.origin, self.offset, self.arm["joints"]["gripper"])
        if any(self.baseline[n]["position_counts"] != self.stop_pose.get(n)
               for n in so101.JOINTS):
            raise control.Halt("preflight", "Pose changed since stop test")

    def _leg(self, target, *, stop_test=False):
        # Reuse the ordinary ramp, timing, lag and settling limits. No
        # retries, no separate enables, and no overshoot beyond the envelope.
        if target != self.targets[-1] or stop_test:
            raise control.Halt("tracking", "Unexpected sweep request")
        for waypoint in self.targets:
            if abs(waypoint - self.position) > 22:
                raise control.Halt("tracking", "Segment exceeds two degrees")
            super()._leg(waypoint)
            self._check_cancel()


def open_adapter(path):
    import serial
    from serial.tools import list_ports
    devices = [p for p in list_ports.comports()
               if (p.vid, p.pid) == (0x1a86, 0x55d3) and p.serial_number]
    if not any(path == f"/dev/serial/by-id/usb-1a86_USB_Single_Serial_{p.serial_number}-if00"
               and os.path.realpath(path) == p.device for p in devices):
        raise ValueError("Expected the specified Waveshare USB serial adapter")
    port = serial.Serial(None, 1_000_000, timeout=.010, write_timeout=.010, exclusive=True)
    port.dtr = port.rts = False
    port.port = path
    return port


def approve_gripper(snapshot, stopped):
    """Require one fresh local operator gesture after the measured pose appears."""
    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd, termios.TCSAFLUSH)
        if snapshot["action"] == "sweep":
            print(f"Review restrained stop {snapshot['stop_utc']}. Confirm unchanged support, "
                  "clearance through the entire sweep, and satisfactory stopping before approval.")
        plan = ("One sweep then release." if snapshot["action"] == "sweep"
                else "Interrupt after about 6 counts, then release.")
        if snapshot["action"] == "sync":
            plan = (f"Replace stored goal {snapshot['prior_goal']} with the measured count, "
                    "verify and release. No travel requested.")
        print(f"All torque off. Gripper {snapshot['start_counts']} toward "
              f"{snapshot['target_counts']} counts. First write of position may energize. "
              f"{plan} Confirm independent support, "
              "empty jaws, hands clear and accessible cutoff.\n"
              "Press lowercase g once within 30 seconds to run. Other keys cancel. "
              "Ctrl-C stops.", flush=True)
        deadline = time.monotonic() + 30
        while not stopped() and time.monotonic() < deadline:
            if select.select([fd], [], [], .1)[0]:
                return (os.read(fd, 64) == b"g" and not stopped()
                        and time.monotonic() < deadline)
        return False
    finally:
        termios.tcsetattr(fd, termios.TCSAFLUSH, saved)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--port", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sync-gripper", action="store_true")
    mode.add_argument("--check-sync", action="store_true")
    mode.add_argument("--stop-test", action="store_true")
    mode.add_argument("--sweep-deg", type=float)
    args = parser.parse_args()
    sweep = args.sweep_deg is not None
    live = args.stop_test or sweep or args.sync_gripper
    if live and not sys.stdin.isatty():
        parser.error("Attending operator terminal required")
    arm = so101.reference()
    record = control.capture(arm, TEST, simulation=False)
    record["kind"] = "pi-stop-test" if args.stop_test else "pi-read-only"
    root = Path.home() / ".local/state/northstar"
    root.mkdir(parents=True, exist_ok=True)
    record.update(boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(), port=args.port)
    if args.sync_gripper:
        record["kind"] = "pi-sync"
    if sweep:
        travel_counts(args.sweep_deg)
        stop = check_stop(root, arm, args.port)
        record["kind"] = "pi-sweep"
    folder = Path(tempfile.mkdtemp(prefix="gripper-", dir=root))
    print("Pi trace", folder, flush=True)
    trace = folder / "capture.json"
    so101_training._save(trace, dict(record, release="unknown"))
    with motion._stop_signals() as stopped:
        with open_adapter(args.port) as port:
            if args.sync_gripper or args.check_sync:
                session = SyncGripper(port, arm, record, cancelled=stopped)
            elif sweep:
                session = Sweep(port, arm, record, args.sweep_deg, stop, cancelled=stopped)
            else:
                session = ColdGripper(port, arm, record, cancelled=stopped)
            if live:
                session.run(lambda snapshot: approve_gripper(snapshot, stopped))
            else:
                try:
                    for _ in range(1 if args.check_sync else 4):
                        session._preflight()
                    record.update(outcome="read-only", reason="sync inspection" if args.check_sync else "72 checks passed")
                except (control.Halt, OSError, RuntimeError, ValueError) as exc:
                    control.failure(record, exc)
        if record["release"] == "unconfirmed":
            print("TORQUE UNKNOWN. Keep clear and use independent cutoff.", file=sys.stderr)
        record["finished_s"] = time.monotonic()
        so101_training._save(trace, record)
    if record["issues"]:
        print("Stopped:", *record["issues"], "Torque release:", record["release"])
        temps = [e["reading"]["temperature_c"] for e in record["trace"]
                 if e.get("joint") == "gripper"]
        last = next((e["reading"] for e in reversed(record["trace"])
                     if e.get("joint") == "gripper"), None)
        if last:
            print("Last gripper position", last["position_counts"], "goal", last["goal_counts"],
                  "torque flag", last["torque"])
        if temps:
            print(f"Gripper temperature (C): initial {temps[0]}, peak {max(temps)}, last {temps[-1]}")
    else:
        print(json.dumps({k: v for k, v in record.items() if k != "trace"}))
    return int(bool(record["issues"]))


if __name__ == "__main__":
    sys.exit(main())
