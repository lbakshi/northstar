"""Restore the local measured elbow goal after a latched support check."""
import time
from . import so101, so101_observe, so101_read
from .so101_hold import FRESH
from .so101_wrist_trial import SET, _packet

ELBOW = "elbow_flex"


def validate(arm, row, origin, goal, prev, now, axis=ELBOW, travel=0):
    for n in so101.JOINTS:
        v = row[n]
        expected = goal if n == axis else origin[n]
        if (so101.inspect_joint(arm, n, dict(v, torque=0, speed_raw=0, moving=0))
                or v["torque"] != 1 or v["goal_counts"] != expected or v["goal_time_raw"]
                or any(v[k] != x for k,x in SET.values())
                or not 105 <= v["voltage_decivolts"] <= 130
                or v["current_raw"] >= 100 or abs(v["speed_raw"]) >= 200
                or not so101.temperature_ok(v["temperature_c"])
                or not 0 <= now-v["received_ns"] <= FRESH
                or abs(v["position_counts"]-expected) > (8 if n == "shoulder_lift" else 6)
                or abs(v["position_counts"]-origin[n]) > (6 + travel if n == axis else 0)
                or (n != axis and (v["speed_raw"] or v["moving"]))):
            raise ValueError(f"{n}: unexpected feedback")
        if prev and (not 0 < v["received_ns"]-prev[n]["received_ns"] <= FRESH
                     or abs(v["position_counts"]-prev[n]["position_counts"]) > 2):
            raise ValueError(f"{n}: discontinuity")


def restore(port, log, passive, clock=time.monotonic_ns):
    arm = so101.reference()
    goal = None
    prev = None
    start = clock()
    quiet = None
    while clock()-start < 3_000_000_000:
        row = so101_observe.collect(port, arm)
        log.append(row)
        now = clock()
        elbow = row[ELBOW]
        if goal is None:
            goal = elbow["goal_counts"]
            if not 0 <= goal-passive[ELBOW] <= 2:
                raise ValueError("Not the interrupted outward step")
        validate(arm, row, passive, goal, prev, now)
        if (elbow["moving"] or elbow["speed_raw"] or not prev
                or elbow["position_counts"] != prev[ELBOW]["position_counts"]):
            quiet = None
        elif quiet is None:
            quiet = now
        elif now-quiet >= 350_000_000:
            if goal == passive[ELBOW]:
                return row
            if elbow["position_counts"] < passive[ELBOW]:
                raise ValueError("Already past origin")
            goal -= 1
            log.append(dict(ns=now, axis=ELBOW, address=42, value=goal))
            _packet(port, 42, goal, ELBOW)
            quiet = None
        prev = row
    raise RuntimeError("Return deadline")


def measured(port, arm, clock):
    rows = {}
    for n in so101.JOINTS:
        raw = so101_read.read_servo(port, arm["joints"][n]["id"])
        rows[n] = dict(so101.decode(raw), received_ns=clock(),
                       load_raw=int.from_bytes(raw[60:62], "little"))
    return rows


def advance(port, log, origin, axis, counts, clock=time.monotonic_ns):
    """Empty jaws only. Progress, settle, remove lead and check unloaded rest."""
    if axis not in ("shoulder_lift", ELBOW) or type(counts) is not int or not 1 <= counts <= 18:
        raise ValueError("Invalid approach")
    arm = so101.reference()
    initial = goal = origin[axis]
    target = initial + counts
    if target + 6 > arm["joints"][axis]["range_max"] - 5:
        raise ValueError("No stopping margin")
    previous = None
    start = clock()
    last_write = start
    quiet = anchor = None
    unloaded = 0
    phase = "advance"
    while clock() - start < 9_000_000_000:
        row = measured(port, arm, clock)
        log.append(row)
        now = clock()
        validate(arm, row, origin, goal, previous, now, axis, counts)
        r = row[axis]
        pos = r["position_counts"]
        if not initial-2 <= pos <= target+5:
            raise ValueError("Outside approach corridor")
        if r["moving"] or r["speed_raw"] or not previous or previous[axis]["position_counts"] != pos:
            quiet = None
            unloaded = 0
        elif quiet is None:
            quiet = now
        previous = row
        if phase == "advance":
            if pos >= target or goal >= target:
                phase = "settle"
                quiet = None
                continue
            if now-last_write < 60_000_000 or r["moving"] or r["speed_raw"]:
                continue
            if goal+1-pos > (8 if axis == "shoulder_lift" else 5):
                if now-last_write > 400_000_000:
                    phase = "settle"
                    quiet = None
                continue
            goal += 1
        else:
            if anchor is not None and pos != anchor:
                raise ValueError("Displacement while removing lead")
            if quiet is None or now-quiet < 350_000_000:
                continue
            anchor = pos
            if goal == pos:
                if any(v["load_raw"] or v["current_raw"] > 3 for v in row.values()):
                    unloaded = 0
                    continue
                unloaded += 1
                if unloaded == 180:
                    return row
                continue
            goal += 1 if pos > goal else -1
            quiet = None
        log.append(dict(ns=now, axis=axis, address=42, value=goal))
        _packet(port, 42, goal, axis)
        last_write = clock()
    raise RuntimeError("No verified unloaded rest")
