"""Pi-local Skydive session. One serial owner. No torque or EEPROM writes."""

from collections import deque
import base64
import io
import json
from pathlib import Path
import secrets
import sys
import threading
import time

from . import so101, so101_limits, so101_pi_read
from .so101_hold import FRESH, QUIET, SETTLE_NS, measured_origin
from .so101_pulse import LEAD
from .so101_return import measured
from .so101_temperature import TemperatureGate
from .so101_wrist_trial import _packet, _write_ack, VIEW_JOINTS

NAMES = so101.JOINTS
KEYS = ("position_counts", "goal_counts", "load_raw", "temperature_c", "current_raw")
LEADS = (8, 16, 18, 9, 8, 8)
clock = time.monotonic_ns
DRAG_MS = 350


def travel(arm, goals):
    """Signed available goal travel, in saved encoder counts."""
    result = []
    for name, goal in zip(NAMES, goals):
        joint = arm["joints"][name]
        result.append(
            [
                joint["range_min"] + LEAD[name] - goal,
                joint["range_max"] - LEAD[name] - goal,
            ]
        )
    return result


def group(arm, goals, values):
    bounds = travel(arm, goals)
    if not any(values) or any(
        d and not low <= d <= high for d, (low, high) in zip(values, bounds)
    ):
        raise ValueError("Outside available joint travel")
    return {i: g + d for i, (g, d) in enumerate(zip(goals, values)) if d}


def advance(targets, goals, pos):
    # Use one common fraction per group. A slow axis holds its partners
    # back without delaying independent groups or a live drag.
    fraction = 1.0
    for i, end in targets.items():
        delta = end - goals[i]
        if delta:
            room = LEADS[i] + (pos[i] - goals[i]) * (1 if delta > 0 else -1)
            fraction = min(fraction, max(0, room) / abs(delta))
    return {
        i: goals[i] + round((end - goals[i]) * fraction) for i, end in targets.items()
    }


def write_goal(port, name, value, motion):
    if not motion:
        return _packet(port, 42, value, name)
    joint = VIEW_JOINTS[name]
    if not joint["range_min"] + 5 <= value <= joint["range_max"] - 5:
        raise ValueError("Invalid teleop goal")
    # Atomic STS position, time and running speed. Phase bit 3 checked
    # in every sweep. Leave acceleration and torque limit untouched.
    _write_ack(port, joint["id"], 42, value.to_bytes(2, "little") + bytes(4))


def vector(row, key):
    return [row[n][key] for n in NAMES]


