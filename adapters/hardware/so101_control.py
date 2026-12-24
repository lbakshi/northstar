"""One supervised, unloaded end-joint request. No port discovery or model I/O.

Feetech WRITE_DATA (3), addressed ACK and the STS register table are linked
from the hardware guide. Never broadcast or write EEPROM.
Measured engagement treats the first position write as actuation.
"""

from collections import deque
from datetime import datetime, timezone
import time
import sys

from interfaces.commands.so101 import END_JOINTS, Request
from . import so101, so101_read


# Conservative test bounds in raw servo units, not calibrated physical limits.
SETTINGS = {48: ("torque_limit_raw", 80), 46: ("speed_setting_raw", 42), 41: ("acceleration", 1)}
FRESH_S = .030
QUIET_S = .200
TOL = 2  # encoder counts
MAX_LAG = 5
GRIPPER_LEAD = TOL + 1  # Allow one count beyond settling tolerance to overcome deadband.
GRIPPER_WAIT_S = .100
CUTOFF = 200


class Halt(Exception):
    def __init__(self, reason, detail):
        self.reason = reason
        super().__init__(detail)


def capture(arm, request, *, simulation):
    return dict(so101.identity(arm), captured_utc=datetime.now(timezone.utc).isoformat(),
                motion_permitted=False, simulation=simulation,
                kind="simulated-motion" if simulation else "physical-motion",
                joint=request.joint, action=request.action, delta_deg=request.delta_deg,
                outcome="failed", reason="internal", issues=[], release="untouched",
                trace=[], endpoints=[], displacement_counts=None, peak_speed_raw=None)


def failure(record, exc):
    reason = (exc.reason if isinstance(exc, Halt) else
              "cancelled" if isinstance(exc, KeyboardInterrupt) else
              "transport" if isinstance(exc, (OSError, RuntimeError, ValueError)) else "internal")
    record.setdefault("first_failure", reason)
    record["issues"].append(str(exc) or type(exc).__name__)
    # Preserve the original stop cause. Unconfirmed release still takes
    # precedence in the operator-facing result.
    if len(record["issues"]) > 1 and reason != "release" and record["outcome"] == "failed":
        return
    record.update(reason=reason, outcome="stopped" if reason == "cancelled" else "failed")


def _write(stream, servo_id, address, value):
    """Send one allowed volatile write. An ACK alone never establishes a state."""
    if (type(servo_id) is not int or servo_id not in (5, 6)
            or type(address) is not int or type(value) is not int
            or not ((address == 40 and value in (0, 1))
                    or (address in SETTINGS and value == SETTINGS[address][1])
                    or (address == 42 and 0 <= value < 4096))):
        raise ValueError("Forbidden register or value")
    data = value.to_bytes(1 if address in (40, 41) else 2, "little")
    fields = bytes((servo_id, 3 + len(data), 3, address)) + data
    packet = b"\xff\xff" + fields + bytes((so101_read._checksum(fields),))
    # Even with residual input, try once to de-energize the selected end joint.
    # In that case no subsequent bytes can be trusted as a release confirmation.
    stale = stream.in_waiting
    if stale and (address, value) != (40, 0):
        raise RuntimeError("Stale input before write")
    if stream.write(packet) != len(packet) or stale:
        raise RuntimeError("Ambiguous write")
    status = bytes((servo_id, 2, 0))
    expected = b"\xff\xff" + status + bytes((so101_read._checksum(status),))
    if so101_read._read_exact(stream, 6) != expected or stream.in_waiting:
        raise RuntimeError("Missing or invalid addressed write acknowledgement")


class _Exchange:
    """Bound fragmented status reads across header and payload, including ACKs."""

    def __init__(self, stream, now):
        self.stream, self.now = stream, now

    @property
    def in_waiting(self):
        return self.stream.in_waiting

    def write(self, packet):
        self.deadline = self.now() + .010
        return self.stream.write(packet)

    def read(self, count):
        if self.now() >= self.deadline:
            raise Halt("timeout", "Late reply")
        data = self.stream.read(count)
        if self.now() >= self.deadline:
            raise Halt("timeout", "Late reply")
        return data


