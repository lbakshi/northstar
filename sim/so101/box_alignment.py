"""Synthetic overhead landmarks and a wrist-only correction. No device mode."""

import argparse
import json
from math import cos, hypot, isfinite, radians, sin

from adapters.hardware import so101, so101_control
from interfaces.commands.so101 import Request
from interfaces.observations.so101_box import measure
from sim.so101.serial_bus import Bus


def _project(center, points, degrees):
    a = radians(degrees)
    return [[center[0] + x * cos(a) - y * sin(a), center[1] + x * sin(a) + y * cos(a)]
            for x, y in points]


def _frame(bus, zero, angle_deg, direction, shift_px):
    # Only the synthetic camera sees the simulated plant's current count.
    # Assume a fixed overhead view and a wrist axis normal to the image plane.
    count = int.from_bytes(bus.images[5][56:58], "little")
    jaw = direction * (count - zero) * 360 / bus.arm["counts_per_turn"]
    return dict(arm_id=bus.arm["arm_id"], captured_ms=round(bus.now() * 1000),
                size_px=[640, 480],
                tips_px=_project((320, 240), [(-75, 0), (75, 0)], jaw),
                lid_px=_project((320 + shift_px, 240),
                                [(-55, -30), (-55, 30), (55, 30), (55, -30)], angle_deg))


def rehearse(angle_deg=3.1, *, direction=1, shift_px=0, deadband_counts=1):
    """Only a newly measured projection can trigger the second simulated step."""
    if not isfinite(angle_deg) or not -90 <= angle_deg <= 90 or direction not in (-1, 1):
        raise ValueError("Expected a finite projected angle from -90 through 90 degrees")
    arm = so101.reference()
    bus = Bus(arm, deadband_counts=deadband_counts)
    zero = int.from_bytes(bus.images[5][56:58], "little")
    report = dict(simulation=True, motion_permitted=False, arm_id=arm["arm_id"],
                  frame="synthetic_overhead_px", observations=[], steps=[], result="step-limit")
    last = None
    for _ in range(3):
        observation = measure(_frame(bus, zero, angle_deg, direction, shift_px))
        report["observations"].append(observation)
        error = observation["angle_error_deg"]
        if last and observation["captured_ms"] <= last["captured_ms"]:
            report["result"] = "stale-view"
        elif not observation["brackets_projection"] or hypot(*observation["center_error_px"]) > 2:
            report["result"] = "needs-repositioning"
        elif abs(error) <= .25:
            report["result"] = "aligned-in-image"
        elif last and abs(error) >= abs(last["angle_error_deg"]):
            report["result"] = "no-improvement"
        elif abs(error) > 4 or abs(error) < 1:
            report["result"] = "outside-step-range"
        elif len(report["steps"]) == 2:
            break
        else:
            request = Request("wrist_roll", "step", max(-2., min(2., error)))
            record = so101_control.capture(arm, request, simulation=True)
            session = so101_control.Session(bus, arm, request, record, now=bus.now, sleep=bus.sleep)
            session.run(lambda _: True)
            report["steps"].append({k: record[k] for k in
                                    ("delta_deg", "displacement_counts", "reason", "release")})
            if record["outcome"] != "complete" or record["release"] != "verified-off":
                report["result"] = "controller-stopped"
                break
            last = observation
            continue
        break
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--angle-deg", type=float, default=3.1)
    args = parser.parse_args()
    result = rehearse(args.angle_deg)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(0 if result["result"] == "aligned-in-image" else 1)