class Pilot:
    def __init__(self, write):
        self.arm = so101.reference()
        self.write = write
        self.thermal = TemperatureGate()
        self.history = deque(maxlen=100)
        self.goals = self.drive = self.previous = self.hold = None
        self.groups = []
        self.stalled = {}
        self.timeout = 4_000_000_000
        self.reason = ""
        self.result = "Observing"
        self.state = "Checking"
        self.quiet = self.started = 0
        self.generation = secrets.token_hex(16)
        self.drag = None

    def stop(self, reason):
        self.groups.clear()
        self.drag = None
        self.state = "Stopped"
        self.reason = self.reason or str(reason)
        self.generation = ""

    def check(self, row, limits, now):
        if tuple(row) != tuple(NAMES):
            raise ValueError("Incomplete sweep")
        pending = so101_limits.pending(limits, row, self.thermal, lambda _: None)
        torque = vector(row, "torque")
        powered = torque == [1] * 6
        if not powered and (any(torque) or self.goals is not None):
            raise ValueError("Unexpected torque state")
        steady = self.previous is not None
        goals = vector(row, "goal_counts")
        drive = vector(row, "torque_limit_raw")
        if self.drive is None:
            self.drive = drive
            self.speeds = vector(row, "speed_setting_raw")
            if powered:
                self.goals = goals
        if (
            powered != (self.goals is not None)
            or drive != self.drive
            or (powered and goals != self.goals)
        ):
            raise ValueError("Target or drive changed")
        for i, n in enumerate(NAMES):
            v = row[n]
            invalid = so101.inspect_joint(
                self.arm,
                n,
                dict(v, torque=0, moving=0, speed_raw=0),
                allow_unset=not powered,
            )
            if (
                invalid
                or v["goal_time_raw"]
                or v["acceleration"] != 1
                or not (v["phase_raw"] & 8)
                or v["speed_setting_raw"] != self.speeds[i]
                or not 80 <= drive[i] <= (80, 140, 150, 80, 80, 80)[i]
                or not 105 <= v["voltage_decivolts"] <= 130
                or v["current_raw"] >= 100
                or v["moving"] not in (0, 1)
                or not 0 <= now - v["received_ns"] <= FRESH
                or powered
                and abs(v["position_counts"] - goals[i]) > LEADS[i] + 2
            ):
                raise ValueError(f"{n} feedback or setup outside bench profile")
            if self.previous:
                old = self.previous[n]
                change = abs(v["position_counts"] - old["position_counts"])
                if not 0 < v["received_ns"] - old["received_ns"] <= FRESH:
                    raise ValueError(f"{n} feedback discontinuity")
                steady &= not (change or v["moving"] or v["speed_raw"])
        # During travel the encoder should be moving. Only admission and
        # settling need quiet sweeps. Thermal pauses still inhibit every write.
        self.thermal_pause = pending
        self.previous = row
        self.quiet = self.quiet + 1 if steady and not pending else 0
        return powered

    def busy(self):
        return sorted(
            {i for g in self.groups for i in g}
            | ({self.drag} if self.drag is not None else set())
        )

    def remaining(self):
        return max(
            (abs(end - self.goals[i]) for g in self.groups for i, end in g.items()),
            default=0,
        )

    def add_group(self, values, now):
        if len(values) != 6 or any(type(v) is not int for v in values):
            raise ValueError("Invalid offsets")
        if any(values[i] for i in self.busy()):
            raise ValueError("Joint already active")
        self.groups.append(group(self.arm, self.goals, values))
        self.timeout = max(
            self.timeout,
            now - self.started + 4_000_000_000 + max(map(abs, values)) * 120_000_000,
        )
        self.state = "Moving"

    def tick(self, row, limits, now, request, permit):
        if self.reason:
            return
        powered = self.check(row, limits, now)
        pos = vector(row, "position_counts")
        if (
            self.started
            and (self.groups or self.drag is None)
            and now - self.started > self.timeout
        ):
            raise ValueError("Motion or settling timeout")
        if request and request["action"] == "add":
            if (
                not powered
                or not self.started
                or request["generation"] != self.generation
                or not permit()
            ):
                raise ValueError("Invalid overlap")
            for i, d in enumerate(request["delta"]):
                if d and (
                    request["goals"][i] != self.goals[i] or request["pose"][i] != pos[i]
                ):
                    raise ValueError("Additional joint changed")
            self.add_group(request["delta"], now)
            request = None
        if (
            request
            and request["action"] == "drag"
            and self.drag is None
            and self.started
            and not self.hold
        ):
            i = request["joint"]
            if (
                i in self.busy()
                or request["goals"][i] != self.goals[i]
                or request["pose"][i] != pos[i]
            ):
                raise ValueError("Drag joint changed")
            self.drag = i
            self.drag_capture = -1
        drag_step = None
        if self.drag is not None:
            drag_step = self.follow(row, now, request, permit)
            request = None
            if self.drag is not None:
                self.state = "Moving" if self.groups else "Dragging"
            elif not self.groups:
                return
        if self.hold is not None:
            if (
                pos != self.origin
                or any(vector(row, "moving"))
                or any(vector(row, "speed_raw"))
                or now - self.started > SETTLE_NS
            ):
                raise ValueError("Unconfirmed hold")
            if min(vector(row, "received_ns")) - self.hold >= QUIET:
                self.hold = None
            return
        if self.groups or self.drag is not None:
            if not permit():
                raise ValueError("Pilot link expired")
            if self.thermal_pause:
                return
            active = self.groups.copy()
            if drag_step:
                active.append(drag_step)
            for g in active:
                next_goals = advance(g, self.goals, pos)
                if next_goals == {i: self.goals[i] for i in g}:
                    if now - self.stalled.setdefault(tuple(g), now) > 400_000_000:
                        raise ValueError("Tracking stalled")
                    continue
                self.stalled.pop(tuple(g), None)
                for i, value in next_goals.items():
                    if value != self.goals[i]:
                        self.send(NAMES[i], value, row, permit, motion=True)
                        self.goals[i] = value
                        self.speeds[i] = 0
                        self.quiet = 0
                if next_goals == g and g is not drag_step:
                    self.groups.remove(g)
            if not self.groups and self.drag is not None:
                self.state = "Dragging"
            return
        if not powered:
            self.history.append(row)
        if request and self.quiet < 40:
            raise ValueError("Motion or thermal pause")
        if self.quiet < 40 or (
            not powered and now - self.history[0][NAMES[0]]["received_ns"] < 220_000_000
        ):
            self.state = "Settling" if self.started else "Checking"
            return
        if self.state not in ("Holding", "Passive"):
            self.generation = secrets.token_hex(16)
            self.ready_ms = time.time_ns() // 1_000_000
        self.state = "Holding" if powered else "Passive"
        if self.started:
            self.result = "Settled · measured Δ " + str(
                [v - b for v, b in zip(pos, self.origin)]
            )
            self.started = 0
        if not request:
            return
        if (
            request.get("generation") != self.generation
            or request.get("pose") != pos
            or request.get("goals") != vector(row, "goal_counts")
            or not permit()
        ):
            raise ValueError("Observation changed")
        if powered and request["action"] == "drag":
            self.drag = request["joint"]
            self.state = "Dragging"
            self.origin = pos
            self.started = now
            self.drag_capture = -1
            self.follow(row, now, request, permit)
            return
        self.generation = secrets.token_hex(16)
        self.started = now
        self.origin = pos
        self.quiet = 0
        if not powered and request["action"] == "engage":
            if self.drive != [80] * 6:
                raise ValueError("Unexpected engagement torque limits")
            origin = measured_origin(self.arm, list(self.history), now)
            self.hold = now
            self.goals = [origin[n] for n in NAMES]
            if self.goals != pos:
                raise ValueError("Pose changed before hold")
            self.state = "Engaging"
            for n, v in zip(NAMES, pos):
                self.send(n, v, row, permit)
        elif powered and request["action"] == "move":
            self.add_group(request["delta"], now)
        else:
            raise ValueError("Wrong drive state")
        self.result = "Accepted"

    def follow(self, row, now, request, permit):
        # Latest absolute target only. Never enqueue the untravelled portion.
        i = self.drag
        ms = time.time_ns() // 1_000_000
        expired = self.drag_capture >= 0 and ms - self.drag_capture >= DRAG_MS
        if not expired and request and request["action"] != "release":
            if (
                request["action"] != "drag"
                or request["generation"] != self.generation
                or type(i) is not int
                or not 0 <= i < len(NAMES)
                or request["joint"] != i
                or request["capture"] <= self.drag_capture
            ):
                raise ValueError("Invalid drag session")
            target = request["target"]
            low, high = travel(self.arm, self.goals)[i]
            if type(target) is not int or not low <= target - self.goals[i] <= high:
                raise ValueError("Outside drag bounds")
            self.drag_capture = request["capture"]
            self.target = target
        age = ms - self.drag_capture
        if (
            (request and request["action"] == "release")
            or not 0 <= age < DRAG_MS
            or not permit()
        ):
            self.stalled.pop((i,), None)
            self.drag = None
            if not self.groups:
                self.state = "Settling"
                self.generation = secrets.token_hex(16)
                self.started = now
                self.quiet = 0
                self.timeout = 4_000_000_000
            self.result = (
                "Released"
                if request and request["action"] == "release"
                else "Drag expired"
            )
            return
        if self.target == self.goals[i]:
            self.stalled.pop((i,), None)
            return
        return {i: self.target}

    def send(self, name, value, row, permit, motion=False):
        if (
            not permit()
            or clock() - min(v["received_ns"] for v in row.values()) > FRESH
        ):
            raise ValueError("Expired group")
        self.write(name, value, motion)


