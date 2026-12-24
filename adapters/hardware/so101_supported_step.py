"""Run a single monitored interruption from a verified six-servo hold.

No release commands. Caller owns startup, continued monitoring and recovery.
"""
from . import so101, so101_observe
from .so101_control import Halt
from .so101_hold import FRESH, Hold
from .so101_wrist_trial import LOAD_AXES


class SupportedStep:
    def __init__(self, hold: Hold, axis, delta, now):
        if set(hold.goals) != set(so101.JOINTS) or axis not in LOAD_AXES:
            raise ValueError("Expected a supported shoulder or elbow")
        self.hold = hold
        self.axis = axis
        self.start = hold.last[axis]["position_counts"]
        self.delta = delta
        self.failure = None
        hold.request_interruption({axis: delta}, now)

    def tick(self, sample, clock, position):
        """One observation, at most one addressed position write. Latch any IO failure."""
        if self.failure is not None:
            raise Halt("latched", self.failure)
        try:
            group = self.hold.update(sample, clock())
            if group is None:
                return
            name = self.axis
            if set(group) != {name}:
                raise Halt("scope", "Unexpected participant")
            value = group[name]
            if (value - self.start) * self.delta <= 0 or abs(value-self.start) >= abs(self.delta):
                raise Halt("scope", "Outside interruption corridor")
            if abs(value-sample[name]["goal_counts"]) != 1:
                raise Halt("scope", "Unexpected goal increment")
            self.hold.watchdog(clock())
            position(name, value)
            self.hold.watchdog(clock())
        except BaseException as exc:
            self.failure = str(exc) or type(exc).__name__
            raise

    def evidence(self, now):
        if self.failure is not None:
            raise Halt("latched", self.failure)
        report = self.hold.stop_evidence(now)
        if self.axis not in report["interrupted_joints"] or not all(
                w["sustained_rest"] for w in report["windows"].values()):
            raise Halt("incomplete", "No verified supported interruption")
        return report


def monitor_rest(samples, origin, settings):
    """Check return to the previously passive pose, without issuing any write."""
    if len(samples) < 2:
        return False
    previous = None
    passive = []
    for sample in samples:
        if set(sample) != set(so101.JOINTS):
            return False
        passive.append({n: dict(r, torque=0) for n, r in sample.items()})
        for n, r in sample.items():
            if (r["torque"] != 1 or r["position_counts"] != origin[n]
                    or r["moving"] or r["speed_raw"] or r["fault"] or r["pending_write"]
                    or r["current_raw"] >= 100 or r["goal_time_raw"]
                    or not 105 <= r["voltage_decivolts"] <= 130
                    or r["goal_counts"] != origin[n]
                    or any(r[k] != v for k,v in settings[n].items())):
                return False
            if previous and not 0 < r["received_ns"]-previous[n]["received_ns"] <= FRESH:
                return False
        previous = sample
    if so101_observe.summarize(so101.reference(), passive)["issues"]:
        return False
    return min(r["received_ns"] for r in samples[-1].values()) - max(
        r["received_ns"] for r in samples[0].values()) >= 350_000_000


def round_trip(hold, axis, read, clock, position, log):
    """Exercise a two-count approach and return. Never infer motion from an ACK."""
    if axis not in LOAD_AXES or set(hold.goals) != set(so101.JOINTS):
        raise ValueError("Need all six drives and one loaded axis")
    if hold.state != "holding" or hold.goals != hold.origin:
        raise ValueError("Need a verified hold at origin")
    for delta in (2, -2):
        hold.request_group({axis: delta}, clock())
        while hold.state != "holding":
            sample = read()
            group = hold.update(sample, clock())
            if group is not None:
                if set(group) != {axis} or not 0 <= group[axis]-hold.origin[axis] <= 2:
                    raise Halt("scope", "Outside test window")
                hold.watchdog(clock())
                position(axis, group[axis])
                hold.watchdog(clock())
        log.append({"ns": clock(), "phase": "out" if delta > 0 else "back",
                    "position": hold.last[axis]["position_counts"]})
    hold.stop(clock())
    while hold.state != "stopped":
        hold.update(read(), clock())
    report = hold.stop_evidence(clock())
    log.append({"stop": report})
    if not all(w["sustained_rest"] for w in report["windows"].values()):
        raise Halt("stop", "Did not establish rest")
    samples = []
    while len(samples) < 60:
        sample = read()
        hold.update(sample, clock())
        samples.append(sample)
    if not monitor_rest(samples, hold.origin, hold.settings):
        raise Halt("return", "Not at verified origin")
