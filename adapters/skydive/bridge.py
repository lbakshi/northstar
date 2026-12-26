"""Stream a private Pi session over pinned SSH. Never queue commands across sessions."""

import base64
import io
import json
import os
from pathlib import Path
import hashlib
import subprocess
import tarfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]


def bundle():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as archive:
        for pattern in (
            "adapters/hardware/so101*.py",
            "adapters/hardware/so101-northstar-v1.json",
            "docs/so101/northstar-2026-12-21.reference.json",
            "interfaces/commands/so101.py",
        ):
            for path in ROOT.glob(pattern):
                archive.add(path, arcname=str(path.relative_to(ROOT)))
    return buf.getvalue()


def ssh(address):
    args = [
        "ssh",
        "-T",
        "-oBatchMode=yes",
        "-oStrictHostKeyChecking=yes",
        "-oConnectTimeout=3",
        "-oServerAliveInterval=2",
        "-oServerAliveCountMax=2",
    ]
    if address:
        args += ["-oHostName=" + address, "-oHostKeyAlias=192.168.0.109"]
    return args + ["pi"]


def connect(address):
    # Versioned private directory, no edits to the running bench checkout.
    data = bundle()
    directory = "skydive-" + hashlib.sha256(data).hexdigest()[:20]
    cmd = ssh(address)
    setup = (
        f"umask 077 && mkdir -p {directory} && cd {directory} && tar xf - && "
        'python3 -B -c "import picamera2,serial,PIL,adapters.hardware.so101_skydive"'
    )
    subprocess.run(cmd + [setup], input=data, check=True, timeout=20)
    return subprocess.Popen(
        cmd + [f"cd {directory} && python3 -Bu -m adapters.hardware.so101_skydive"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )


def recent(sample, age=750):
    now = time.time() * 1000
    return sample and all(0 <= now - sample[k] < age for k in ("ms", "capture"))


def scan_supported(scan):
    return (
        isinstance(scan, dict)
        and type(scan.get("version")) is int
        and scan["version"] == 1
        and type(scan.get("limit_counts")) is int
        and scan["limit_counts"] == 64
        and type(scan.get("active")) is bool
    )


class Bridge:
    def __init__(self, enabled, validate, identity):
        self.enabled = enabled
        self.validate = validate
        self.identity = identity
        self.lock = threading.Lock()
        self.updated = threading.Condition(self.lock)
        self.sample = self.process = self.used = None
        self.status = "Connecting to paired Pi"
        self.owner = self.drag = self.last_add = None
        self.released_at = 0
        self.halted = False
        self.observed = {}
        self.scan_pending = None

    def run(self):
        while True:
            addresses = os.environ.get(
                "SKYDIVE_ADDRESSES", "100.83.106.102,,raspberrypi.local"
            ).split(",")
            if (
                "SKYDIVE_ADDRESSES" not in os.environ
                and Path("/sbin/ifconfig").exists()
            ):
                usb = subprocess.run(["/sbin/ifconfig", "en15"], capture_output=True)
                if b"inet 10.12.194." in usb.stdout:
                    addresses.insert(0, "10.12.194.1")
            for address in addresses:
                try:
                    with connect(address) as process:
                        with self.lock:
                            self.process = process
                            self.status = "Connected · awaiting paired observation"
                        for line in process.stdout:
                            s = json.loads(line)
                            # Small clock offsets can exceed LAN transit time.
                            # Keep original timestamps and all age/skew checks.
                            ahead = max(s["capture"], s["ms"]) - time.time() * 1000
                            if 0 < ahead <= 125:
                                time.sleep(ahead / 1000)
                            if (
                                s["id"] != self.identity
                                or not self.validate(s["row"])
                                or abs(s["capture"] - s["ms"]) > 250
                                or not recent(s, 2000)
                                or not base64.b64decode(
                                    s["jpeg"], validate=True
                                ).startswith(b"\xff\xd8")
                            ):
                                continue
                            s["image"] = "data:image/jpeg;base64," + s.pop("jpeg")
                            with self.lock:
                                if not scan_supported(s.get("slow_scan")):
                                    s.pop("slow_scan", None)
                                s["pilot"] = self.enabled
                                if self.halted:
                                    s.update(
                                        generation="",
                                        state="Stopped"
                                        if s["state"] == "Stopped"
                                        else "Stop requested",
                                    )
                                self.observed = {
                                    t: g
                                    for t, g in self.observed.items()
                                    if 0 <= s["capture"] - t < 750
                                }
                                self.observed[s["capture"]] = (
                                    s["generation"],
                                    s["row"][:2],
                                )
                                if (
                                    self.scan_pending
                                    and s["generation"] != self.scan_pending
                                    and s.get("slow_scan", {}).get("active") is False
                                ):
                                    self.scan_pending = None
                                self.sample = s
                                self.updated.notify_all()
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    subprocess.SubprocessError,
                ) as exc:
                    print("Pi link:", exc, flush=True)
                finally:
                    with self.lock:
                        self.process = self.sample = None
                        self.status = "Pi unavailable · checking paired SSH routes"
                time.sleep(2)
            time.sleep(12)

    def send(self, msg):
        if not self.process or self.process.poll() is not None:
            raise ValueError("No controller")
        self.process.stdin.write(json.dumps(msg).encode() + b"\n")
        self.process.stdin.flush()

    def command(self, msg, client=None):
        with self.lock:
            s = self.sample
            if not self.enabled:
                raise ValueError("Observation only")
            action = msg["action"]
            if action == "release":
                if (
                    self.drag
                    and client == self.owner
                    and self.drag[0] == msg["generation"]
                    and self.drag[3] == msg.get("gesture")
                ):
                    self.send(dict(action="release", generation=self.drag[0]))
                    self.drag = None
                    self.released_at = time.time() * 1000
                return "Released"
            if action == "stop":
                self.halted = True
                self.send(dict(action="stop"))
                return "Stop sent · check telemetry"
            if action == "match_hold":
                if (not client or client[0] != "local" or self.halted or not recent(s)
                        or s["state"] != "Stopped" or any(s["faults"])
                        or not s.get("hold_joint") or msg.get("joint") != s["hold_joint"]
                        or not s.get("hold_ticket") or msg.get("ticket") != s["hold_ticket"]
                        or not 0 <= time.time() * 1000 - msg["capture"] < 750
                        or self.observed.get(msg["capture"]) != (s["generation"], s["row"][:2])):
                    raise ValueError("Need a fresh local stopped joint observation")
                self.send(dict(action=action, capture=msg["capture"], ticket=s["hold_ticket"],
                               joint=s["hold_joint"]))
                return "Hold requested · check joint target before Resume"
            if action == "resume":
                # Explicit operator re-admission. The Pi re-verifies the hold
                # before it accepts any command; nothing moves on resume.
                if not self.halted and (not s or s["state"] != "Stopped"):
                    raise ValueError("Not stopped")
                self.drag = None
                self.scan_pending = None
                self.send(dict(action="resume"))
                self.halted = False
                return "Resume sent · verifying hold"
            if (
                self.halted
                or not recent(s)
                or msg["generation"] != s["generation"]
                or not 0 <= time.time() * 1000 - msg["capture"] < 750
                or msg["capture"] not in self.observed
                or msg["capture"] > s["capture"]
            ):
                raise ValueError("Stale or stopped")
            scan_state = s.get("slow_scan")
            if action not in ("watch", "scan") and (
                self.scan_pending
                or isinstance(scan_state, dict) and scan_state.get("active") is True
            ):
                raise ValueError("Slow scan owns the arm")
            concurrent = (
                s["state"] in ("Moving", "Dragging", "Settling") and "busy" in s
            )

            def free(indices):
                observed_generation, observed = self.observed[msg["capture"]]
                if (
                    not concurrent
                    or self.owner != client
                    or not client
                    or not client[1]
                    or not s["generation"]
                    or observed_generation != s["generation"]
                    or any(s["faults"])
                    or any(
                        i in s["busy"]
                        or any(
                            msg[k][i] != observed[j][i]
                            or observed[j][i] != s["row"][j][i]
                            for j, k in enumerate(("pose", "goals"))
                        )
                        for i in indices
                    )
                ):
                    raise ValueError("Joint busy or observation changed")

            if action == "add":
                values = msg["delta"]
                if (
                    not isinstance(values, list)
                    or len(values) != 6
                    or not any(values)
                    or any(type(v) is not int for v in values)
                ):
                    raise ValueError("Invalid additional offsets")
                indices = [i for i, d in enumerate(values) if d]
                free(indices)
                if (
                    not s.get("bounds")
                    or any(
                        not s["bounds"][i][0] <= values[i] <= s["bounds"][i][1]
                        for i in indices
                    )
                    or (
                        self.last_add
                        and self.last_add[0] == s["generation"]
                        and msg["capture"] <= self.last_add[1]
                    )
                    or (
                        self.drag
                        and self.drag[0] == s["generation"]
                        and self.drag[1] in indices
                    )
                ):
                    raise ValueError("Stale, occupied or outside travel")
                self.last_add = (s["generation"], msg["capture"])
                self.send(dict(action="watch", capture=msg["capture"]))
                self.send(msg)
                return "Added to current move"
            if action == "drag":
                generation, i, target = msg["generation"], msg["joint"], msg["target"]
                if (
                    not generation
                    or not client
                    or not client[1]
                    or any(s["faults"])
                    or not s.get("drag_ms")
                    or not 0 <= time.time() * 1000 - msg["capture"] < s["drag_ms"]
                    or type(i) is not int
                    or not 0 <= i < 6
                    or type(target) is not int
                    or self.observed[msg["capture"]][0] != generation
                ):
                    raise ValueError("Invalid or stale drag")
                lo, hi = s["bounds"][i]
                if not lo <= target - s["row"][1][i] <= hi:
                    raise ValueError("Outside drag bounds")
                gesture = msg.get("gesture")
                if concurrent and (not self.drag or self.drag[0] != generation):
                    free([i])
                    if (
                        s.get("dragging") is not None
                        or not gesture
                        or msg["capture"] <= self.released_at
                    ):
                        raise ValueError("Another drag is active")
                elif self.used == generation:
                    if (
                        not self.drag
                        or self.drag[:2] != (generation, i)
                        or self.drag[3] != gesture
                        or self.owner != client
                        or msg["capture"] <= self.drag[2]
                        or msg["capture"] - self.drag[2] >= s["drag_ms"]
                        or s["state"]
                        not in ("Holding", "Dragging", "Moving", "Settling")
                    ):
                        raise ValueError("Drag no longer owned")
                elif (
                    s["state"] != "Holding"
                    or self.observed[msg["capture"]][1] != s["row"][:2]
                    or msg["pose"] != s["row"][0]
                    or msg["goals"] != s["row"][1]
                ):
                    raise ValueError("Reobserve before dragging")
                self.used, self.owner = generation, client
                self.drag = (generation, i, msg["capture"], gesture)
                self.send(dict(action="watch", capture=msg["capture"]))
                self.send(msg)
                return "Tracking"
            if action == "watch":
                if self.owner is None or self.owner == client:
                    self.send(dict(action="watch", capture=msg["capture"]))
                return "Watching"
            if action == "scan":
                scan = s.get("slow_scan")
                delta = msg.get("delta")
                if (
                    not scan_supported(scan)
                    or not client or not client[1]
                    or s.get("busy") != [] or s.get("dragging") is not None
                    or s.get("faults") != [False] * 6
                    or type(msg["capture"]) is not int
                    or not recent(s, 350)
                    or abs(s["capture"] - s["ms"]) > 25
                    or scan["active"]
                    or self.scan_pending
                    or s.get("torque") != [1] * 6
                    or any(type(t) is not int for t in s["torque"])
                    or s["state"] != "Holding"
                    or not 0 <= time.time() * 1000 - msg["capture"] < 350
                    or not isinstance(delta, list)
                    or len(delta) != 6
                    or type(delta[0]) is not int
                    or not 0 < abs(delta[0]) <= scan["limit_counts"]
                    or any(type(d) is not int or d != 0 for d in delta[1:])
                    or not s.get("bounds")
                    or len(s["bounds"]) != 6
                    or not s["bounds"][0][0] <= delta[0] <= s["bounds"][0][1]
                    or not s["bounds"][0][0]
                    <= s["row"][0][0] + delta[0] - s["row"][1][0]
                    <= s["bounds"][0][1]
                ):
                    raise ValueError("Slow scan unavailable or invalid")
            if (
                self.observed[msg["capture"]] != (s["generation"], s["row"][:2])
                or self.used == s["generation"]
                or not s["generation"]
                or msg["pose"] != s["row"][0]
                or msg["goals"] != s["row"][1]
                or any(s["faults"])
                or (action, s["state"])
                not in [("engage", "Passive"), ("move", "Holding"), ("scan", "Holding")]
            ):
                raise ValueError("Reobserve before piloting")
            if action == "move":
                v = msg["delta"]
                if (
                    not isinstance(v, list)
                    or len(v) != 6
                    or not any(v)
                    or any(type(d) is not int for d in v)
                ):
                    raise ValueError(
                        "Use integer offsets with at least one moving joint"
                    )
                bounds = s.get("bounds")
                if not bounds or len(bounds) != len(v):
                    raise ValueError("Missing Pi travel bounds")
                if any(d and not low <= d <= high for d, (low, high) in zip(v, bounds)):
                    raise ValueError("Outside Pi travel bounds")
            self.owner = client
            self.send(dict(action="watch", capture=msg["capture"]))
            self.used = s["generation"]
            self.send(msg)
            if action == "scan":
                self.scan_pending = s["generation"]
            return "Sent · waiting for feedback"
