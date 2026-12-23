"""Pi-local, single restrained gripper interruption from a verified cold start."""
import argparse
import json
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


class ColdGripper(control.Session):
    """Zero is never a target. Only ID 6 can receive a write."""

    def __init__(self, stream, arm, record, **kwargs):
        super().__init__(stream, arm, TEST, record, **kwargs)
        self.engaged = False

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
        print(f"All torque off. Gripper {snapshot['start_counts']} toward "
              f"{snapshot['target_counts']} counts. First write of position may energize. "
              "Interrupt after about 6 counts and release. Confirm independent support, "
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
    parser.add_argument("--stop-test", action="store_true")
    args = parser.parse_args()
    if args.stop_test and not sys.stdin.isatty():
        parser.error("Attending operator terminal required")
    arm = so101.reference()
    record = control.capture(arm, TEST, simulation=False)
    record["kind"] = "pi-stop-test" if args.stop_test else "pi-read-only"
    root = Path.home() / ".local/state/northstar"
    root.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="gripper-", dir=root))
    print("Pi trace", folder, flush=True)
    trace = folder / "capture.json"
    so101_training._save(trace, dict(record, release="unknown"))
    with motion._stop_signals() as stopped:
        with open_adapter(args.port) as port:
            session = ColdGripper(port, arm, record, cancelled=stopped)
            if args.stop_test:
                session.run(lambda snapshot: approve_gripper(snapshot, stopped))
            else:
                for _ in range(4):
                    session._preflight()
                record.update(outcome="read-only", reason="72 checks passed")
        if record["release"] == "unconfirmed":
            print("TORQUE UNKNOWN. Keep clear and use independent cutoff.", file=sys.stderr)
        so101_training._save(trace, record)
    if record["issues"]:
        print("Stopped:", *record["issues"], "Torque release:", record["release"])
        temps = [e["reading"]["temperature_c"] for e in record["trace"]
                 if e.get("joint") == "gripper"]
        if temps:
            print(f"Gripper temperature (C): initial {temps[0]}, peak {max(temps)}, last {temps[-1]}")
    else:
        print(json.dumps({k: v for k, v in record.items() if k != "trace"}))
    return int(bool(record["issues"]))


if __name__ == "__main__":
    sys.exit(main())
