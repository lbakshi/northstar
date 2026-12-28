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

from . import so101, so101_limits, so101_pi_read, so101_scan
from .so101_hold import FRESH, QUIET, SETTLE_NS, measured_origin
from .so101_pulse import LEAD
from .so101_return import measured
from .so101_temperature import TemperatureGate
from .so101_wrist_trial import _packet, _write_ack, VIEW_JOINTS

NAMES = so101.JOINTS
KEYS = ("position_counts", "goal_counts", "load_raw", "temperature_c", "current_raw")
ROLL_ACCEL = 10  # STS register 41, nominally 87.9 degrees/s²
clock = time.monotonic_ns
DRAG_MS = 350
BRAKE_NS = 400_000_000  # Shortest powered-stop window
BRAKE_CAP_NS = 2_000_000_000  # Longest, for slow deceleration settings
CREEP = 20  # steps/s, about 1.8°/s: no longer travelling
REBRAKES = 3  # Re-target an unsettled brake to its measured position
RECOVER_DELAY_NS = 1_000_000_000
RECOVER_WINDOW_NS = 60_000_000_000
RECOVERIES = 3  # Automatic recoveries per window before asking the operator


def brake_window(v):
    """Settle window from measured speed and the joint's acceleration register.

    STS register 41 is in 100 steps/s² units. Wrist roll runs at 10, so a fast
    roll needs longer than the other joints to stop on a powered hold.
    """
    accel = v["acceleration"] * 100
    if not accel:
        return BRAKE_NS
    stopping = abs(v["speed_raw"]) / accel * 1e9
    return min(BRAKE_CAP_NS, max(BRAKE_NS, int(1.5 * stopping) + 250_000_000))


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


def write_goal(port, name, value, motion):
    if not motion:
        return _packet(port, 42, value, name)
    joint = VIEW_JOINTS[name]
    if not joint["range_min"] + 5 <= value <= joint["range_max"] - 5:
        raise ValueError("Invalid teleop goal")
    if motion == "scan":
        if name != NAMES[0]:
            raise ValueError("Scan is pan only")
        _write_ack(port, joint["id"], 42,
                   value.to_bytes(2, "little") + bytes(2) + so101_scan.RATE.to_bytes(2, "little"))
        return
    if motion is not True:
        raise ValueError("Unknown motion type")
    # Atomic STS position, time and running speed. Phase bit 3 checked
    # in every sweep. Only the roll joint changes acceleration.
    if name == "wrist_roll":
        _write_ack(
            port,
            joint["id"],
            41,
            bytes([ROLL_ACCEL]) + value.to_bytes(2, "little") + bytes(4),
        )
        return
    _write_ack(port, joint["id"], 42, value.to_bytes(2, "little") + bytes(4))


def vector(row, key):
    return [row[n][key] for n in NAMES]


class LiftDiagnostics:
    """Read-only J2/J3 measurements from the existing serial sweep."""

    def __init__(self):
        self.active = set()
        self.peak = {}
        self.samples = {}

    def sample(self, row, tracking):
        result = {}
        for i in (1, 2):
            v = row[NAMES[i]]
            if i in tracking:
                if i not in self.active:
                    self.samples[i] = self.peak[i] = 0
                self.samples[i] += 1
                self.peak[i] = max(self.peak[i], v["load_raw"] & 1023)
            result[NAMES[i]] = dict(
                tracking=i in tracking,
                samples=self.samples.get(i, 0),
                peak_duty_raw=self.peak.get(i),
                limit_raw=v["torque_limit_raw"],
                maximum_raw=v.get("maximum_raw"),
                acceleration=v["acceleration"],
                deadband=v.get("deadband"),
                speed_raw=v["speed_raw"],
                voltage_dv=v["voltage_decivolts"],
            )
        self.active = set(tracking)
        return result


