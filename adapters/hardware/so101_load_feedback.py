"""Read-only six-axis startup and load feedback. Historical travel is not a stopping bound."""
import argparse
import json
from adapters.hardware import so101, so101_observe, so101_pi_read
from adapters.hardware.so101_control import FRESH_S, QUIET_S, MAX_LAG


def assess(arm, samples):
    if len(samples) < 2:
        raise ValueError("Need a feedback window")
    result = so101_observe.summarize(arm, samples)
    issues = set(result["issues"])
    axes = {}
    drops = {d["joint"]: abs(d["trigger_to_rest_counts"])
             for d in arm["physical_evidence"]["drops_after_torque_release"]}
    for name in so101.JOINTS:
        rows = [sample[name] for sample in samples]
        times = [r["received_ns"] for r in rows]
        gaps = [b-a for a, b in zip(times, times[1:])]
        if min(gaps) <= 0 or max(gaps) > FRESH_S * 1e9:
            issues.add(f"{name}: discontinuous feedback")
        if times[-1] - times[0] < QUIET_S * 1e9:
            issues.add(f"{name}: insufficient observation time")
        if any(r["torque"] or r["moving"] or r["speed_raw"] for r in rows):
            issues.add(f"{name}: not at passive rest")
        positions = [r["position_counts"] for r in rows]
        joint = arm["joints"][name]
        room = min(min(positions)-joint["range_min"], joint["range_max"]-max(positions))
        axes[name] = dict(peak_gap_ms=max(gaps)/1e6, drift_counts=max(positions)-min(positions),
                          nearest_limit_counts=room,
                          window_ms=(times[-1]-times[0])/1e6)
        if name in drops:
            axes[name]["margin_after_historical_excursion_counts"] = room-drops[name]
        if len(set(positions)) != 1 or any(r["goal_time_raw"] for r in rows):
            issues.add(f"{name}: unstable origin or timed goal")
        if room < MAX_LAG:
            issues.add(f"{name}: insufficient range margin")
    if min(r["received_ns"] for r in samples[-1].values()) <= max(
            r["received_ns"] for r in samples[0].values()):
        issues.add("Overlapping startup endpoints")
    for sample in samples:
        stamps = [r["received_ns"] for r in sample.values()]
        if max(stamps)-min(stamps) > FRESH_S*1e9:
            issues.add("Incoherent six-axis sample")
    result.update(axes=axes, issues=sorted(issues), motion_permitted=False)
    if issues:
        result["planning_origin_counts"] = None
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    arm = so101.reference()
    with so101_pi_read.open_adapter(parser.parse_args().port) as stream:
        samples = [so101_observe.collect(stream, arm) for _ in range(40)]
    report = assess(arm, samples)
    print(json.dumps(report))
    raise SystemExit(int(bool(report["issues"])))
