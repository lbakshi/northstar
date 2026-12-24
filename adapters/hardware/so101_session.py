"""Pi-local Astra adapter. No serial access in the camera/client process."""
import argparse
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import time

from . import so101_control as control


class CancelTask(Exception):
    pass


class Persistent:
    """Mixin for Pi Sweep. The parent owns engagement and final release."""

    def __init__(self, *args, channel, **kwargs):
        super().__init__(*args, **kwargs)
        self.channel = channel
        self.record.update(action="session", session_seconds=60, idle_seconds=15)
        self.revision = 0
        self.view = None
        self.running = False

    def _check_cancel(self):
        super()._check_cancel()
        if self.running and self.now() >= self.deadline:
            raise control.Halt("timeout", "Session expired")

    def _sweep(self, *, cleanup=False):
        super()._sweep(cleanup=cleanup)
        if self.running and not cleanup:
            self._check_cancel()
            if self.phase != "idle":
                message = self.channel.poll()
                if message is not None:
                    if self.phase == "move" and message == {"op": "cancel"}:
                        self.channel.reply({"status": "cancelling"})
                        raise CancelTask()
                    self.channel.reply({"status": "busy"})

    def _move(self, target):
        if target == self.expected[self.name]["goal_counts"]:
            self._settle()
            return
        if target == self.position:
            self._command(42, target)
            self._settle()
            return
        # Recompute segments from feedback, keeping the original signed corridor.
        from .so101_pi import waypoints
        self.targets = waypoints(self.position, target - self.position, self.arm["joints"][self.name])
        super()._leg(target)
        if abs(self.position - target) > control.TOL:
            raise control.Halt("tracking", "Endpoint missed")

    def _leg(self, target, *, stop_test=False):
        if stop_test or target != self.origin + self.offset:
            raise control.Halt("tracking", "Invalid session envelope")
        self.running = True
        self.deadline = min(self.expires, self.now() + self.record["session_seconds"])
        idle = self.now() + self.record["idle_seconds"]
        self.phase = "idle"
        self.channel.open()
        while True:
            self._sweep()
            if not self.quiet:
                raise control.Halt("tracking", "Unstable hold")
            if self.now() >= idle:
                raise control.Halt("timeout", "Astra idle timeout")
            msg = self.channel.poll()
            if msg is None:
                continue
            op = msg.get("op") if isinstance(msg, dict) else None
            if op == "observe" and msg == {"op": op}:
                idle = self.now() + self.record["idle_seconds"]
                self.view = (self.now(), self.position)
                self.channel.reply(dict(status="ready", revision=self.revision,
                    observed_s=self.view[0], origin=self.origin, limit=target,
                    remaining_s=self.deadline-self.now(), arm_id=self.arm["arm_id"],
                    frame=self.arm["frame"], counts_per_turn=self.arm["counts_per_turn"],
                    motors={e["joint"]: e["reading"] for e in self.record["trace"][-6:]}))
                continue
            if op == "move":
                offset = msg.get("offset_counts")
                if (set(msg) != {"op", "offset_counts", "revision", "observed_s"}
                        or type(offset) is not int or not min(0, self.offset) <= offset <= max(0, self.offset)
                        or not self.view or msg["revision"] != self.revision
                        or msg["observed_s"] != self.view[0] or self.now()-self.view[0] > 10
                        or self.position != self.view[1]):
                    self.channel.reply({"status": "rejected"})
                    continue
                self._event(operation=op, offset_counts=offset, revision=self.revision)
                self.phase = "move"
                self.channel.reply({"status": "accepted"})
                try:
                    self._move(self.origin + offset)
                except CancelTask:
                    self.wait_started = None
                    self.phase = "cancel"
                    self._settle(limit=.45)
                    self._move(self.origin)
            elif op in ("finish", "cancel", "end") and msg == {"op": op}:
                self._event(operation=op, revision=self.revision)
                self.phase = op
                self.channel.reply({"status": "returning"})
                self._move(self.origin)
                if op == "end":
                    return
            else:
                self.channel.reply({"status": "rejected"})
                continue
            self.revision += 1
            self.view = None
            self.phase = "idle"
            idle = self.now() + self.record["idle_seconds"]


class Channel:
    def __init__(self, folder):
        self.path = str(folder / "astra.sock")

    def open(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.sock.setblocking(False)
        self.sock.bind(self.path)

    def close(self):
        if hasattr(self, "sock"):
            self.sock.close()
            Path(self.path).unlink(missing_ok=True)

    def poll(self):
        try:
            data, self.peer = self.sock.recvfrom(513)
        except BlockingIOError:
            return None
        try:
            msg = json.loads(data) if len(data) <= 512 else {}
            return msg if isinstance(msg, dict) else {}
        except ValueError:
            return {}

    def reply(self, data):
        self.sock.sendto(json.dumps(data).encode(), self.peer)


def exchange(path, msg):
    with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        sock.bind(tmp + "/client")
        sock.settimeout(1)
        sock.connect(str(path))
        sock.send(json.dumps(msg).encode())
        return json.loads(sock.recv(32768))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("op", choices=["observe", "move", "finish", "cancel", "end"])
    parser.add_argument("--offset-counts", type=int)
    args = parser.parse_args()
    path = args.folder / "astra.sock"
    view = args.folder / "view.json"
    msg = dict(op=args.op)
    if args.op == "observe":
        before = exchange(path, msg)
        if before["status"] != "ready":
            print(json.dumps(before))
            return
        view.unlink(missing_ok=True)
        image = args.folder / "wrist.jpg"
        image.unlink(missing_ok=True)
        start = time.monotonic()
        subprocess.run(["rpicam-still", "-n", "-t", "850", "--width", "640",
                        "--height", "480", "-o", str(image)], timeout=6, check=True)
        end = time.monotonic()
        if not image.stat().st_size:
            raise SystemExit("Empty camera frame")
        after = exchange(path, msg)
        if (after["status"] != "ready" or after["revision"] != before["revision"]
                or any(v["position_counts"] != after["motors"][k]["position_counts"]
                       for k, v in before["motors"].items())):
            raise SystemExit("Pose changed during capture")
        after.update(image=str(image), camera_window_s=[start, end], clock="Pi monotonic")
        view.write_text(json.dumps(after))
        print(json.dumps(after))
        return
    if args.op == "move":
        state = json.loads(view.read_text())
        msg.update(revision=state["revision"], observed_s=state["observed_s"],
                   offset_counts=args.offset_counts)
    print(json.dumps(exchange(path, msg)))


if __name__ == "__main__":
    main()