class Session:
    """Finite local controller. Only the entry point can open a real stream."""

    def __init__(self, stream, arm, request, record, *, now=time.monotonic, sleep=time.sleep,
                 cancelled=lambda: False):
        if not isinstance(request, Request) or arm["counts_per_turn"] != 4096:
            raise ValueError("Invalid end-joint request or encoder scale")
        self.stream = _Exchange(stream, now)
        self.arm, self.request, self.record = arm, request, record
        self.now, self.sleep, self.cancelled = now, sleep, cancelled
        self.name = request.joint
        self.servo_id = END_JOINTS[self.name]
        if arm["joints"][self.name]["id"] != self.servo_id:
            raise ValueError("Unexpected motor mapping")
        self.offset = request.offset_counts(4096)
        self.start = now()
        self.last = self.previous = None
        self.received = {}
        self.history = deque()
        self.baseline = {}
        self.expected = {}
        self.powered = self.written = self.used = False
        self.phase = "preflight"
        self.motor_busy = False
        self.wait_started = None
        self.release_origin = None

    def _event(self, **data):
        self.record["trace"].append(dict(elapsed_s=self.now() - self.start, phase=self.phase, **data))

    def _check_time(self, since):
        if not 0 <= self.now() - since <= FRESH_S:
            raise Halt("timeout", "Feedback older than 30 ms or clock reversed")

    def _check_cancel(self):
        if self.cancelled():
            raise Halt("cancelled", "Operator stop")

    def _inactive_zero(self, name, row):
        return False

    def _engage(self):
        self._command(40, 1)

    def _gap_error(self, name, position, goal, reason):
        if self.phase == "release" and name == self.name == "gripper":
            # A missed endpoint fails the trial. Still verify torque off
            # for the full window if the other feedback remains valid.
            if "release_gap_counts" not in self.record:
                self.record["release_gap_counts"] = goal - position
                failure(self.record, Halt("tracking", "Gripper release goal mismatch"))
            return
        raise Halt(reason, f"{name} goal gap exceeds allowance")

    def _validate(self, name, row, stamp):
        active = name == self.name and self.powered
        reason = "preflight" if not self.powered else "feedback"
        # Keep every stationary identity, limit and lock check. During motion
        # only the selected servo may report torque, movement and nonzero speed.
        checked = dict(row, torque=0, moving=0, speed_raw=0) if active else row
        idle_zero = self._inactive_zero(name, row)
        problems = so101.inspect_joint(self.arm, name, checked, allow_unset=idle_zero)
        if problems:
            if (self.phase == "preflight" and row["goal_counts"] == 0
                    and not so101.inspect_joint(self.arm, name, row, allow_unset=True)):
                raise Halt(reason, f"{name} goal unset. Ordinary torque enable blocked")
            raise Halt(reason, f"{name} {problems[0]}")
        if (row["torque"] != int(active) or row["moving"] not in (0, 1)
                or abs(row["speed_raw"]) >= CUTOFF or row["current_raw"] >= 100
                or not 105 <= row["voltage_decivolts"] <= 130
                or not 5 <= row["temperature_c"] <= 45):
            raise Halt(reason, f"{name} unexpected torque, speed, current, voltage or temperature")
        position = row["position_counts"]
        goal = row["goal_counts"]
        first = self.baseline.setdefault(name, row)
        expected = self.expected.setdefault(name, {k: row[k] for k in so101.RAM})
        if any(row[k] != expected[k] for k in so101.RAM):
            raise Halt(reason, f"{name} goal or settings changed")
        if not idle_zero and abs(position - goal) > (MAX_LAG if active else TOL):
            self._gap_error(name, position, goal, "tracking" if active else reason)
        if abs(row["temperature_c"] - first["temperature_c"]) > 5:
            raise Halt(reason, f"{name} temperature spike")
        if not active and not (name == self.name and self.phase == "release"):
            if abs(position - first["position_counts"]) > 1:
                raise Halt(reason, f"{name} uncommanded drift")
        if name != self.name:
            return
        if row["goal_time_raw"] != 0:
            raise Halt(reason, "Unexpected goal time")
        origin = first["position_counts"]
        delta = position - origin
        if not min(0, self.offset) - TOL <= delta <= max(0, self.offset) + TOL:
            raise Halt("tracking", "Movement outside the requested corridor")
        if "stop_counts" in self.record:
            travel = abs(position - self.record["stop_counts"])
            self.record["stop_excursion_counts"] = max(travel, self.record["stop_excursion_counts"])
            if travel > TOL:
                raise Halt("tracking", "Excess travel after interruption")
        if self.previous:
            old_time, old_position = self.previous
            dt = stamp - old_time
            if dt <= 0 or abs(position - old_position) > 1 + 68 * dt:
                raise Halt("tracking", "Encoder change exceeded the elapsed-time allowance")
        while len(self.history) > 1 and stamp - self.history[1][0] >= .1:
            self.history.popleft()
        if self.history and stamp - self.history[0][0] >= .1:
            past, before = self.history[0]
            rate = abs(position - before) / (stamp - past)
            self.record["peak_100ms_counts_s"] = max(self.record.get("peak_100ms_counts_s", 0), rate)
            if rate > 68 + 1 / (stamp - past):
                raise Halt("tracking", "Sustained encoder rate exceeded allowance")
        self.history.append((stamp, position))
        self.previous = stamp, position
        self.record["displacement_counts"] = position - self.record.get("start_counts", origin)
        self.position = position
        self.motor_busy = bool(row["moving"] or row["speed_raw"])
        self.quiet = not self.motor_busy and abs(position - goal) <= TOL
        if self.phase == "release" and self.name == "gripper":
            if self.release_origin is None:
                self.release_origin = position
            if abs(position - self.release_origin) > 1:
                raise Halt("release", "Drift during release verification")

    def _sweep(self, *, cleanup=False):
        if not cleanup:
            self._check_cancel()
        if self.last is not None:
            self.sleep(max(0, .012 - (self.now() - self.last)))
        start = self.now()
        if self.last is not None:
            self._check_time(self.last)
        # Read the selected motor last so its feedback is fresh at each write.
        for name in (*[j for j in so101.JOINTS if j != self.name], self.name):
            if not cleanup:
                self._check_cancel()
            row = so101.decode(so101_read.read_servo(self.stream, self.arm["joints"][name]["id"]))
            stamp = self.now()
            self._event(joint=name, reading=row)
            if name == self.name:
                self.record["peak_current_raw"] = max(self.record.get("peak_current_raw", 0),
                                                       row["current_raw"])
                self.record["peak_temperature_c"] = max(self.record.get("peak_temperature_c", 0),
                                                         row["temperature_c"])
                self.record["peak_speed_raw"] = max(self.record["peak_speed_raw"] or 0,
                                                    abs(row["speed_raw"]))
            self._check_time(start)
            if name in self.received:
                gap_ms = 1000 * (stamp - self.received[name])
                self.record["peak_interval_ms"] = max(self.record.get("peak_interval_ms", 0), gap_ms)
                self._check_time(self.received[name])
            self.received[name] = stamp
            self._validate(name, row, stamp)
        self.last = start

    def _command(self, address, value):
        self._check_cancel()
        self._check_time(self.last)
        if address == 42 and not self.powered:
            raise Halt("feedback", "Position preload forbidden")
        self._event(address=address, value=value)
        self.written = True
        _write(self.stream, self.servo_id, address, value)
        if address == 40:
            self.powered = True
        else:
            key = "goal_counts" if address == 42 else SETTINGS[address][0]
            self.expected[self.name][key] = value
        self._check_time(self.last)

    def _preflight(self):
        for _ in range(so101.SAMPLES):
            self._sweep()
        joint = self.arm["joints"][self.name]
        self.origin = self.position
        self.target = self.origin + self.offset
        if not all(joint["range_min"] + MAX_LAG <= p <= joint["range_max"] - MAX_LAG
                   for p in (self.origin, self.target)):
            raise Halt("preflight", "Insufficient margin inside saved limits")
        self.record.update(start_counts=self.origin, target_counts=self.target)

    def _settle(self, *, limit=.6):
        start = self.now()
        quiet_since = None
        while True:
            self._sweep()
            now = self.now()
            if now - start > limit:
                raise Halt("timeout", "No sustained rest before deadline")
            if not self.quiet:
                quiet_since = None
            elif quiet_since is None:
                quiet_since = now
                quiet_position = self.position
            elif abs(self.position - quiet_position) > 1:
                raise Halt("tracking", "Drift while settling")
            elif now - quiet_since >= QUIET_S:
                return

    def _wait_for_feedback(self, previous, goal, stamp):
        """Pause the gripper ramp, never its watchdogs or the leg deadline."""
        if self.name != "gripper":
            return False
        gap = abs(previous - self.position)
        if gap > MAX_LAG or abs(goal - previous) > TOL:
            raise Halt("tracking", "Measured lag or requested step exceeded limit")
        if self.wait_started is None:
            if previous == goal:
                return False
            # Don't build a five-count backlog just because the motor
            # briefly reports zero speed. Wait earlier for encoder progress.
            if not self.motor_busy and gap <= TOL and abs(goal - self.position) <= GRIPPER_LEAD:
                return False
            self.wait_started = stamp
            self._event(wait_for_rest=self.motor_busy, wait_for_feedback=gap > TOL,
                        gap_counts=gap)
            return True

        # One bounded wait, even if moving/speed flicker or rounding returns
        # the old target. A later sample cannot retroactively meet a deadline.
        elapsed = stamp - self.wait_started
        if elapsed >= GRIPPER_WAIT_S:
            detail = "No verified rest" if self.motor_busy else "Gripper did not catch up"
            raise Halt("tracking", f"{detail} within 100 ms")
        if self.motor_busy or gap > TOL or abs(goal - self.position) > GRIPPER_LEAD:
            return True
        self._event(wait_elapsed_s=elapsed, gap_counts=gap)
        self.wait_started = None
        return False

    def _leg(self, target, *, stop_test=False):
        initial = self.position
        distance = target - initial
        direction = 1 if distance > 0 else -1
        duration = max(.65, abs(distance) * 1.5 / 32)
        start = last_tick = self.now()
        ramp_time = 0.
        while True:
            self._sweep()
            now = self.now()
            elapsed = now - start
            if elapsed > 1.4:
                raise Halt("timeout", "Position request expired")
            if stop_test and (self.position - initial) * direction >= abs(distance) / 3:
                self.phase = "stop"
                self.record["stop_counts"] = self.position
                self.record["stop_requested_s"] = self.now() - self.start
                self._event(stop_counts=self.position)
                self.record["stop_excursion_counts"] = 0
                self._settle(limit=.45)
                self.record["stop_confirmed_s"] = self.now() - self.start
                if (target - self.position) * direction < 3:
                    raise Halt("tracking", "Insufficient remaining travel to demonstrate stop")
                break
            candidate_time = ramp_time + (now - last_tick)
            last_tick = now
            u = min(1., candidate_time / duration)
            # Same smoothstep as the rehearsal, quantized to motor counts.
            goal = initial + round(distance * u * u * (3 - 2 * u))
            previous = self.expected[self.name]["goal_counts"]
            # A settled endpoint can be short by up to TOL. Let the new
            # ramp catch up to that target without briefly reversing it.
            if (goal - previous) * direction < 0:
                goal = previous
            if self._wait_for_feedback(previous, goal, now):
                continue
            ramp_time = candidate_time
            if abs(goal - previous) > TOL or abs(goal - self.position) > MAX_LAG:
                raise Halt("tracking", "Would jump ahead of the measured joint")
            if goal != previous:
                self._command(42, goal)
            if u == 1 and not stop_test:
                self._settle()
                break
        self.record["endpoints"].append(dict(phase=self.phase, measured_counts=self.position,
                                             goal_counts=self.expected[self.name]["goal_counts"],
                                             elapsed_s=self.now() - self.start))

    def _observe_coast(self, first):
        """Read only after a nonzero speed at torque-off. Never qualify a stop."""
        self.phase = "coast"
        start = self.now()
        last_coast = start
        origin = first["position_counts"]
        report = self.record["coast"] = dict(peak_excursion_counts=0, quiet_s=None)
        quiet_since = None
        previous = origin
        for _ in range(40):
            self.sleep(.012)
            row = so101.decode(so101_read.read_servo(self.stream, self.servo_id))
            stamp = self.now()
            self._event(joint=self.name, reading=row)
            self._check_time(last_coast)
            last_coast = stamp
            if (so101.inspect_joint(self.arm, self.name, dict(row, speed_raw=0, moving=0))
                    or not 105 <= row["voltage_decivolts"] <= 130
                    or not 5 <= row["temperature_c"] <= 45 or row["current_raw"] >= 100
                    or abs(row["speed_raw"]) >= CUTOFF or row["moving"] not in (0, 1)):
                report["invalid_feedback"] = True
                return
            pos = row["position_counts"]
            report["peak_excursion_counts"] = max(report["peak_excursion_counts"], abs(pos-origin))
            if row["moving"] or row["speed_raw"] or pos != previous:
                quiet_since = None
            elif quiet_since is None:
                quiet_since = stamp
            elif stamp-quiet_since >= QUIET_S:
                report["quiet_s"] = stamp-start
                return
            previous = pos

    def _release(self):
        self.phase = "release"
        self.record["release"] = "unconfirmed"
        self._event(address=40, value=0)
        _write(self.stream, self.servo_id, 40, 0)
        self.powered = False
        self.last = None
        self.received.clear()
        # A failed exchange cannot prove torque off. Require new feedback.
        try:
            self._sweep(cleanup=True)
        except Halt:
            last = self.record["trace"][-1]
            row = last.get("reading", {})
            if (last.get("joint") == self.name and row.get("torque") == 0
                    and 0 < abs(row["speed_raw"]) < CUTOFF and not row["fault"]
                    and not so101.inspect_joint(self.arm, self.name, dict(row, speed_raw=0, moving=0))):
                try:
                    if not self.record["simulation"]:
                        print("Release unconfirmed. Keep clear and use the independent cutoff.",
                              file=sys.stderr, flush=True)
                    self._observe_coast(row)
                except (Halt, RuntimeError, OSError, ValueError) as error:
                    self.record["coast_error"] = str(error)
            raise
        start = self.now()
        while self.now() - start < QUIET_S:
            self._sweep(cleanup=True)
        self.record["release"] = "verified-off"

    def run(self, approve):
        if self.used:
            raise ValueError("A session cannot be replayed")
        self.used = True
        try:
            self._preflight()
            if approve(self.record) is not True:
                raise Halt("cancelled", "No motion approval")
            # A human may have taken time to respond. Discard the old timing
            # and confirm the same origin and configuration before any write.
            self.last = self.previous = None
            self.received.clear()
            self.history.clear()
            original = self.origin
            self._preflight()
            if self.origin != original:
                raise Halt("preflight", "Pose changed after approval")
            self.phase = "configure"
            for address, (_, value) in SETTINGS.items():
                self._command(address, value)
                self._sweep()
            self.phase = "hold"
            self._engage()
            self._settle()
            if abs(self.position - self.origin) > TOL:
                raise Halt("tracking", "Unexpected change on enable")
            self.phase = "out"
            test = self.request.action == "stop-test"
            self._leg(self.target, stop_test=test)
            if self.request.action == "return":
                self.phase = "return"
                self._leg(self.origin)
            self._check_cancel()
            self.record.update(outcome="complete", reason="stop-tested" if test else "settled")
        except (Exception, KeyboardInterrupt) as exc:
            failure(self.record, exc)
        finally:
            if self.written:
                try:
                    self._release()
                except (Exception, KeyboardInterrupt) as exc:
                    failure(self.record, Halt("release", f"Release unconfirmed. {exc}"))
        return self.record


