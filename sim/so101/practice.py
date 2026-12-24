"""Camera-free articulation practice on the upright, fixed-base SO-101."""

import argparse
import json
import math
from pathlib import Path
import sys

import mujoco as mj
import numpy as np


MODEL = Path(__file__).resolve().parents[1] / "skyarm/upstream/arm.xml"
JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper")
RATE_DEG_S = 60
SETTLE_S = 0.3

# Exercise each actuator in isolation before coordinating all six.
EXERCISES = [
    ("Pan", {"shoulder_pan": 25}),
    ("Lift", {"shoulder_lift": -25}),
    ("Bend elbow", {"elbow_flex": 40}),
    ("Flex wrist", {"wrist_flex": -35}),
    ("Roll wrist", {"wrist_roll": 40}),
    ("Open gripper", {"gripper": 32}),
    ("Reach high", dict(zip(JOINTS, [-25, -30, -5, -20, -30, 20], strict=True))),
    ("Reach low", dict(zip(JOINTS, [-20, 18, -5, 12, -10, 10], strict=True))),
    ("Return to neutral", dict.fromkeys(JOINTS, 0)),
]


def named(degrees):
    return dict(zip(JOINTS, degrees.round(5).tolist(), strict=True))


class Arm:
    def __init__(self, *, model=None):
        self.model = mj.MjModel.from_xml_path(str(MODEL)) if model is None else model
        self.data = mj.MjData(self.model)
        self.model_name = self.model.names.split(b"\0", 1)[0].decode()
        # The upstream model uses one position actuator per hinge in joint order.
        for i, name in enumerate(JOINTS):
            joint = self.model.joint(name)
            actuator = self.model.actuator(name)
            if (joint.id, joint.qposadr[0], joint.dofadr[0], actuator.id, actuator.trnid[0]) != (i,) * 5:
                raise ValueError(f"Unexpected SO-101 model layout for {name}")
        # Only advertise millidegree targets inside both sets of model limits.
        joint = np.degrees(self.model.jnt_range)
        ctrl = np.degrees(self.model.actuator_ctrlrange)
        low = np.ceil(np.maximum(joint[:, 0], ctrl[:, 0]) * 1000) / 1000
        high = np.floor(np.minimum(joint[:, 1], ctrl[:, 1]) * 1000) / 1000
        self.limits = dict(zip(JOINTS, np.column_stack((low, high)).tolist(), strict=True))
        self.reset()

    def reset(self):
        mj.mj_resetData(self.model, self.data)
        mj.mj_forward(self.model, self.data)

    def observe(self):
        d = self.data
        target = np.degrees(d.ctrl)
        actual = np.degrees(d.qpos)
        speed = np.degrees(d.qvel)
        error = target - actual
        site = d.site("gripperframe")
        quat = np.empty(4)
        mj.mju_mat2Quat(quat, site.xmat)
        return {
            "ok": True, "simulation": True, "arm_id": "so101-bench-01",
            "model": self.model_name,
            "mujoco": mj.__version__, "time_s": round(d.time, 6),
            "target_deg": named(target), "actual_deg": named(actual), "error_deg": named(error),
            "speed_deg_s": named(speed),
            "reached": bool(max(abs(error)) <= 0.25 and max(abs(speed)) <= 1),
            "contacts": [
                [self.model.body(self.model.geom_bodyid[g]).name for g in c.geom]
                for c in d.contact
            ],
            "tool_mm": (1000 * site.xpos).round(3).tolist(),
            "tool_quat_wxyz": quat.round(7).tolist(),
        }

    def targets(self, degrees, relative):
        if not isinstance(degrees, dict) or not degrees:
            raise ValueError("deg must map one or more joint names to degrees")
        goal = np.degrees(self.data.ctrl).round(12)
        for name, value in degrees.items():
            if name not in self.limits:
                raise ValueError(f"Unknown SO-101 joint: {name}")
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f"{name} requires a finite number in degrees")
            i = JOINTS.index(name)
            angle = round(float(goal[i]) + value, 12) if relative else value
            low, high = self.limits[name]
            if not low <= angle <= high:
                raise ValueError(f"{name} target outside [{low}, {high}] degrees")
            goal[i] = angle
        return np.radians(goal)

    def move(self, goal, observer=None):
        d = self.data
        start = d.ctrl.copy()
        delta = goal - start
        dt = self.model.opt.timestep
        # Cubic smoothstep has a peak slope of 1.5. All joints finish together.
        seconds = max(0.25, 1.5 * max(abs(np.degrees(delta))) / RATE_DEG_S)
        steps = math.ceil(seconds / dt)
        for i in range(1, steps + 1):
            t = i / steps
            d.ctrl[:] = start + delta * (t * t * (3 - 2 * t))
            mj.mj_step(self.model, d)
            if observer is not None:
                observer("ramp")
        settle_steps = math.ceil(SETTLE_S / dt)
        if observer is None:
            mj.mj_step(self.model, d, nstep=settle_steps)
        else:
            for _ in range(settle_steps):
                mj.mj_step(self.model, d)
                observer("settling")
        # Refresh the site transform at the final integrated joint angles.
        mj.mj_forward(self.model, d)
        if observer is not None:
            observer("endpoint")

    def command(self, request, observer=None):
        if not isinstance(request, dict):
            raise ValueError("Expected a JSON object")
        op = request.get("op")
        if op in ("move", "nudge") and request.keys() == {"op", "deg"}:
            self.move(self.targets(request["deg"], relative=op == "nudge"), observer=observer)
        elif request == {"op": "reset"}:
            self.reset()
            if observer is not None:
                observer("reset")
        elif request != {"op": "observe"}:
            raise ValueError("Use observe or reset, or send move or nudge with deg")
        elif observer is not None:
            observer("observe")
        result = self.observe()
        if op in ("observe", "reset"):
            result["limits_deg"] = self.limits
        return result


def unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate field or joint name")
    return obj


def session(arm):
    for line in sys.stdin:
        try:
            response = arm.command(json.loads(line, object_pairs_hook=unique_keys))
        except (ValueError, OverflowError, RecursionError) as exc:
            response = {"ok": False, "simulation": True, "error": str(exc)}
        print(json.dumps(response, allow_nan=False), flush=True)


def demo(arm):
    for label, degrees in EXERCISES:
        result = arm.command({"op": "move", "deg": degrees})
        print(json.dumps({"exercise": label, **result}, allow_nan=False), flush=True)
        if not result["reached"] or result["contacts"]:
            sys.exit(f"Stopped at {label}. Inspect measured error and contacts.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["session", "demo"],
                        help="Read JSON lines from stdin or run nine built-in exercises")
    args = parser.parse_args()
    if args.mode == "session":
        session(Arm())
    else:
        demo(Arm())
