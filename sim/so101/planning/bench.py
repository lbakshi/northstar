"""Private upright SO-101 scene. Distances are millimetres outside MuJoCo."""
from dataclasses import dataclass
import json
from math import ceil, isfinite
from pathlib import Path
import xml.etree.ElementTree as ET

import mujoco as mj
import numpy as np

from ..practice import Arm
from ..twin.profile import bench_xml, bounds_deg

PROFILE = json.loads(Path(__file__).with_name("bench-v1.json").read_text())


@dataclass(frozen=True)
class Post:
    x_mm: float
    y_mm: float
    radius_mm: float
    height_mm: float

    def __post_init__(self):
        if (any(type(n) not in (int, float) or not isfinite(n)
                for n in (self.x_mm, self.y_mm, self.radius_mm, self.height_mm))
                or self.radius_mm <= 0 or self.height_mm <= 0):
            raise ValueError("Expected finite post coordinates and positive dimensions")


def model_for(posts, *, padded=False):
    tree = bench_xml()
    world = tree.find("worldbody")
    world.find("geom[@name='bench']").set("rgba", ".19 .24 .31 1")
    # The stock fixed base has visual meshes only. Check those against
    # returning links, excluding its attached pan assembly.
    for geom in world.findall("body[@name='base']/geom"):
        geom.set("contype", "1")
        geom.set("conaffinity", "1")
    ET.SubElement(ET.SubElement(tree, "contact"), "exclude", body1="base", body2="shoulder")
    wrist = PROFILE["wrist"]
    gripper = world.find(f".//body[@name='{wrist['body']}']")

    def metres(key):
        return " ".join(str(v / 1000) for v in wrist[key])

    # Local camera -Z points forward and +Y up, unlike the image coordinates.
    tilt = np.radians(wrist["tilt_deg"])
    ET.SubElement(gripper, "camera", name="wrist", pos=metres("eye_mm"),
                  xyaxes=f"1 0 0 0 {np.cos(tilt)} {-np.sin(tilt)}")
    ET.SubElement(gripper, "geom", name="camera-housing", type="box",
                  size=metres("housing_half_mm"), pos=metres("housing_center_mm"),
                  rgba=".16 .19 .22 1")
    for index, post in enumerate(posts):
        half = post.height_mm / 2000
        ET.SubElement(world, "geom", type="cylinder", name=f"post-{index}",
                      pos=f"{post.x_mm/1000} {post.y_mm/1000} {half}",
                      size=f"{post.radius_mm/1000} {half}", rgba=".94 .22 .09 1")
    model = mj.MjModel.from_xml_string(ET.tostring(tree, encoding="unicode"))
    # Use the margin only in shadow models. A near contact ends a candidate
    # immediately, before it could be helped by a fictitious repulsive force.
    if padded:
        model.geom_margin[:] = PROFILE["clearance_mm"] / 1000
    return model


def describe_contacts(model, data):
    def label(geom):
        return model.geom(geom).name or model.body(model.geom_bodyid[geom]).name
    return sorted({tuple(sorted(map(label, c.geom))) for c in data.contact})


class Bench:
    """A collision checker with scratch state separate from every rollout."""
    def __init__(self, posts):
        posts = tuple(posts)
        self.model = model_for(posts, padded=True)
        self.data = mj.MjData(self.model)
        self.bounds = bounds_deg(self.model)
        self.samples = 0
        # MuJoCo skips static-static pairs, including a post inside the base.
        mj.mj_fwdPosition(self.model, self.data)
        base = self.model.body("base")
        margin = PROFILE["clearance_mm"] / 1000
        for index in range(len(posts)):
            post = self.model.geom(f"post-{index}").id
            for geom in np.flatnonzero(self.model.geom_bodyid == base.id):
                if mj.mj_geomDistance(self.model, self.data, geom, post, margin, None) < margin:
                    raise ValueError("Post overlaps the fixed base or its margin")

    def obstruction(self, start, goal):
        a, b = np.asarray(start, float), np.asarray(goal, float)
        for q in (a, b):
            if (q.shape != (6,) or not np.isfinite(q).all() or
                    np.any(q < self.bounds[:, 0]) or np.any(q > self.bounds[:, 1])):
                raise ValueError("Pose outside joint limits")
        # Bound total angular movement even when several joints turn together.
        n = ceil(np.abs(b - a).sum() / PROFILE["sample_sum_deg"])
        for q in np.linspace(a, b, n + 1):
            self.data.qpos[:] = np.radians(q)
            mj.mj_fwdPosition(self.model, self.data)
            self.samples += 1
            if self.data.ncon:
                return dict(pairs=describe_contacts(self.model, self.data),
                            at_deg=q.round(4).tolist())
            if self.data.warning.number.any():
                raise RuntimeError("MuJoCo warning in collision check")
        return None

    def clear(self, a, b):
        return self.obstruction(a, b) is None


class Stopped(Exception):
    """Stop the current simulation immediately, including during settling."""


def at_start(model, start_deg):
    arm = Arm(model=model)
    arm.data.qpos[:] = arm.data.ctrl[:] = np.radians(start_deg)
    mj.mj_forward(model, arm.data)
    return arm


def rollout(model, route, *, checker=None, sample=None):
    return execute(at_start(model, route[0]), route, checker=checker, sample=sample)


def execute(arm, route, *, checker=None, sample=None, recheck=None):
    """Run with feedback on every integration step. Never expose the scorer to search."""
    model, data = arm.model, arm.data
    limits = np.radians(bounds_deg(model))
    legs = []
    steps = 0
    last_time = data.time

    def verify(phase):
        nonlocal steps, last_time
        if phase in ("ramp", "settling"):
            if not data.time > last_time:
                raise Stopped("stale_feedback")
            last_time = data.time
            steps += 1
            # mj_step integrates qpos after computing the contacts.
            mj.mj_forward(model, data)
        if (data.warning.number.any() or not np.isfinite(data.qpos).all()
                or not np.isfinite(data.qvel).all()):
            raise Stopped("invalid_feedback")
        if np.any(data.qpos < limits[:, 0]) or np.any(data.qpos > limits[:, 1]):
            raise Stopped("joint_limit")
        if data.ncon:
            raise Stopped("contact")
        if sample is not None:
            sample(model, data, phase)

    reason = "reached"
    try:
        verify("start")
        if not np.allclose(np.degrees(data.qpos), route[0], rtol=0, atol=1e-5):
            raise Stopped("start_changed")
        for goal in route[1:]:
            if legs and recheck is not None:
                recheck()
            actual = np.degrees(data.qpos)
            if checker is not None and not checker.clear(actual, goal):
                raise Stopped("path_changed")
            data.ctrl[:] = data.qpos
            before = data.time
            arm.move(np.radians(goal), observer=verify)
            state = arm.observe()
            error = np.max(np.abs(np.degrees(data.qpos) - goal))
            if not state["reached"] or error > .25 or data.time <= before:
                raise Stopped("missed_waypoint")
            legs.append(dict(at_ms=round(data.time * 1000), error_deg=round(float(error), 5),
                             measured_deg=np.degrees(data.qpos).round(5).tolist(),
                             tool_mm=state["tool_mm"]))
    except Stopped as stop:
        reason = str(stop)
    return dict(reason=reason, steps=steps, time_s=round(data.time, 6), legs=legs,
                contacts=describe_contacts(model, data))
