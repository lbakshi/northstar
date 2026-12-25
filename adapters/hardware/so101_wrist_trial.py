"""Pi isolated view scans and interruption tests with UTC-correlated encoder trace."""
import argparse
import json
import time
from pathlib import Path
from . import so101, so101_read, so101_observe, so101_pi_read
from .so101_hold import Hold
from .so101_load_feedback import assess

AXIS = "wrist_flex"
SET = {48: ("torque_limit_raw", 80), 46: ("speed_setting_raw", 42), 41: ("acceleration", 1)}
clock = time.monotonic_ns


VIEW_AXES = (AXIS, "shoulder_pan", "wrist_roll", "gripper")
LOAD_AXES = ("shoulder_lift", "elbow_flex")
VIEW_JOINTS = so101.reference()["joints"]


def send(port, address, value, axis=AXIS):
    if axis not in VIEW_AXES:
        raise ValueError("Not a view axis")
    _packet(port, address, value, axis)


def _packet(port, address, value, axis):
    joint = VIEW_JOINTS[axis]
    motor = joint["id"]
    if not ((address in SET and SET[address][1] == value)
            or (address == 42 and joint["range_min"] + 5 <= value <= joint["range_max"] - 5)
            or (address == 40 and value == 0)):
        raise ValueError("Invalid wrist write")
    data = value.to_bytes(1 if address in (40, 41) else 2, "little")
    _write_ack(port, motor, address, data)


def _write_ack(port, motor, address, data):
    body = bytes([motor, 3+len(data), 3, address])+data
    packet = b'\xff\xff'+body+bytes([so101_read._checksum(body)])
    if port.in_waiting or port.write(packet) != len(packet):
        raise RuntimeError("Ambiguous bus")
    if so101_read._read_exact(port, 6) != bytes([255, 255, motor, 2, 0, 253-motor]) or port.in_waiting:
        raise RuntimeError("Bad wrist ACK")


def stationary_write(port, axis, addr, value, origin):
    if axis not in LOAD_AXES or (addr == 42 and value != origin[axis]):
        raise ValueError("Only the measured unloaded starting pose is permitted")
    _packet(port, addr, value, axis)


def verify_release(arm, before, samples):
    result = assess(arm, samples)
    if result["issues"]:
        raise RuntimeError("Release feedback: " + ", ".join(result["issues"]))
    for name, position in result["measured_counts"].items():
        if position != before[name]["position_counts"]:
            raise RuntimeError(f"{name}: displacement across release")
    return result["measured_counts"]


def trial(port, log, execute, segments=0, axis=AXIS, direction=1):
    arm = so101.reference()

    stationary = axis in LOAD_AXES
    if (stationary and segments) or axis not in VIEW_AXES + LOAD_AXES or direction not in (-1, 1):
        raise ValueError("Invalid view request")
    joint = arm["joints"][axis]
    step = 18 * direction

    def read():
        sample = so101_observe.collect(port, arm)
        log.append(sample)
        return sample

    def write(addr, value):
        log.append(dict(ns=clock(), axis=axis, address=addr, value=value))
        if stationary:
            stationary_write(port, axis, addr, value, hold.origin)
        else:
            send(port, addr, value, axis)

    samples = [read()]
    while clock()-samples[0][axis]["received_ns"] < 230000000:
        samples.append(read())
    hold = Hold(arm, samples, clock(), {axis: dict(SET.values())}, isolated=axis)
    print(hold.origin, samples[-1][axis], flush=True)
    if not execute:
        return
    scan = segments > 0 or stationary
    target = hold.origin[axis] + (0 if stationary else max(1, segments) * step)
    if not (0 <= segments <= 5 and joint["range_min"] + 5 <= target <= joint["range_max"] - 5):
        raise ValueError("Insufficient margin")
    for addr, (key, value) in SET.items():
        if samples[-1][axis][key] == value:
            continue
        hold.watchdog(clock())
        write(addr, value)
        row = read()[axis]
        if row[key] != value or row["torque"] or row["position_counts"] != hold.origin[axis]:
            raise RuntimeError("Setup mismatch")
    stable = [read()]
    while clock()-stable[0][axis]["received_ns"] < 230000000:
        stable.append(read())
    fresh = Hold(arm, stable, clock(), {axis: dict(SET.values())}, isolated=axis)
    if fresh.origin != hold.origin or any(stable[-1][axis][k] != v for k,v in SET.values()):
        raise RuntimeError("Pose or settings changed during setup")
    hold = fresh
    hold.watchdog(clock())
    try:
        write(42, hold.origin[axis])
        # ID 1 is read first. Allow the same engagement latency as ID 4.
        if axis == "shoulder_pan" or stationary:
            time.sleep(.003)
        while hold.state != "stopped":
            group = hold.update(read(), clock())
            if scan and not group:
                group = hold.trim_scan(clock())
            if group:
                write(42, group[axis])
            if hold.state == "holding":
                if segments:
                    hold.request_group({axis: step}, clock())
                    segments -= 1
                elif scan:
                    hold.stop(clock())
                else:
                    hold.request_interruption({axis: step}, clock())
        evidence = hold.stop_evidence(clock())
        log.append(dict(stop=evidence))
        if not scan and axis not in evidence["interrupted_joints"]:
            raise RuntimeError("No measured wrist interruption")
        print(evidence)
    finally:
        write(40, 0)
        start = clock()
        released = []
        while clock()-start < 350000000:
            released.append(read())
            row = released[-1][axis]
            if row["torque"] or row["fault"]:
                raise RuntimeError("Check wrist release")
        print("Released", verify_release(arm, hold.last, released))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--segments", type=int, choices=range(6), default=0,
                        help="18-count scan legs ending at rest. Zero runs an interruption trial.")
    parser.add_argument("--axis", choices=VIEW_AXES + LOAD_AXES, default=AXIS)
    parser.add_argument("--direction", type=int, choices=(-1, 1), default=1)
    args = parser.parse_args()
    folder = Path.home()/".local/state/northstar"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    trace = [dict(utc_ns=time.time_ns(), ns=clock(), arm="so101-bench-01")]
    try:
        with so101_pi_read.open_adapter(args.port) as stream:
            trial(stream, trace, args.execute, args.segments, args.axis, args.direction)
    finally:
        (folder/f"trial-{trace[0]['utc_ns']}.json").write_text(json.dumps(trace))
