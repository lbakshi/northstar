"""Northstar SO-101 physical observations. Default offline, no actuator commands."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
import tempfile
import time

from . import so101_read


HERE = Path(__file__).resolve().parent
DESCRIPTION = HERE / "so101-northstar-v1.json"
CALIBRATION = HERE.parents[1] / "docs/so101/northstar-2026-12-21.reference.json"
OBSERVATIONS = HERE / "Saved/observations"
JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper")
SAMPLES = 3
RAM = ("goal_counts", "goal_time_raw", "speed_setting_raw", "acceleration", "torque_limit_raw")


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return result


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def reference():
    arm = load(DESCRIPTION)
    if hashlib.sha256(CALIBRATION.read_bytes()).hexdigest() != arm["calibration_sha256"]:
        raise ValueError("Calibration file differs from the recorded reference")
    joints = load(CALIBRATION)
    if set(joints) != set(JOINTS):
        raise ValueError("Expected all six joints")
    for index, name in enumerate(JOINTS, 1):
        joint = joints[name]
        low, high = arm["manual_sweep"]["observed_min_max_counts"][name]
        margin = 57 if name == "wrist_roll" else 34
        if (joint["id"] != index or joint["drive_mode"] != 0
                or not 0 <= low < high < arm["counts_per_turn"]
                or (low + margin, high - margin) != (joint["range_min"], joint["range_max"])):
            raise ValueError(f"{name}: inconsistent profile")
    return dict(arm, joints=joints)


def audit_sweep(path, arm):
    """Reproduce the published travel from the original, pre-calibration CSV only."""
    sweep = arm["manual_sweep"]
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sweep["csv_sha256"]:
        raise ValueError("Expected the original Northstar sweep, before calibration")
    traces = {name: [] for name in JOINTS}
    times = []
    turn = arm["counts_per_turn"]
    for row in csv.reader(data.decode("ascii").splitlines()):
        if len(row) != 1 + len(JOINTS):
            raise ValueError("Expected time and six encoder counts")
        stamp = float(row[0])
        if not math.isfinite(stamp) or stamp < 0 or (times and stamp <= times[-1]):
            raise ValueError("Invalid sweep time")
        times.append(stamp)
        for name, value in zip(JOINTS, row[1:]):
            raw = int(value)
            if not 0 <= raw < turn:
                raise ValueError(f"{name}: invalid raw count")
            centered = (raw + sweep["original_offset_counts"] - arm["joints"][name]["homing_offset"]) % turn
            trace = traces[name]
            if trace and abs(centered - trace[-1]) >= turn // 2:
                raise ValueError(f"{name}: ambiguous wrap in centered trace")
            trace.append(centered)
    if not times:
        raise ValueError("Empty sweep")
    measured = {name: [min(trace), max(trace)] for name, trace in traces.items()}
    if (len(times) != sweep["samples_per_joint"] or round(times[-1] - times[0], 3) != sweep["duration_s"]
            or measured != sweep["observed_min_max_counts"]):
        raise ValueError("Sweep differs from recorded measurements")
    return dict(identity(arm), kind="historical-sweep", motion_permitted=False, **sweep)


def signed(value, bit):
    if value >= 2 << bit:
        raise ValueError("Invalid sign-magnitude encoding")
    return -(value ^ (1 << bit)) if value & (1 << bit) else value


def temperature_ok(celsius):
    """Northstar operating window. React to each sample, including brief excursions."""
    # Single-sample screening remains stricter than the C018 shutdown boundary.
    return 5 <= celsius < 60


def decode(data):
    """STS3215 register image. Keep the speed and current readings in servo units."""
    if len(data) != so101_read.REGISTER_COUNT:
        raise ValueError("Incomplete register image")

    def word(offset):
        return int.from_bytes(data[offset:offset + 2], "little")

    # Other configuration bytes from the original 0–39 backup, excluding reserved
    # byte 2 and the identity, mode, offset and limits checked individually below.
    settings = hashlib.sha256(data[7:9] + data[13:31] + data[34:40]).hexdigest()
    return dict(firmware=list(data[:2]), model_number=word(3), id=data[5], baud_code=data[6],
                settings_sha256=settings,
                range_min=word(9), range_max=word(11), homing_offset=signed(word(31), 11),
                phase_raw=data[18], operating_mode=data[33], torque=data[40], acceleration=data[41],
                goal_counts=signed(word(42), 15), goal_time_raw=word(44), speed_setting_raw=word(46),
                torque_limit_raw=word(48), locked=data[55], position_counts=signed(word(56), 15),
                speed_raw=signed(word(58), 15), voltage_decivolts=data[62], temperature_c=data[63],
                pending_write=data[64], fault=data[65], moving=data[66], current_raw=word(69))


def inspect_joint(arm, name, reading, *, allow_unset=False):
    expected = arm["joints"][name]
    required = {k: expected[k] for k in ("id", "range_min", "range_max", "homing_offset")}
    required.update({k: arm[k] for k in ("model_number", "firmware", "operating_mode", "settings_sha256")})
    required.update(baud_code=0, torque=0, locked=1, fault=0, pending_write=0, moving=0, speed_raw=0)
    problems = [f"{k}: expected {v}, observed {reading[k]}" for k, v in required.items()
                if reading[k] != v]
    if not expected["range_min"] <= reading["position_counts"] <= expected["range_max"]:
        problems.append("position_counts outside saved limits")
    goal = reading["goal_counts"]
    if not expected["range_min"] <= goal <= expected["range_max"]:
        if not (allow_unset and goal == 0 and reading["torque"] == 0
                and reading["goal_time_raw"] == 0):
            problems.append("goal_counts outside saved limits")
    return problems


def identity(arm):
    return {key: arm[key] for key in ("arm_id", "version", "frame", "calibration_sha256", "settings_sha256")}


def capture(stream, arm):
    """Take three consecutive sweeps. Timing is host receipt time, not servo time."""
    result = dict(identity(arm), kind="physical-observation", motion_permitted=False,
                  captured_utc=datetime.now(timezone.utc).isoformat(), samples=[], issues=[])
    start = time.monotonic_ns()
    for _ in range(SAMPLES):
        sample = {}
        result["samples"].append(sample)
        for name in JOINTS:
            try:
                reading = decode(so101_read.read_servo(stream, arm["joints"][name]["id"]))
            except KeyboardInterrupt:
                result["issues"] = [f"{name}: operator interrupted the read"]
                return result
            except (OSError, RuntimeError, ValueError) as exc:
                result["issues"] = [f"{name}: {exc}"]
                return result
            reading["elapsed_ns"] = time.monotonic_ns() - start
            sample[name] = reading
            problems = inspect_joint(arm, name, reading, allow_unset=True)
            for field in RAM:
                if reading[field] != result["samples"][0][name][field]:
                    problems.append(f"{field} changed during read")
            if (reading["goal_counts"] == 0 and reading["position_counts"]
                    != result["samples"][0][name]["position_counts"]):
                problems.append("position_counts changed with unset goal")
            if problems:
                result["issues"] = [f"{name}: {p}" for p in problems]
                return result
    return result


def check_record(record, arm):
    if (record.get("motion_permitted") is not False or type(record.get("version")) is not int
            or identity(record) != identity(arm)):
        raise ValueError("Unexpected observation identity or permission")
    captured = datetime.fromisoformat(record["captured_utc"])
    if captured.utcoffset() != timezone.utc.utcoffset(None):
        raise ValueError("Expected UTC capture time")
    return captured


def flags(joints):
    result = dict(goal_differs_from_median=[k for k in JOINTS if joints[k]["goal_minus_median_counts"]],
                  position_varied=[k for k in JOINTS if joints[k]["spread_counts"]])
    unset = [k for k in JOINTS if joints[k]["goal_minus_median_counts"] is None]
    if unset:
        result["unset_goals"] = unset
    return result


def summarize(observation, arm):
    """Learn a stationary reference from measurements, never a target for replay."""
    check_record(observation, arm)
    if observation.get("kind") != "physical-observation" or observation.get("issues") != []:
        raise ValueError("Unusable observation, check issues")
    samples = observation["samples"]
    if not isinstance(samples, list) or len(samples) != SAMPLES:
        raise ValueError("Incomplete set of sweeps")
    fields = set(decode(bytes(so101_read.REGISTER_COUNT))) | {"elapsed_ns"}
    numbers = fields - {"firmware", "settings_sha256"}
    last = -1
    for sample in samples:
        if set(sample) != set(JOINTS):
            raise ValueError("Incomplete set of joints")
        for name in JOINTS:
            row = sample[name]
            if (set(row) != fields or any(type(row[k]) is not int for k in numbers)
                    or any(type(v) is not int for v in row["firmware"])
                    or inspect_joint(arm, name, row, allow_unset=True)):
                raise ValueError(f"Invalid reading for {name}")
            if row["elapsed_ns"] <= last:
                raise ValueError("Repeated or unordered receipt time")
            last = row["elapsed_ns"]
    joints = {}
    for name in JOINTS:
        rows = [sample[name] for sample in samples]
        positions = [r["position_counts"] for r in rows]
        settings = {field: rows[0][field] for field in RAM}
        if any(r[key] != value for r in rows for key, value in settings.items()):
            raise ValueError(f"{name}: volatile settings changed during read")
        if settings["goal_counts"] == 0 and len(set(positions)) != 1:
            raise ValueError(f"{name}: position changed with unset goal")
        middle = statistics.median(positions)
        joints[name] = dict(median_counts=middle, spread_counts=max(positions) - min(positions),
                            goal_minus_median_counts=(None if settings["goal_counts"] == 0 else
                                                      settings["goal_counts"] - middle), ram=settings)
    result = dict(identity(arm), kind="observed-pose", motion_permitted=False, historical_only=True,
                  captured_utc=observation["captured_utc"], review=flags(joints), joints=joints)
    check_pose(result, arm)
    return result


def check_pose(pose, arm):
    """A reviewed summary can travel between Macs without its local raw samples."""
    captured = check_record(pose, arm)
    if (pose["kind"] != "observed-pose" or pose.get("historical_only") is not True
            or set(pose["joints"]) != set(JOINTS) or pose.get("review") != flags(pose["joints"])):
        raise ValueError("Expected a complete pose summary")
    for name, joint in pose["joints"].items():
        ram = joint["ram"]
        low, high = (arm["joints"][name][k] for k in ("range_min", "range_max"))
        median = joint["median_counts"]
        gap = joint["goal_minus_median_counts"]
        spread = joint["spread_counts"]
        if (set(ram) != set(RAM)
                or any(type(n) is not int for n in (median, spread, *ram.values()))
                or not low <= median <= high or not 0 <= spread <= high - low
                or not ((ram["goal_counts"] == 0 and ram["goal_time_raw"] == 0 and gap is None
                         and spread == 0)
                        or (low <= ram["goal_counts"] <= high and type(gap) is int
                            and gap == ram["goal_counts"] - median))
                or not 0 <= ram["acceleration"] <= 255
                or any(not 0 <= value <= 65535 for value in ram.values())):
            raise ValueError(f"{name}: invalid pose summary")
    return captured


def compare(first, second, arm):
    """Compare reviewed summaries or reprocess raw captures. Never authorize motion."""
    a, b = (summarize(item, arm) if item["kind"] == "physical-observation" else item
            for item in (first, second))
    first_time, second_time = check_pose(a, arm), check_pose(b, arm)
    if first_time == second_time:
        raise ValueError("Expected independent observations")
    differences = {}
    for name in JOINTS:
        left, right = a["joints"][name], b["joints"][name]
        differences[name] = dict(
            change_counts=right["median_counts"] - left["median_counts"],
            spread_counts=[left["spread_counts"], right["spread_counts"]],
            goal_gaps_counts=[left["goal_minus_median_counts"], right["goal_minus_median_counts"]],
            changed_settings={k: [left["ram"][k], right["ram"][k]] for k in RAM
                              if left["ram"][k] != right["ram"][k]})
    return dict(identity(arm), kind="observation-comparison", motion_permitted=False,
                historical_only=True, second_minus_first_s=(second_time - first_time).total_seconds(),
                review=[a["review"], b["review"]],
                timestamps_utc=[a["captured_utc"], b["captured_utc"]], joints=differences)


def observe(port, arm, *, training=False):
    """Save each approved read separately. Leave partial results local on failure."""
    OBSERVATIONS.mkdir(parents=True, exist_ok=True)
    with so101_read.open_port(port, arm["baud"]) as stream:
        result = capture(stream, arm)
    stamp = datetime.fromisoformat(result["captured_utc"]).strftime("%Y%m%dT%H%M%SZ")
    directory = Path(tempfile.mkdtemp(prefix=stamp + "-", dir=OBSERVATIONS))
    print(f"Local observation folder: {directory}", file=sys.stderr)
    pose = None
    if not result["issues"]:
        try:
            pose = summarize(result, arm)
        except ValueError as exc:
            result["issues"] = [str(exc)]
    (directory / "capture.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    if pose is not None:
        result["summary"] = pose
        (directory / "pose.json").write_text(json.dumps(pose, indent=2, allow_nan=False) + "\n")
    if training:
        from . import so101_training

        result["publication"] = so101_training.finish(directory, arm)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("reference", help="Read recorded evidence offline (default)")
    commands.add_parser("audit-sweep", help="Recheck the original archive offline").add_argument(
        "csv", type=Path)
    commands.add_parser("ports", help="List macOS USB callout names without opening them")
    for command, description in (
        ("diagnose", "Check all six connected IDs once, including those after a timeout"),
        ("observe", "Read the supported arm for a local diagnostic only"),
        ("train", "Stationary read with automatic ledger and playbook publication"),
    ):
        live = commands.add_parser(command, allow_abbrev=False, help=description)
        live.add_argument("--port", required=True, action="append" if command == "diagnose" else "store")
        live.add_argument("--supported", action="store_true", required=True)
        live.add_argument("--approve-read", action="store_true", required=True)
        if command == "diagnose":
            live.add_argument("--original-arm", action="store_true", required=True,
                              help="Confirm the original calibrated Northstar follower")
            live.add_argument("--clear", action="store_true", required=True,
                              help="Confirm independent support and clear workspace")
            live.add_argument("--json", action="store_true", help="Print the local report as JSON")
    commands.add_parser("sync-lessons", help="Retry pending training updates without a device")
    review = commands.add_parser("record-lesson", help="Publish a reviewed session finding from JSON on stdin")
    review.add_argument("session")
    commands.add_parser("summarize", help="Extract a reviewable pose offline").add_argument(
        "capture", type=Path)
    comparison = commands.add_parser("compare", help="Compare two historical records offline")
    comparison.add_argument("first", type=Path)
    comparison.add_argument("second", type=Path)
    args = parser.parse_args(argv)
    arm = reference()
    if args.command == "audit-sweep":
        result = audit_sweep(args.csv, arm)
    elif args.command == "ports":
        result = {"usb_callout_candidates": so101_read.usb_ports(), "motion_permitted": False}
    elif args.command == "diagnose":
        from . import so101_diagnose

        if len(args.port) != 1:
            parser.error("Confirm exactly one diagnostic port")
        return so101_diagnose.run(args.port[0], arm, as_json=args.json)
    elif args.command in ("observe", "train"):
        result = observe(args.port, arm, training=args.command == "train")
    elif args.command in ("sync-lessons", "record-lesson"):
        from . import so101_training

        if args.command == "record-lesson":
            note = json.load(sys.stdin, object_pairs_hook=unique)
            result = so101_training.add_review(OBSERVATIONS, arm, args.session, note)
        else:
            result = so101_training.sync(OBSERVATIONS, arm)
    elif args.command == "summarize":
        result = summarize(load(args.capture), arm)
    elif args.command == "compare":
        result = compare(load(args.first), load(args.second), arm)
    else:
        result = dict(arm, kind="historical-reference", motion_permitted=False)
    print(json.dumps(result, indent=2, allow_nan=False))
    if result.get("publication", result).get("state") == "pending":
        return 3
    return 1 if result.get("issues") else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ImportError, OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError) as exc:
        sys.exit(f"Observation unavailable. No motion authorized. {exc}")
