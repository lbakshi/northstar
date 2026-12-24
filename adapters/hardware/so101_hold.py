"""Feedback-driven SO-101 target generator. No port access, torque commands or automatic arming.

An integration must independently establish a supported powered hold, approved
per-axis settings, and a local watchdog. Passive samples are never authorizations.
All positions are saved encoder counts. Times use the Pi monotonic clock in ns.
"""
from . import so101, so101_load_feedback
from .so101_control import CUTOFF, FRESH_S, MAX_LAG, QUIET_S, TOL, Halt

FRESH = int(FRESH_S * 1e9)
QUIET = int(QUIET_S * 1e9)
STEP_NS = 40_000_000
SETTLE_NS = 450_000_000


def measured_origin(arm, samples, now_ns):
    """Candidate hold vector only. Discard the entire vector on one bad joint."""
    result = so101_load_feedback.assess(arm, samples)
    if result["issues"] or any(not 0 <= now_ns-row["received_ns"] <= FRESH
                               for row in samples[-1].values()):
        raise Halt("preflight", "Missing fresh stable six-joint pose")
    return result["planning_origin_counts"]


class Hold:
    """One moving joint with five monitored joints. Each update is one full sweep."""

    def __init__(self, arm, samples, now_ns, settings, *, isolated=None):
        self.arm = arm
        self.origin = measured_origin(arm, samples, now_ns)
        if isolated is not None and isolated not in so101.JOINTS:
            raise ValueError("Unknown isolated joint")
        active = so101.JOINTS if isolated is None else (isolated,)
        if set(settings) != set(active):
            raise ValueError("Drive limits must match the active joints")
        self.goals = {n: self.origin[n] for n in active}
        self.passive = {n: {k: r[k] for k in so101.RAM}
                        for n, r in samples[-1].items() if n not in active}
        self.settings = {}
        for name in active:
            limits = settings[name]
            if (set(limits) != {"speed_setting_raw", "torque_limit_raw", "acceleration"}
                    or any(type(v) is not int or v <= 0 for v in limits.values())):
                raise ValueError("Missing explicit drive limits")
            self.settings[name] = dict(limits)
        self.last = {k: dict(v) for k, v in samples[-1].items()}
        self.baseline_c = {n: r["temperature_c"] for n, r in self.last.items()}
        self.clock = now_ns
        self.state = "awaiting_hold"
        self.quiet_since = self.quiet_pose = None
        self.deadline = now_ns + SETTLE_NS
        self.fault = None
        self.excursion = dict.fromkeys(so101.JOINTS, 0)
        self.stop_pose = None

    def _fail(self, reason):
        self.state = "fault"
        self.fault = self.fault or reason
        raise Halt("feedback", self.fault)

    def watchdog(self, now_ns):
        """Call even when no new sample arrives. A fault never requests release."""
        if self.fault:
            self._fail(self.fault)
        if (now_ns < self.clock or
                any(now_ns-r["received_ns"] > FRESH for r in self.last.values())):
            self._fail("Feedback expired")
        if self.deadline is not None and now_ns > self.deadline:
            self._fail("Motion or settling deadline expired")
        self.clock = now_ns

    def request(self, name, delta, now_ns):
        self.watchdog(now_ns)
        if (self.state != "holding" or name not in self.goals
                or type(delta) is not int or not 1 <= abs(delta) <= 20):
            raise ValueError("Expected one held joint and 1–20 signed counts")
        limit = self.arm["joints"][name]
        target = self.goals[name]+delta
        if not limit["range_min"]+MAX_LAG <= target <= limit["range_max"]-MAX_LAG:
            raise ValueError("Outside joint margin")
        self.name, self.target = name, target
        self.state = "moving"
        self.next_step = now_ns + STEP_NS
        self.deadline = now_ns + 1_400_000_000
        self.quiet_since = None

    def stop(self, now_ns):
        """Freeze goal progression. Do not snap back to origin or drop torque."""
        self.watchdog(now_ns)
        if self.state == "stopping" or self.state == "stopped":
            return
        if self.state == "awaiting_hold":
            self._fail("No established hold")
        self.state = "stopping"
        self.stop_pose = {n: r["position_counts"] for n, r in self.last.items()}
        self.quiet_since = None
        self.deadline = now_ns + SETTLE_NS

    def _feedback(self, name, row, now_ns):
        prev = self.last[name]
        dt = row["received_ns"] - prev["received_ns"]
        if not (0 < dt <= FRESH and 0 <= now_ns-row["received_ns"] <= FRESH):
            self._fail(f"{name}: invalid sample time")
        # Validate identity, status, encoder/goal ranges and lock just as at rest.
        passive = name in self.passive
        checked = row if passive else dict(row, torque=0, moving=0, speed_raw=0)
        issues = so101.inspect_joint(self.arm, name, checked, allow_unset=passive)
        if issues:
            self._fail(f"{name}: {issues[0]}")
        if (row["torque"] != int(not passive) or row["moving"] not in (0, 1)
                or abs(row["speed_raw"]) >= CUTOFF or row["current_raw"] >= 100
                or not 105 <= row["voltage_decivolts"] <= 130
                or not 5 <= row["temperature_c"] <= 45
                or abs(row["temperature_c"] - self.baseline_c[name]) > 5
                or row["goal_time_raw"]):
            self._fail(f"{name}: unexpected drive state")
        if passive:
            if (row["position_counts"] != self.origin[name]
                    or any(row[k] != v for k, v in self.passive[name].items())):
                self._fail(f"{name}: passive joint changed")
            return True
        if (row["goal_counts"] != self.goals[name]
                or any(row[k] != v for k, v in self.settings[name].items())):
            self._fail(f"{name}: unexpected drive state")
        pos = row["position_counts"]
        if abs(pos-prev["position_counts"]) > 1+68*dt/1e9 or abs(pos-self.goals[name]) > TOL:
            self._fail(f"{name}: tracking error")
        if self.stop_pose is not None:
            self.excursion[name] = max(self.excursion[name], abs(pos-self.stop_pose[name]))
            if self.excursion[name] > TOL:
                self._fail(f"{name}: excessive stopping travel")
        if (self.state == "moving" and name != self.name
                and abs(pos-self.quiet_pose[name]) > 1):
            self._fail(f"{name}: held joint drift")
        return not row["moving"] and not row["speed_raw"]

    def update(self, sample, now_ns):
        """Return (joint, target count) only for a new increment, otherwise None."""
        self.watchdog(now_ns)
        try:
            if set(sample) != set(so101.JOINTS):
                self._fail("Incomplete sample")
            rest = {n: self._feedback(n, sample[n], now_ns) for n in so101.JOINTS}
            self.last = {n: dict(r) for n, r in sample.items()}
        except (KeyError, TypeError, ValueError):
            self._fail("Malformed sample")
        if self.state == "moving":
            if any(not v for k, v in rest.items() if k != self.name):
                self._fail("Held joint moving")
            if now_ns < self.next_step or not rest[self.name]:
                return None
            goal = self.goals[self.name]
            new = goal + (1 if self.target > goal else -1)
            if abs(new - sample[self.name]["position_counts"]) > TOL:
                return None
            self.goals[self.name] = new
            self.next_step = now_ns + STEP_NS
            if new == self.target:
                self.state = "settling"
                self.deadline = now_ns + SETTLE_NS
            return self.name, new
        if not all(rest.values()):
            if self.state in ("stopped", "holding"):
                self._fail("Lost verified hold")
            self.quiet_since = None
            return None
        if self.quiet_since is None:
            self.quiet_since = now_ns
            self.quiet_pose = {n: r["position_counts"] for n, r in sample.items()}
        if any(abs(r["position_counts"]-self.quiet_pose[n]) > 1 for n, r in sample.items()):
            self._fail("Drift during hold")
        if min(r["received_ns"] for r in sample.values())-self.quiet_since >= QUIET:
            self.state = "stopped" if self.stop_pose is not None else "holding"
            self.deadline = None
        return None


def preview(stream, arm, clock):
    """Check whether the live bus already matches a measured hold. Never set a goal."""
    from .so101_observe import collect
    samples = [collect(stream, arm) for _ in range(40)]
    now = clock()
    origin = measured_origin(arm, samples, now)
    blockers = {}
    for name, row in samples[-1].items():
        if row["goal_counts"] != origin[name]:
            blockers[name] = "unset" if row["goal_counts"] == 0 else "goal differs from pose"
    return dict(arm_id=arm["arm_id"], frame=arm["frame"], sampled_ns=now,
                motion_permitted=False, measured_counts=origin, mismatches=blockers)


if __name__ == "__main__":
    import argparse
    import json
    import time
    from .so101_pi import open_adapter
    parser = argparse.ArgumentParser(description="Read-only six-joint hold preview")
    parser.add_argument("--port", required=True)
    arm = so101.reference()
    with open_adapter(parser.parse_args().port) as stream:
        print(json.dumps(preview(stream, arm, time.monotonic_ns)))