class Pilot:
    def __init__(self, write):
        self.arm = so101.reference()
        self.write = write
        self.thermal = TemperatureGate()
        self.history = deque(maxlen=100)
        self.goals = self.drive = self.previous = self.hold = None
        self.groups = []
        self.tracking = {}
        self.lift_hold = None
        self.braking = {}
        self.timeout = 4_000_000_000
        self.reason = ""
        self.result = "Observing"
        self.state = "Checking"
        self.quiet = self.started = 0
        self.quiet_since = None
        self.generation = secrets.token_hex(16)
        self.drag = None
        self.scan = None
        self.move_start = self.first_change = self.last_change = None
        self.stopped_ns = None
        self.recoveries = deque()
        self.recovering = False
        self.events = deque(maxlen=8)
        self.event_id = 0
        self.hold_ticket = None
        self.hold_probe = None
        self.hold_attempted = False

    def note(self, text, tone="repair"):
        """Record a self-correction for the operator's display."""
        self.event_id += 1
        self.events.append(
            dict(id=self.event_id, ms=time.time_ns() // 1_000_000, tone=tone, text=text)
        )

    def freeze(self, row, axes):
        # Cancel outstanding goals only on known powered motors. No retries,
        # torque changes or use of unvalidated positions after a bus error.
        for i in list(axes):
            if i not in self.tracking:
                continue
            n = NAMES[i]
            v = row[n]
            pos = v["position_counts"]
            if (
                v["goal_counts"] != self.goals[i]
                or v["torque"] != 1
                or v["fault"]
                or not 0 <= clock() - v["received_ns"] <= FRESH
            ):
                raise ValueError("Cannot confirm powered stop")
            target = pos
            # A stationary loaded lift axis already had a verified support goal.
            # Replacing it by its encoder reading lets gravity lower the arm.
            if self.lift_hold is not None and self.lift_hold[2] == i:
                start, goal, _ = self.lift_hold
                if vector(row, "position_counts") == start and not any(vector(row, "speed_raw")):
                    target = goal
                self.lift_hold = None
            if target != self.goals[i]:
                self.write(n, target, False)
                self.goals[i] = target
                self.braking[i] = (clock(), brake_window(v), 0)
            del self.tracking[i]

    def cancel_scan(self, row, limits):
        """Cancel only a known pan goal, even if another axis failed its check."""
        if 0 not in self.tracking:
            return
        scan = self.scan
        name = NAMES[0]
        v = row[name]
        scan.hold_unconfirmed = True
        limits[name].check_electrical(v)
        if (not so101_scan.supported(v) or v["torque"] != 1
                or v["torque_limit_raw"] != self.drive[0] or v["goal_time_raw"]
                or v["current_raw"] >= 100 or not 105 <= v["voltage_decivolts"] <= 130
                or v["temperature_c"] >= limits[name].shutdown_c
                or not 0 <= clock() - v["received_ns"] <= FRESH
                or so101.inspect_joint(self.arm, name, dict(v, torque=0, moving=0, speed_raw=0))
                or v["goal_counts"] not in (self.goals[0], scan.pending)):
            raise ValueError("Pan hold unconfirmed · check independent stop")
        # A missing ACK means either the prior goal or the attempted one
        # may be installed. Reconcile only from a new, verified sweep.
        if scan.pending is not None and v["goal_counts"] == scan.pending:
            self.goals[0] = scan.pending
            if v["speed_setting_raw"] == so101_scan.RATE:
                self.speeds[0] = so101_scan.RATE
        scan.pending = None
        # A failed cancellation write must never be sent a second time.
        del self.tracking[0]
        pos = v["position_counts"]
        if pos != self.goals[0]:
            self.write(name, pos, "scan")
            self.goals[0] = pos
            self.speeds[0] = so101_scan.RATE
        self.braking[0] = (clock(), brake_window(v), 0)
        scan.hold_unconfirmed = False

    def stop(self, reason):
        self.hold_ticket = self.hold_probe = None
        self.groups.clear()
        self.drag = None
        self.state = "Stopped"
        if not self.reason:
            self.stopped_ns = clock()
            self.note(
                "Stop request received · verify hold before resuming"
                if reason == "Pilot stop"
                else f"Stopped: {reason}",
                "stop",
            )
        self.reason = self.reason or str(reason)
        self.generation = ""

    def recover(self, row, now, operator_stop):
        """Self-repair after an automatic stop. Commands nothing.

        Only when no cancellation is pending, the operator has not stopped the
        pilot and no servo reports a fault. The ordinary resume re-verifies the
        hold; a persisting cause stops again. After RECOVERIES attempts within
        RECOVER_WINDOW_NS the stop waits for the operator.
        """
        if (
            not self.reason
            or self.scan is not None
            or self.tracking
            or operator_stop
            or self.hold_attempted
            or str(self.reason).startswith("Needs operator")
            or self.hold_candidate(row) is not None
            or self.stopped_ns is None
            or now - self.stopped_ns < RECOVER_DELAY_NS
            or any(v["fault"] for v in row.values())
        ):
            return False
        while self.recoveries and now - self.recoveries[0] > RECOVER_WINDOW_NS:
            self.recoveries.popleft()
        if len(self.recoveries) >= RECOVERIES:
            if not self.reason.startswith("Needs operator"):
                self.reason = "Needs operator · repeated stops · " + self.reason
                self.note(
                    f"Stopped {RECOVERIES} times in {RECOVER_WINDOW_NS // 1_000_000_000} s."
                    " Self-repair paused · press Resume after checking the arm",
                    "operator",
                )
            return False
        cause = self.reason
        self.recoveries.append(now)
        self.resume()
        self.result = "Self-recovering from: " + cause + " · verifying hold"
        self.recovering = True
        self.note(
            f"Self-recovering ({len(self.recoveries)}/{RECOVERIES}) from: {cause}"
            " · verifying hold, nothing moves"
        )
        return True

    def resume(self):
        """Operator re-admission after a latched stop. Commands nothing.

        Continuity is re-proven from fresh sweeps: the same goals and drive
        settings, positions within tolerance and 40 quiet sweeps before any
        command is accepted. Any mismatch latches the stop again.
        """
        if not self.reason or self.tracking or self.scan and self.scan.hold_unconfirmed:
            raise ValueError("Nothing to resume")
        self.reason = ""
        self.scan = None
        self.stopped_ns = None
        self.groups.clear()
        self.drag = None
        self.braking.clear()
        self.lift_hold = None
        self.hold_ticket = self.hold_probe = None
        self.previous = self.hold = self.move_start = None
        self.started = self.quiet = 0
        self.state = "Checking"
        self.result = "Resumed · verifying hold"
        self.generation = secrets.token_hex(16)

    def hold_candidate(self, row):
        """Select the stopped joint from controller feedback, never browser input."""
        for name in NAMES:
            if str(self.reason).endswith(f"{name} feedback or setup outside bench profile"):
                v = row[name]
                if abs(v["position_counts"] - v["goal_counts"]) > LEAD[name] + 2:
                    return name
        return None

    def probe_hold(self, row, limits, now):
        """Read-only verification on a separate checker, never on the active pilot."""
        name = self.hold_candidate(row)
        if (name is None
                or self.hold_attempted or self.tracking or self.braking
                or getattr(self, "scan", None) or self.goals is None):
            self.hold_ticket = self.hold_probe = None
            return
        if self.hold_probe is None:
            probe = self.hold_probe = Pilot(None)
            probe.goals, probe.drive = self.goals.copy(), self.drive.copy()
            probe.speeds, probe.accels = self.speeds.copy(), self.accels.copy()
            probe.thermal = self.thermal
        probe = self.hold_probe
        try:
            probe.check(row, limits, now, probe_joint=name)
        except (ValueError, RuntimeError):
            self.hold_ticket = self.hold_probe = None
            return
        pos = row[name]["position_counts"]
        gap = abs(pos - row[name]["goal_counts"])
        tolerance = LEAD[name] + 2
        joint = self.arm["joints"][name]
        if (gap > 2 * tolerance or probe.thermal_pause
                or not joint["range_min"] + 5 <= pos <= joint["range_max"] - 5
                or probe.quiet < 40 or now - probe.quiet_since < QUIET):
            self.hold_ticket = None
        elif not self.hold_ticket:
            self.hold_ticket = secrets.token_hex(16)

    def match_hold(self, row, ticket, name, permit):
        """Consume one local request. Never retry a write, even on a lost ACK."""
        if (not ticket or ticket != self.hold_ticket or not name
                or name != self.hold_candidate(row)
                or self.hold_probe is None or self.hold_probe.previous is not row
                or not 0 <= clock() - min(vector(row, "received_ns")) <= FRESH
                or not permit()):
            return
        self.hold_ticket = self.hold_probe = None
        self.hold_attempted = True
        pos = row[name]["position_counts"]
        self.reason = f"{name} hold unconfirmed · inspect before resuming"
        self.write(name, pos, False)
        self.goals[NAMES.index(name)] = pos
        self.reason = f"{name} target updated · verify readback then Resume"
        self.note(self.reason)

    def check(self, row, limits, now, *, probe_joint=None):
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
            self.accels = vector(row, "acceleration")
            if any(
                a != 1 and not (i == 4 and a == ROLL_ACCEL)
                for i, a in enumerate(self.accels)
            ):
                raise ValueError("Unexpected acceleration")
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
                or v["acceleration"] != self.accels[i]
                or not (v["phase_raw"] & 8)
                # Scan verifies its own speed readback inside the guarded
                # control step so a mismatch can cancel the powered goal.
                or (v["speed_setting_raw"] != self.speeds[i] and not (i == 0 and self.scan))
                or not 80 <= drive[i] <= (80, 140, 150, 80, 80, 80)[i]
                or not 105 <= v["voltage_decivolts"] <= 130
                or v["current_raw"] >= 100
                or v["moving"] not in (0, 1)
                or not 0 <= now - v["received_ns"] <= FRESH
                or powered
                and i not in self.tracking
                and i not in self.braking
                and n != probe_joint
                and abs(v["position_counts"] - goals[i]) > LEAD[n] + 2
            ):
                raise ValueError(f"{n} feedback or setup outside bench profile")
            if i in self.braking:
                if (
                    not v["moving"]
                    and not v["speed_raw"]
                    and abs(v["position_counts"] - goals[i]) <= LEAD[n]
                ):
                    del self.braking[i]
                elif now - self.braking[i][0] > self.braking[i][1]:
                    gap = abs(v["position_counts"] - goals[i])
                    attempts = self.braking[i][2]
                    if gap <= LEAD[n] + 2 and abs(v["speed_raw"]) <= CREEP:
                        # Stopped inside the hold tolerance. A loaded joint can
                        # keep its moving flag while holding a few counts off.
                        # From here the ordinary hold check applies each sweep.
                        del self.braking[i]
                        steady = False
                        if gap > LEAD[n]:
                            self.note(f"{n} holding {gap} counts off under load · accepted as stopped")
                    elif attempts < REBRAKES and v["torque"] == 1 and not v["fault"]:
                        # Self-repair: hold where the joint actually is now
                        # (overshoot, load or slow deceleration) and wait again.
                        self.write(n, v["position_counts"], False)
                        self.goals[i] = v["position_counts"]
                        self.braking[i] = (now, brake_window(v), attempts + 1)
                        self.note(
                            f"Re-braking {n} at its measured position · {gap} counts off,"
                            f" speed {v['speed_raw']} · attempt {attempts + 1}/{REBRAKES}"
                        )
                        if self.started:
                            # The re-brake window extends the settling budget.
                            self.timeout = max(
                                self.timeout,
                                now - self.started + self.braking[i][1] + 4_000_000_000,
                            )
                        steady = False
                    else:
                        raise ValueError(
                            f"Powered stop did not settle after {attempts} re-brakes"
                            f" · {n} {gap} counts off,"
                            f" speed {v['speed_raw']}, moving {v['moving']}"
                        )
                else:
                    steady = False
            if self.previous:
                old = self.previous[n]
                change = abs(v["position_counts"] - old["position_counts"])
                if not 0 < v["received_ns"] - old["received_ns"] <= FRESH:
                    raise ValueError(f"{n} feedback discontinuity")
                if change and self.move_start is not None and i in self.measured_axes:
                    self.first_change = self.first_change or now
                    self.last_change = now
                steady &= not (change or v["moving"] or v["speed_raw"])
        # During travel the encoder should be moving. Only admission and
        # settling need quiet sweeps. Thermal pauses inhibit further travel.
        self.thermal_pause = pending
        if self.lift_hold is not None:
            if vector(row, "position_counts") != self.lift_hold[0] or any(vector(row, "speed_raw")):
                self.lift_hold = None
        self.previous = row
        if not self.quiet or not steady or pending:
            self.quiet_since = now
        self.quiet = self.quiet + 1 if steady and not pending else 0
        return powered

    def busy(self):
        if self.scan and (not self.reason or self.scan.hold_unconfirmed):
            return [0]
        return sorted(
            set(self.braking)
            | {i for g in self.groups for i in g}
            | ({self.drag} if self.drag is not None else set())
        )

    def remaining(self):
        if self.scan and not self.reason:
            return self.scan.distance(vector(self.previous, "position_counts"))
        return max(
            (
                abs(end - self.previous[NAMES[i]]["position_counts"])
                for g in self.groups
                for i, end in g.items()
            ),
            default=0,
        )

    def add_group(self, values, now):
        if len(values) != 6 or any(type(v) is not int for v in values):
            raise ValueError("Invalid offsets")
        if any(values[i] for i in self.busy()):
            raise ValueError("Joint already active")
        targets = group(self.arm, self.goals, values)
        self.groups.append(targets)
        if self.move_start is None:
            self.move_start = now
            self.first_change = self.last_change = None
            self.measured_axes = set()
        self.measured_axes.update(targets)
        self.timeout = max(
            self.timeout,
            now - self.started + 4_000_000_000 + max(map(abs, values)) * 120_000_000,
        )
        self.state = "Moving"

    def tick(self, row, limits, now, request, permit):
        if self.reason:
            # Stopped scans are read-only. Keep reporting pan busy until
            # fresh feedback actually confirms the cancellation target.
            if self.scan and 0 in self.braking and not self.scan.hold_unconfirmed:
                v = row[NAMES[0]]
                if (v["torque"] == 1 and v["goal_counts"] == self.goals[0]
                        and v["speed_setting_raw"] == self.speeds[0]
                        and abs(v["position_counts"] - self.goals[0]) <= so101_scan.TOLERANCE
                        and 0 <= now - v["received_ns"] <= FRESH
                        and v["received_ns"] - self.braking[0][0] >= QUIET
                        and not so101.inspect_joint(self.arm, NAMES[0], dict(v, torque=0))):
                    del self.braking[0]
            return
        try:
            powered = self.check(row, limits, now)
        except Exception:
            if self.scan:
                self.cancel_scan(row, limits)
            raise
        try:
            self.control(row, now, request, permit, powered)
        except Exception:
            if self.scan:
                if self.scan.pending is None:
                    self.cancel_scan(row, limits)
                raise
            self.freeze(
                row,
                [
                    i
                    for i in self.tracking
                    if row[NAMES[i]]["goal_counts"] == self.goals[i]
                ],
            )
            raise

    def control(self, row, now, request, permit, powered):
        pos = vector(row, "position_counts")
        if self.scan:
            if request or not powered or self.thermal_pause or not permit():
                raise ValueError("Scan interrupted by command, heat or lost link")
            if now - self.started > 8_000_000_000:
                raise ValueError("Scan timeout")
            value = self.scan.advance(row[NAMES[0]], pos, self.goals[0], now)
            if value is not None:
                if value != self.goals[0]:
                    self.write_scan(value, row, permit)
                return
            # Keep watching speed, permit and the other five joints until
            # the ordinary all-axis quiet window confirms the final hold.
            self.state = "Settling"
        if self.thermal_pause and self.hold is None:
            # Cancel rather than resume an old operator target. Keep sampling
            # the shared temperature gate so a sustained alarm still latches.
            if self.started or request:
                self.freeze(row, list(self.tracking))
                self.groups.clear()
                self.drag = None
                self.started = 0
                self.move_start = None
                self.generation = secrets.token_hex(16)
                self.result = (
                    "Motion cancelled · thermal pause · "
                    + str(vector(row, "temperature_c"))
                    + " °C"
                )
                self.note(self.result + " · resumes when temperatures settle")
            self.state = "Checking"
            return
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
            active = self.groups.copy()
            if drag_step:
                active.append(drag_step)
            for g in active:
                for i, value in g.items():
                    if value == self.goals[i]:
                        continue
                    if i in (1, 2):
                        self.lift_hold = None
                        # Only an isolated lift extending an existing support bias.
                        if (not self.tracking and not self.braking and self.drag is None
                                and len(active) == len(g) == 1
                                and value < self.goals[i] < pos[i]
                                and pos[i] - self.goals[i] <= LEAD[NAMES[i]]
                                and not any(vector(row, "speed_raw"))):
                            self.lift_hold = (pos.copy(), self.goals[i], i)
                    elif self.lift_hold is not None:
                        self.lift_hold = None
                    self.send(NAMES[i], value, row, permit, motion=True)
                    self.goals[i] = value
                    self.speeds[i] = 0
                    if i == 4:
                        self.accels[i] = ROLL_ACCEL
                    self.tracking[i] = (abs(value - pos[i]), now)
                    self.quiet = 0
            for i, (best, stamp) in list(self.tracking.items()):
                gap = abs(self.goals[i] - pos[i])
                if stamp == now:
                    continue
                if (
                    gap <= LEAD[NAMES[i]]
                    and not row[NAMES[i]]["moving"]
                    and not row[NAMES[i]]["speed_raw"]
                ):
                    del self.tracking[i]
                    if i in (1, 2):
                        self.lift_hold = None
                elif gap < best:
                    self.tracking[i] = (gap, now)
                elif now - stamp > 400_000_000:
                    raise ValueError("Tracking stalled")
            self.groups = [g for g in self.groups if any(i in self.tracking for i in g)]
            if not self.groups:
                self.state = "Dragging" if self.drag is not None else "Settling"
            return
        if not powered:
            self.history.append(row)
        # Keep startup and thermal re-admission conservative. For normal
        # travel, use the shared 200 ms hold window across all six encoders.
        settled = self.quiet >= 40
        if powered and (self.started or self.state == "Holding"):
            settled = (
                self.quiet > 0
                and min(vector(row, "received_ns")) - self.quiet_since >= QUIET
            )
        if request and not settled:
            raise ValueError("Motion or thermal pause")
        if not settled or (
            not powered and now - self.history[0][NAMES[0]]["received_ns"] < 220_000_000
        ):
            self.state = "Settling" if self.started else "Checking"
            return
        if self.state not in ("Holding", "Passive"):
            self.generation = secrets.token_hex(16)
            self.ready_ms = time.time_ns() // 1_000_000
        self.state = "Holding" if powered else "Passive"
        self.hold_attempted = False
        if self.recovering:
            self.recovering = False
            self.note("Hold re-verified · pilot ready", "ok")
        if self.started:
            if self.scan:
                self.tracking.pop(0, None)
                self.scan = None
            self.result = "Settled · measured Δ " + str(
                [v - b for v, b in zip(pos, self.origin)]
            )
            if self.move_start is not None:
                if self.first_change is not None:
                    first, last, total = [
                        round((stamp - self.move_start) / 1e6)
                        for stamp in (self.first_change, self.last_change, now)
                    ]
                    self.result += (
                        f" · Pi first {first} ms · last {last} ms · hold {total} ms"
                    )
                else:
                    self.result += " · No measured change"
                self.move_start = None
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
        elif powered and request["action"] == "scan":
            if (self.state != "Holding" or self.busy() or self.tracking
                    or type(request.get("capture")) is not int
                    or request["capture"] < self.ready_ms
                    or not 0 <= time.time_ns() // 1_000_000 - request["capture"] < 350):
                raise ValueError("Scan requires a fresh paired hold")
            self.scan = so101_scan.Scan(request, pos, self.goals, travel(self.arm, self.goals),
                                        row[NAMES[0]], now)
            self.timeout = 8_000_000_000
            self.move_start = now
            self.measured_axes = {0}
            self.first_change = self.last_change = None
            self.state = "Moving"
            # Install the limit at the measured start. Verify the readback
            # on a new sweep before issuing even one count of travel.
            self.write_scan(pos[0], row, permit)
        elif powered and request["action"] == "move":
            self.add_group(request["delta"], now)
        else:
            raise ValueError("Wrong drive state")
        self.result = "Accepted"

    def write_scan(self, value, row, permit):
        self.tracking[0] = (self.scan.distance(self.origin), self.scan.written)
        self.send(NAMES[0], value, row, permit, motion="scan")
        self.scan.pending = None
        self.goals[0] = value
        self.speeds[0] = so101_scan.RATE
        self.scan.written = clock()
        self.quiet = 0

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
            self.freeze(row, [i])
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
            return
        return {i: self.target}

    def send(self, name, value, row, permit, motion=False):
        if (
            not permit()
            or clock() - min(v["received_ns"] for v in row.values()) > FRESH
        ):
            raise ValueError("Expired group")
        if motion == "scan":
            self.scan.pending = value
        self.write(name, value, motion)


def camera_worker():
    """Encode off the serial interpreter so JPEG work cannot block feedback."""
    from picamera2 import Picamera2

    with Picamera2() as camera:
        camera.configure(
            camera.create_video_configuration(
                main={"size": (800, 600), "format": "BGR888"},
                controls={"FrameRate": 24, "ExposureValue": -1.0},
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
            shared["new_frame"].set()


def input_loop(shared, stop):
    try:
        for line in sys.stdin:
            msg = json.loads(line)
            if msg["action"] == "stop":
                shared["halt"] = True
                continue
            if msg["action"] == "match_hold":
                shared["match_hold"] = msg
                continue
            if msg["action"] == "resume":
                shared["resume"] = True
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
        shared["new_frame"].wait()
        shared["new_frame"].clear()
        frame = shared.get("frame")
        if not frame or frame[0] == last_frame:
            continue
        sample = paired_sample(shared["history"].copy(), frame[0])
        if sample is None:
            continue
        if sample["state"] == "Holding":
            shared["paired"].append((frame[0], sample["generation"], sample["row"][:2]))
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
    shared = {"history": deque(maxlen=128), "new_frame": threading.Event(),
              "paired": deque(maxlen=24)}
    stop = threading.Event()
    diagnostics = LiftDiagnostics()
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
            and 0 <= now - shared.get("watch", 0) < (500 if pilot.scan else 900)
            and 0 <= now - shared.get("frame", (0,))[0] < 350
        )

    while not stop.is_set() or pilot.tracking:
        limits = {}
        try:
            start = clock()
            row = measured(port, pilot.arm, clock, limits=limits)
            span = clock() - start
            lift = diagnostics.sample(row, pilot.tracking)
            ms = time.time_ns() // 1_000_000
            if pilot.recover(row, clock(), shared.get("halt") or stop.is_set()):
                print("Self-recovering:", pilot.result, file=sys.stderr, flush=True)
            if shared.pop("resume", None):
                # Only an idle latched stop. Never while a cancellation is pending.
                if pilot.reason and not pilot.tracking and not stop.is_set():
                    shared.pop("halt", None)
                    shared.pop("request", None)
                    shared.pop("drag", None)
                    pilot.resume()
                    pilot.recovering = True
            if (shared.get("halt") or stop.is_set() or pilot.reason) and pilot.tracking:
                # Check the new sweep independently after a read failure.
                pilot.previous = None
                if pilot.scan:
                    pilot.cancel_scan(row, limits)
                else:
                    pilot.check(row, limits, clock())
                    pilot.freeze(row, list(pilot.tracking))
            if shared.get("halt") or stop.is_set():
                pilot.stop("Pilot stop")
            request = shared.pop("request", None)
            if request and request["action"] == "scan" and (
                request["capture"], request["generation"], [request["pose"], request["goals"]]
            ) not in shared["paired"].copy():
                raise ValueError("No paired scan observation")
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
            match = shared.pop("match_hold", None)
            if pilot.reason and not shared.get("halt") and not stop.is_set():
                pilot.probe_hold(row, limits, clock())
                if match and 0 <= ms - match["capture"] < 750:
                    pilot.match_hold(row, match["ticket"], match["joint"], lambda: (
                        not stop.is_set() and not shared.get("halt")
                        and 0 <= ms - shared.get("frame", (0,))[0] < 350
                    ))
            shared["history"].append(
                dict(
                    id=pilot.arm["arm_id"],
                    ms=ms - round(span / 2_000_000),
                    sweep_us=span // 1000,
                    bounds=travel(pilot.arm, vector(row, "goal_counts")),
                    remaining=pilot.remaining(),
                    slow_scan=(dict(version=1, limit_counts=so101_scan.LIMIT,
                                    active=pilot.scan is not None and not pilot.reason)
                               if so101_scan.supported(row[NAMES[0]]) else None),
                    drag_ms=DRAG_MS,
                    busy=pilot.busy(),
                    dragging=pilot.drag,
                    drive=pilot.drive,
                    lift_diagnostics=lift,
                    row=[vector(row, k) for k in KEYS],
                    faults=list(map(bool, vector(row, "fault"))),
                    torque=vector(row, "torque"),
                    state=pilot.state,
                    generation=pilot.generation,
                    ready_ms=getattr(pilot, "ready_ms", 0),
                    result=("Pan hold unconfirmed · check independent stop"
                            if pilot.scan and pilot.scan.hold_unconfirmed
                            else pilot.reason or pilot.result),
                    hold_ticket=pilot.hold_ticket,
                    hold_joint=pilot.hold_candidate(row) if pilot.hold_ticket else None,
                    events=list(pilot.events),
                )
            )
        except Exception as exc:
            if pilot.reason and pilot.tracking:
                # A failed cancellation cannot be blindly replayed.
                if pilot.scan:
                    pilot.scan.hold_unconfirmed = True
                pilot.tracking.clear()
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