def camera_worker():
    """Encode off the serial interpreter so JPEG work cannot block feedback."""
    from picamera2 import Picamera2

    with Picamera2() as camera:
        camera.configure(
            camera.create_video_configuration(
                main={"size": (800, 600), "format": "BGR888"},
                controls={"FrameRate": 12, "ExposureValue": -1.0},
            )
        )
        camera.start()
        while True:
            request = camera.capture_request()
            try:
                stamp = request.get_metadata()["SensorTimestamp"]
                age = time.clock_gettime_ns(time.CLOCK_BOOTTIME) - stamp
                capture = (time.time_ns() - age) // 1_000_000
                image = request.make_image("main").rotate(180)
            finally:
                request.release()
            output = io.BytesIO()
            image.save(output, "JPEG", quality=68)
            print(capture, base64.b64encode(output.getvalue()).decode(), flush=True)


def camera_loop(shared):
    import subprocess

    with subprocess.Popen(
        [sys.executable, "-Bu", "-m", __spec__.name, "--camera"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
    ) as worker:
        for line in worker.stdout:
            stamp, jpeg = line.split()
            shared["frame"] = (int(stamp), jpeg.decode())


def input_loop(shared, stop):
    try:
        for line in sys.stdin:
            msg = json.loads(line)
            if msg["action"] == "stop":
                shared["halt"] = True
                continue
            if msg["action"] == "watch":
                shared["watch"] = msg["capture"]
            elif msg["action"] in ("drag", "release"):
                shared["drag"] = msg
            elif "request" not in shared:
                shared["request"] = msg
            else:
                break
    finally:
        stop.set()


def paired_sample(history, capture):
    """Nearest full sweep at exposure, never cross a control transition."""
    if not history:
        return None
    sample = min(history, key=lambda r: abs(r["ms"] - capture))
    newest = history[-1]
    if (
        abs(sample["ms"] - capture) > 25
        or sample["generation"] != newest["generation"]
        or sample["state"] != newest["state"]
        or sample["state"] in ("Holding", "Passive")
        and capture < sample["ready_ms"]
    ):
        return None
    return sample


def output_loop(shared):
    last_frame = None
    while True:
        time.sleep(0.004)
        frame = shared.get("frame")
        if not frame or frame[0] == last_frame:
            continue
        sample = paired_sample(shared["history"].copy(), frame[0])
        if sample is None:
            continue
        print(json.dumps(dict(sample, capture=frame[0], jpeg=frame[1])), flush=True)
        last_frame = frame[0]


def main():
    paths = list(Path("/dev/serial/by-id").glob("usb-1a86_USB_Single_Serial_*-if00"))
    if len(paths) != 1:
        raise RuntimeError("Expected one Waveshare adapter")
    device = str(paths[0])
    import subprocess

    if subprocess.run(["fuser", device], capture_output=True).returncode != 1:
        raise RuntimeError("Serial adapter busy")
    with so101_pi_read.open_adapter(device) as port:
        serve(port, camera_loop)


def serve(port, camera):
    shared = {"history": deque(maxlen=128)}
    stop = threading.Event()
    pilot = Pilot(lambda name, value, motion: write_goal(port, name, value, motion))
    for fn, args in [
        (camera, (shared,)),
        (input_loop, (shared, stop)),
        (output_loop, (shared,)),
    ]:
        threading.Thread(target=fn, args=args, daemon=True).start()

    # Camera import and configuration can stall the first serial sweep.
    # Start the watchdog window only after the camera is producing frames.
    deadline = clock() + 10_000_000_000
    while "frame" not in shared and clock() < deadline:
        if stop.wait(0.01):
            return

    def permit():
        now = time.time_ns() // 1_000_000
        return (
            not stop.is_set()
            and not shared.get("halt")
            and 0 <= now - shared.get("watch", 0) < 900
            and 0 <= now - shared.get("frame", (0,))[0] < 350
        )

    while not stop.is_set():
        limits = {}
        try:
            start = clock()
            row = measured(port, pilot.arm, clock, limits=limits)
            span = clock() - start
            ms = time.time_ns() // 1_000_000
            if shared.get("halt"):
                pilot.stop("Pilot stop")
            request = shared.pop("request", None)
            if request and request["action"] == "add":
                if (
                    request["generation"] != pilot.generation
                    or pilot.state not in ("Moving", "Dragging", "Settling")
                    or not 0 <= ms - request["capture"] < 750
                ):
                    request = None
            elif request and (
                not 0 <= ms - request["capture"] < 750
                or pilot.state not in ("Holding", "Passive")
                or request["capture"] < pilot.ready_ms
            ):
                raise ValueError("Stale or busy")
            drag = None if request else shared.pop("drag", None)
            if drag and not request and drag["generation"] == pilot.generation:
                if pilot.drag is not None:
                    request = drag
                elif (
                    pilot.state in ("Holding", "Moving", "Settling")
                    and drag["action"] == "drag"
                    and (
                        pilot.ready_ms <= drag["capture"]
                        and 0 <= ms - drag["capture"] < DRAG_MS
                    )
                ):
                    request = drag
                elif pilot.state == "Holding":
                    # Release overtook the first target, or the target expired in transit.
                    pilot.generation = secrets.token_hex(16)
                    pilot.ready_ms = ms
            pilot.tick(row, limits, clock(), request, permit)
            shared["history"].append(
                dict(
                    id=pilot.arm["arm_id"],
                    ms=ms - round(span / 2_000_000),
                    sweep_us=span // 1000,
                    bounds=travel(pilot.arm, vector(row, "goal_counts")),
                    remaining=pilot.remaining(),
                    drag_ms=DRAG_MS,
                    busy=pilot.busy(),
                    dragging=pilot.drag,
                    drive=pilot.drive,
                    row=[vector(row, k) for k in KEYS],
                    faults=list(map(bool, vector(row, "fault"))),
                    torque=vector(row, "torque"),
                    state=pilot.state,
                    generation=pilot.generation,
                    ready_ms=getattr(pilot, "ready_ms", 0),
                    result=pilot.reason or pilot.result,
                )
            )
        except Exception as exc:
            pilot.stop(exc)
            print("Stopped:", exc, file=sys.stderr, flush=True)
            shared["history"].clear()
            time.sleep(0.05)
            # After a fault, clear late reply bytes only for read-only monitoring.
            # The stop stays latched and no command is retried.
            if pilot.reason and port.in_waiting:
                port.reset_input_buffer()


if __name__ == "__main__":
    if sys.argv[1:] == ["--camera"]:
        camera_worker()
    else:
        main()
