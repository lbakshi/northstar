"""One empty-arm trajectory per observation. No torque or release writes here."""
from dataclasses import dataclass
import time

from . import so101
from .so101_hold import FRESH
from .so101_wrist_trial import SET

# Perception horizon (counts), minimum interval between group writes (ms).
# These are software choices, not motor ratings.
PACE = {"precision": (20, 60), "approach": (54, 40), "transit": (90, 25)}
LEAD = dict(zip(so101.JOINTS, (6, 8, 6, 6, 5, 5)))


@dataclass(frozen=True)
class Pulse:
    pace: str
    delta: dict
    expected: dict

    def plan(self, arm, origin):
        if self.expected != origin or set(origin) != set(so101.JOINTS):
            raise ValueError("Pose changed. Reobserve and replan")
        if self.pace not in PACE or not isinstance(self.delta, dict) or not self.delta:
            raise ValueError("Expected a named pace and signed joint offsets")
        horizon, interval = PACE[self.pace]
        for n, d in self.delta.items():
            if n not in origin or type(d) is not int or not 0 < abs(d) <= horizon:
                raise ValueError("Invalid joint or distance for pace")
            j = arm["joints"][n]
            if not j["range_min"]+LEAD[n] <= origin[n]+d <= j["range_max"]-LEAD[n]:
                raise ValueError("Insufficient joint margin")
        length = max(map(abs, self.delta.values()))
        frames = [{n: origin[n]+round(d*k/length) for n, d in self.delta.items()}
                  for k in range(1, length+1)]
        return frames, interval * 1_000_000


def validate(arm, row, prev, goals, origin, delta, now):
    if set(row) != set(origin):
        raise ValueError("Incomplete sweep")
    quiet = prev is not None
    for n, v in row.items():
        pos = v["position_counts"]
        d = delta.get(n, 0)
        drift = 4 if n in ("shoulder_lift", "elbow_flex") else 0
        margin = LEAD[n] if d else drift
        if (so101.inspect_joint(arm, n, dict(v, torque=0, moving=0, speed_raw=0))
                or v["torque"] != 1 or v["goal_counts"] != goals[n] or v["goal_time_raw"]
                or any(v[k] != x for k, x in SET.values())
                or not 105 <= v["voltage_decivolts"] <= 130
                or v["current_raw"] >= 100 or abs(v["speed_raw"]) >= 200
                or not so101.temperature_ok(v["temperature_c"])
                or not 0 <= now-v["received_ns"] <= FRESH
                or abs(pos-goals[n]) > LEAD[n]
                or not min(0,d)-margin <= pos-origin[n] <= max(0,d)+margin):
            raise ValueError(f"{n}: invalid pulse feedback")
        if prev:
            change = abs(pos-prev[n]["position_counts"])
            if change > 2 or not 0 < v["received_ns"]-prev[n]["received_ns"] <= FRESH:
                raise ValueError(f"{n}: discontinuity")
            quiet &= not (change or v["moving"] or v["speed_raw"])
    return quiet


def run(pulse, arm, origin, read, write, log, clock=time.monotonic_ns, stop=lambda: False):
    frames, interval = pulse.plan(arm, origin)
    goals = origin.copy()
    start = last = clock()
    prev = quiet_since = anchor = None
    index = unloaded = 0
    reason = None
    peak = dict.fromkeys(origin, 0)
    while clock()-start < 12_000_000_000 + len(frames)*120_000_000:
        row = read()
        now = clock()
        quiet = validate(arm, row, prev, goals, origin, pulse.delta, now)
        prev = row
        pos = {n: v["position_counts"] for n,v in row.items()}
        for n in goals:
            peak[n] = max(peak[n], abs(pos[n]-goals[n]))
        if stop() and reason is None:
            reason = "interrupted"
        if reason is None and any(abs(pos[n]-origin[n]) >= 2 for n in goals if n not in pulse.delta):
            reason = "coupled drift"
        if not quiet:
            quiet_since = None
            unloaded = 0
            continue
        if quiet_since is None:
            quiet_since = now
        if reason is None:
            if now-last < interval:
                continue
            group = {n:v for n,v in frames[index].items() if goals[n] != v}
            if any(abs(v-pos[n]) > LEAD[n] for n,v in group.items()):
                if now-last > 400_000_000:
                    reason = "stalled"
                continue
            index += 1
        else:
            if now-quiet_since < 350_000_000:
                continue
            if anchor is None:
                anchor = pos
            if any(abs(pos[n]-anchor[n]) > 4 for n in goals):
                raise ValueError("Drift during unloading")
            group = {n:g+(1 if pos[n]>g else -1) for n,g in goals.items() if pos[n]!=g}
            if not group:
                unloaded = unloaded+1 if all(not v["load_raw"] and v["current_raw"] <= 3
                                             for v in row.values()) else 0
                if unloaded >= 180:
                    actual = {n:pos[n]-origin[n] for n in goals}
                    if reason == "endpoint" and any(actual[n]*d <= 0 or abs(actual[n]-d)>2
                                                    for n,d in pulse.delta.items()):
                        reason = "short or overshot"
                    log.append(dict(phase="pulse", ns=now, outcome=reason, steps=index,
                                    actual=actual, peak_error=peak, duration_ns=now-start))
                    return row
                continue
        for n,v in group.items():
            if clock()-min(r["received_ns"] for r in row.values()) > FRESH:
                raise ValueError("Expired group")
            if reason is None and stop():
                reason = "interrupted"
                break
            write(n,v)
            goals[n] = v
        last = clock()
        quiet_since = None
        if reason is None and index == len(frames):
            reason = "endpoint"
    raise RuntimeError("No verified unloaded pulse rest")


def experience(trace):
    """Compact measurements, including incomplete trials. Never return a replay target."""
    plan = next((e for e in trace if e.get("phase") == "plan"), None)
    if not plan:
        return None
    result = next((e for e in trace if e.get("phase") == "pulse"), {})
    rows = [e for e in trace if "gripper" in e and "load_raw" in e["gripper"]]
    joints = {}
    for n, d in plan["delta"].items():
        samples = [r[n] for r in rows]
        if samples:
            joints[n] = dict(start=plan["origin"][n], requested=d,
                             measured=samples[-1]["position_counts"]-plan["origin"][n],
                             peak_error=max(abs(v["goal_counts"]-v["position_counts"]) for v in samples),
                             peak_current_raw=max(v["current_raw"] for v in samples),
                             peak_temperature_c=max(v["temperature_c"] for v in samples),
                             peak_load_raw=max(v["load_raw"] & 1023 for v in samples))
    return dict(version=1, identity=trace[0]["identity"], utc_ns=trace[0]["utc_ns"],
                pace=plan["pace"], payload="empty", joints=joints,
                outcome=result.get("outcome","incomplete"), duration_ns=result.get("duration_ns"),
                release_verified=any(e.get("phase")=="passive" for e in trace))
