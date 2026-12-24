"""Pi isolated wrist flex interruption with UTC-correlated encoder trace."""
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


def send(port, address, value):
    if not ((address in SET and SET[address][1] == value)
            or (address == 42 and 903 <= value <= 3192)
            or (address == 40 and value == 0)):
        raise ValueError("Invalid wrist write")
    data = value.to_bytes(1 if address in (40, 41) else 2, "little")
    body = bytes([4, 3+len(data), 3, address])+data
    packet = b'\xff\xff'+body+bytes([so101_read._checksum(body)])
    if port.in_waiting or port.write(packet) != len(packet):
        raise RuntimeError("Ambiguous bus")
    if so101_read._read_exact(port, 6) != bytes.fromhex("ffff040200f9") or port.in_waiting:
        raise RuntimeError("Bad wrist ACK")


def verify_release(arm, before, samples):
    result = assess(arm, samples)
    if result["issues"]:
        raise RuntimeError("Release feedback: " + ", ".join(result["issues"]))
    for name, position in result["measured_counts"].items():
        if position != before[name]["position_counts"]:
            raise RuntimeError(f"{name}: displacement across release")
    return result["measured_counts"]


def trial(port, log, execute, segments=0):
    arm = so101.reference()

    def read():
        sample = so101_observe.collect(port, arm)
        log.append(sample)
        return sample

    def write(addr, value):
        log.append(dict(ns=clock(), address=addr, value=value))
        send(port, addr, value)

    samples = [read()]
    while clock()-samples[0][AXIS]["received_ns"] < 230000000:
        samples.append(read())
    hold = Hold(arm, samples, clock(), {AXIS: dict(SET.values())}, isolated=AXIS)
    print(hold.origin, samples[-1][AXIS], flush=True)
    if not execute:
        return
    scan = segments > 0
    if not 0 <= segments <= 5 or hold.origin[AXIS] + max(1, segments) * 18 > 3192:
        raise ValueError("Insufficient margin")
    for addr, (key, value) in SET.items():
        if samples[-1][AXIS][key] == value:
            continue
        hold.watchdog(clock())
        write(addr, value)
        row = read()[AXIS]
        if row[key] != value or row["torque"] or row["position_counts"] != hold.origin[AXIS]:
            raise RuntimeError("Setup mismatch")
    stable = [read()]
    while clock()-stable[0][AXIS]["received_ns"] < 230000000:
        stable.append(read())
    fresh = Hold(arm, stable, clock(), {AXIS: dict(SET.values())}, isolated=AXIS)
    if fresh.origin != hold.origin or any(stable[-1][AXIS][k] != v for k,v in SET.values()):
        raise RuntimeError("Pose or settings changed during setup")
    hold = fresh
    hold.watchdog(clock())
    try:
        write(42, hold.origin[AXIS])
        while hold.state != "stopped":
            group = hold.update(read(), clock())
            if group:
                write(42, group[AXIS])
            if hold.state == "holding":
                if segments:
                    hold.request_group({AXIS: 18}, clock())
                    segments -= 1
                elif scan:
                    hold.stop(clock())
                else:
                    hold.request_interruption({AXIS: 18}, clock())
        evidence = hold.stop_evidence(clock())
        log.append(dict(stop=evidence))
        if not scan and AXIS not in evidence["interrupted_joints"]:
            raise RuntimeError("No measured wrist interruption")
        print(evidence)
    finally:
        write(40, 0)
        start = clock()
        released = []
        while clock()-start < 350000000:
            released.append(read())
            row = released[-1][AXIS]
            if row["torque"] or row["fault"]:
                raise RuntimeError("Check wrist release")
        print("Released", verify_release(arm, hold.last, released))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--segments", type=int, choices=range(6), default=0,
                        help="18-count scan legs ending at rest. Zero runs an interruption trial.")
    args = parser.parse_args()
    folder = Path.home()/".local/state/northstar"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    trace = [dict(utc_ns=time.time_ns(), ns=clock(), arm="so101-bench-01")]
    try:
        with so101_pi_read.open_adapter(args.port) as stream:
            trial(stream, trace, args.execute, args.segments)
    finally:
        (folder/f"trial-{trace[0]['utc_ns']}.json").write_text(json.dumps(trace))
