"""Pure simulated supervisor. All times are monotonic milliseconds, angles in degrees."""

from collections import deque
from dataclasses import asdict, dataclass
from math import isfinite, sqrt

STEP = 2.0
TRAVEL = 4.0
RATE = 6.0
ACCEL = 30.0
ERROR = .5
TOL = .25
QUIET = 1.0
WINDOW = 200
MAX_AGE = 30
CLIENT = 250
DEADLINE = 2000
SUPPORTED = ("wrist_roll", "shoulder_lift", "elbow_flex")


@dataclass(frozen=True)
class Frame:
    arm_id: str
    session: str
    profile: str
    seq: int
    acquired_ms: float
    received_ms: int
    counts: tuple
    goals_deg: tuple
    powered: bool
    faults: tuple


@dataclass(frozen=True)
class Move:
    request_id: str
    index: int
    initial: tuple
    target: tuple
    start_ms: int
    duration_ms: float


def number(x):
    return type(x) in (float, int) and -1e10 < x < 1e10 and isfinite(x)


def six(values):
    return isinstance(values, tuple) and len(values) == 6


def distance(a, b):
    return max(abs(x - y) for x, y in zip(a, b, strict=True))


class Controller:
    def __init__(self, clock, session, profile, limits_deg):
        self.clock = clock
        self.session = session
        self.arm_id = profile["arm_id"]
        self.profile = profile["version"]
        self.joints = tuple(profile["saved"])
        self.center = profile["center_count"]
        self.zero = tuple(profile["assumptions"]["model_deg_at_center"])
        self.scale = tuple(v * 360 / profile["counts_per_turn"]
                           for v in profile["assumptions"]["positive_count_direction"])
        # The adapter supplies saved ∩ joint ∩ actuator. Further restrict the rehearsal.
        self.limits = tuple((max(-60., lo), min(60., hi)) for lo, hi in limits_deg)
        if (not six(self.limits) or not six(self.zero) or not six(self.scale)
                or any(not number(x) or not number(y) or x >= y for x, y in limits_deg)
                or any(x >= y for x, y in self.limits)):
            raise ValueError("Invalid six-joint limits")
        self.state = "locked"
        self.reason = self.feedback_error = self.result = self.hold = None
        self.frame = self.angles = self.speeds = self.origin = self.output = None
        self.move = self.brake = self.quiet_since = self.ticket = None
        self.used = set()
        self.history = deque()
        self.commands = deque()
        self.last_packet_ms = None
        self.last_tick = self.last_client = clock()
        self.accepted = self.runs = 0

    def _inside(self, angles):
        return all(lo <= x <= hi for x, (lo, hi) in zip(angles, self.limits, strict=True))

    def _validate(self, f, now):
        if not isinstance(f, Frame) or (f.arm_id, f.session, f.profile) != (
                self.arm_id, self.session, self.profile):
            return "identity"
        if (type(f.seq) is not int or f.seq < 0 or not number(f.acquired_ms)
                or not number(f.received_ms) or not 0 <= f.acquired_ms <= f.received_ms <= now
                or now - f.acquired_ms > MAX_AGE):
            return "timestamp"
        if self.frame and (f.seq <= self.frame.seq or f.acquired_ms <= self.frame.acquired_ms
                           or f.received_ms <= self.frame.received_ms):
            return "order"
        if not six(f.counts) or any(type(x) is not int or not 0 <= x < 4096 for x in f.counts):
            return "counts"
        if not six(f.goals_deg) or not all(map(number, f.goals_deg)):
            return "goals"
        if not six(f.faults) or any(flag is not False for flag in f.faults):
            return "drive"
        if f.powered is not True:
            return "power"
        angles = tuple(z + (c - self.center) * s for z, c, s in
                       zip(self.zero, f.counts, self.scale, strict=True))
        if not self._inside(angles) or not self._inside(f.goals_deg):
            return "range"
        if self.origin and distance(angles, self.origin) > TRAVEL:
            return "travel"
        if self.frame:
            elapsed = (f.acquired_ms - self.frame.acquired_ms) / 1000
            if distance(angles, self.angles) > RATE * elapsed + max(map(abs, self.scale)) + 1e-9:
                return "velocity"
        if self.output is not None:
            # Goals reflect the previous output at acquisition, not the latest ramp point.
            for t, goal in reversed(self.commands):
                if t <= f.acquired_ms:
                    if distance(f.goals_deg, goal) > .05:
                        return "unexpected_goal"
                    break
        allowed = ERROR if self.output is not None else TOL
        if distance(angles, f.goals_deg) > allowed:
            return "tracking" if self.output is not None else "stale_goal"
        while len(self.history) > 1 and f.acquired_ms - self.history[1][0] >= 100:
            self.history.popleft()
        if self.history and f.acquired_ms - self.history[0][0] >= 100:
            t, before = self.history[0]
            seconds = (f.acquired_ms - t) / 1000
            self.speeds = tuple((a - b) / seconds for a, b in zip(angles, before, strict=True))
            if max(map(abs, self.speeds)) > RATE + max(map(abs, self.scale)) / seconds:
                return "velocity"
        self.frame, self.angles = f, angles
        self.history.append((f.acquired_ms, angles))
        return None

    def _latch(self, reason, credible=False):
        if self.state != "latched":
            self.reason = reason
            if self.move:
                self.result = {"request_id": self.move.request_id, "outcome": "cancelled"}
                if credible and self.state == "moving":
                    m = self.move
                    u = min(1., (self.last_tick - m.start_ms) / m.duration_ms)
                    v = (m.target[m.index] - m.initial[m.index]) * 6000 * u * (1-u) / m.duration_ms
                    self.brake = (self.last_tick, self.output, m.index, v)
            self.ticket = self.move = self.quiet_since = None
            self.state = "latched"
            self.hold = "stopping" if credible and self.output else "unknown"
        if not credible:
            self.brake = self.output = self.quiet_since = None
            self.hold = "unknown"
            self.commands.clear()

    def _watch(self, now):
        if not self.frame or now - self.frame.acquired_ms > MAX_AGE:
            if self.state != "locked":
                self._latch("feedback_timeout")
                if self.last_packet_ms is None or now - self.last_packet_ms > MAX_AGE:
                    self.feedback_error = "feedback_timeout"
            self.speeds = self.quiet_since = self.ticket = None
            self.history.clear()
        elif self.move:
            if now - self.last_client >= CLIENT:
                self._latch("client_timeout", True)
            elif now - self.move.start_ms >= DEADLINE:
                self._latch("deadline", True)

    def _trajectory(self, now):
        if self.brake:
            start, initial, i, v = self.brake
            dt = min((now - start) / 1000, abs(v) / ACCEL)
            goal = list(initial)
            goal[i] += v * dt - (1 if v > 0 else -1) * ACCEL * dt**2 / 2
            self.output = tuple(goal)
            if dt >= abs(v) / ACCEL:
                self.brake = None
        elif self.move:
            m = self.move
            u = min(1., (now - m.start_ms) / m.duration_ms)
            self.output = tuple(x + (y-x)*u*u*(3-2*u)
                                for x, y in zip(m.initial, m.target, strict=True))
            if u == 1:
                self.state = "settling"

    def _settle(self, now):
        goal = self.output or self.frame.goals_deg
        quiet = (self.speeds and max(map(abs, self.speeds)) <= QUIET
                 and distance(self.angles, goal) <= TOL and not self.brake
                 and self.state != "moving")
        if not quiet:
            self.quiet_since = None
            if self.state == "ready":
                self._latch("idle_motion")
            if self.hold == "measured":
                self.hold = "stopping"
            return
        if self.quiet_since is None:
            self.quiet_since = self.frame.acquired_ms
        if self.frame.acquired_ms - self.quiet_since < WINDOW:
            return
        if self.state == "settling":
            self.result = {"request_id": self.move.request_id, "outcome": "completed",
                           "completed_ms": now}
            self.move = self.ticket = None
            self.state = "ready"
        elif self.hold == "stopping":
            self.hold = "measured"

    def tick(self, frame=None):
        """The only output to the simulated drives. None means no update."""
        now = self.clock()
        if now < self.last_tick:
            raise ValueError("Clock moved backwards")
        self._watch(now)
        if frame is not None:
            self.last_packet_ms = now
            self.feedback_error = self._validate(frame, now)
            if self.feedback_error:
                self._latch(self.feedback_error)
                self.history.clear()
                self.speeds = None
                return None
        self._trajectory(now)
        self.last_tick = now
        if frame is not None:
            self._settle(now)
        if self.output is not None:
            self.commands.append((now, self.output))
            while self.commands[0][0] < now - MAX_AGE:
                self.commands.popleft()
        return self.output

    def authorize(self):
        """Simulation operator only. No corresponding client operation."""
        self._watch(self.clock())
        if (self.state not in ("locked", "latched") or not self.frame or self.quiet_since is None
                or self.frame.acquired_ms - self.quiet_since < WINDOW
                or distance(self.frame.goals_deg, self.angles) > TOL):
            return False
        self.origin, self.output = self.angles, self.frame.goals_deg
        self.reason = self.hold = self.ticket = self.result = None
        self.state = "ready"
        self.runs += 1
        return True

    def _observe(self, now):
        fresh = self.frame and now - self.frame.acquired_ms <= MAX_AGE and self.history
        if fresh and self.state == "ready":
            self.ticket = (self.frame.seq, self.frame.acquired_ms, self.angles)
        return {"state": self.state, "session": self.session, "time_ms": now,
                "reason": self.reason, "feedback_error": self.feedback_error,
                "hold": self.hold, "result": self.result,
                "active": self.move.request_id if self.move else None,
                "frame": asdict(self.frame) if fresh else None,
                "angles_deg": self.angles if fresh else None,
                "speeds_deg_s": self.speeds if fresh else None}

    def command(self, request):
        now = self.clock()
        self._watch(now)
        if request == {"op": "observe"}:
            self.last_client = now
            return {"ok": True, **self._observe(now)}
        if request == {"op": "stop"}:
            self._latch("stop", self.output is not None)
            return {"ok": True, **self._observe(now)}
        if (not isinstance(request, dict) or request.get("op") != "request_step"
                or request.keys() != {"op", "session", "seq", "request_id", "joint", "delta_deg"}):
            return {"ok": False, "error": "schema"}
        key, joint, delta = request["request_id"], request["joint"], request["delta_deg"]
        if not isinstance(key, str) or not key.strip() or len(key) > 64 or key in self.used:
            return {"ok": False, "error": "request_id"}
        if request["session"] != self.session:
            return {"ok": False, "error": "session"}
        if self.state != "ready":
            return {"ok": False, "error": self.state}
        if (not self.ticket or type(request["seq"]) is not int or request["seq"] != self.ticket[0]
                or now - self.ticket[1] > MAX_AGE or self.ticket[2] != self.angles):
            return {"ok": False, "error": "observation"}
        if joint not in SUPPORTED or not number(delta) or not 0 < abs(delta) <= STEP:
            return {"ok": False, "error": "step"}
        i = self.joints.index(joint)
        target = list(self.output)
        target[i] = self.angles[i] + delta
        if not self._inside(target) or distance(target, self.origin) > TRAVEL:
            return {"ok": False, "error": "limit"}
        d = abs(target[i] - self.output[i])
        duration = max(.25, 1.5*d/RATE, sqrt(6*d/ACCEL))
        self.move = Move(key, i, self.output, tuple(target), now, 1000*duration)
        self.used.add(key)
        self.accepted += 1
        self.state, self.last_client = "moving", now
        self.ticket = self.quiet_since = self.result = None
        return {"ok": True, "accepted": key, "target_deg": target[i]}
