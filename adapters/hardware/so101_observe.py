"""One Pi camera frame bracketed by addressed servo READs. No actuator writes."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import tempfile
import time

from . import so101, so101_pi_read, so101_read
from .so101_control import TOL


def summarize(arm, samples):
    """Rebase the local position estimate only. Preserve actual hardware goals."""
    issues, goals, pose = [], {}, {}
    for name in so101.JOINTS:
        rows = [sample[name] for sample in samples]
        positions = [r["position_counts"] for r in rows]
        last = rows[-1]
        goal = last["goal_counts"]
        for r in rows:
            for problem in so101.inspect_joint(arm, name, r, allow_unset=True):
                issues.append(f"{name}: {problem}")
            if not (105 <= r["voltage_decivolts"] <= 130 and 5 <= r["temperature_c"] <= 45
                    and abs(r["temperature_c"] - rows[0]["temperature_c"]) <= 5
                    and r["current_raw"] < 100):
                issues.append(f"{name}: abnormal telemetry")
            if any(r[k] != last[k] for k in so101.RAM):
                issues.append(f"{name}: changed settings")
        if max(positions) - min(positions) > 1:
            issues.append(f"{name}: pose changed across capture")
        if goal == 0 and len(set(positions)) != 1:
            issues.append(f"{name}: position changed with unset goal")
        pose[name] = positions[-1]
        gap = goal - positions[-1] if goal else None
        goals[name] = dict(stored_counts=goal, gap_counts=gap,
                           state="unset" if not goal else "stale" if abs(gap) > TOL else "aligned")
    return dict(motion_permitted=False, frame=arm["frame"], arm_id=arm["arm_id"],
                measured_counts=pose, planning_origin_counts=None if issues else pose.copy(),
                goals=goals, issues=sorted(set(issues)))


def collect(stream, arm):
    rows = {}
    for name in so101.JOINTS:
        raw = so101_read.read_servo(stream, arm["joints"][name]["id"])
        rows[name] = dict(so101.decode(raw), received_ns=time.monotonic_ns())
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    args = parser.parse_args()
    arm = so101.reference()
    root = Path.home() / ".local/state/northstar"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=root, prefix="observation-"))
    image = folder / "frame.jpg"
    utc = datetime.now(timezone.utc).isoformat()
    with so101_pi_read.open_adapter(args.port) as stream:
        samples = [collect(stream, arm) for _ in range(3)]
        before = time.monotonic_ns()
        subprocess.run(["rpicam-still", "-n", "-t", "850", "--width", "640",
                        "--height", "480", "-o", str(image)], timeout=6, check=True)
        after = time.monotonic_ns()
        samples.extend(collect(stream, arm) for _ in range(3))
    result = dict(summarize(arm, samples), started_utc=utc, camera_window_ns=[before, after],
                  camera_frame=str(image), clock="Pi monotonic", visual_target_verified=False)
    (folder / "observation.json").write_text(json.dumps(dict(result, samples=samples)))
    print(json.dumps(result))
    return int(bool(result["issues"]))


if __name__ == "__main__":
    raise SystemExit(main())