class MeasuredGripper(Session):
    """Zero is never a target. Only ID 6 can receive a write."""

    def __init__(self, stream, arm, request, record, **kwargs):
        super().__init__(stream, arm, request, record, **kwargs)
        if self.name != "gripper" or self.servo_id != 6:
            raise ValueError("Measured startup is for the gripper only")
        self.engaged = False

    def _inactive_zero(self, name, row):
        if name == self.name and self.engaged:
            return False
        # A released gripper may retain its last target. It must pass the
        # ordinary saved-range and tracking checks, never the zero exception.
        aligned = name == self.name and row["goal_counts"] != 0
        if (row["goal_counts"] and not aligned) or row["torque"] or row["goal_time_raw"]:
            raise Halt("preflight", f"{name}: expected inactive zero goal")
        if name in self.baseline and row["position_counts"] != self.baseline[name]["position_counts"]:
            raise Halt("tracking", f"{name}: moved while inactive")
        return not aligned

    def _engage(self):
        # A goal can itself turn torque on. Never enable against the zero goal.
        self._check_cancel()
        self._check_time(self.last)
        if (self.position != self.origin or self.servo_id != 6 or self.engaged
                or any(self.expected[self.name][key] != value
                       for key, value in SETTINGS.values())):
            raise Halt("preflight", "Gripper pose or limits changed")
        self._event(address=42, value=self.position)
        self.written = self.engaged = True
        self.expected[self.name]["goal_counts"] = self.position
        _write(self.stream, 6, 42, self.position)
        self.powered = True
        self._check_time(self.last)
        # Require actual torque-on feedback before any ramp. No fallback enable.
        self._sweep()
