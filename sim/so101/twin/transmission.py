"""Private MuJoCo variants with unobserved deflection after the two encoders."""

import xml.etree.ElementTree as ET

import mujoco as mj
import numpy as np

from .gravity_fit import JOINTS, MOVING_READS, OFF, STEPS_PER_READ, passive_copy
from .profile import bench_xml, bounds_deg


NAMES = ("shoulder_lift", "elbow_flex")
FLEX_DEG_PER_NM = .5
STIFFNESS = 1 / np.radians(FLEX_DEG_PER_NM)
STEPS = MOVING_READS * STEPS_PER_READ


def _variant(backlash, flex):
    """Coaxial hinges in series. Link rotation is the sum of all angles on that body."""
    root = bench_xml()
    for name in NAMES:
        body = root.find(f".//worldbody//joint[@name='{name}']/..")
        motor = body.find(f"joint[@name='{name}']")
        if backlash:
            # Use the upstream play class. Tighten its soft stops for the 2 ms step.
            ET.SubElement(body, "joint", name=name + "_play", axis=motor.get("axis"),
                          solreflimit=".004 1", solimplimit=".99 .99 .001",
                          **{"class": "backlash"})
        if flex:
            ET.SubElement(body, "joint", name=name + "_flex", axis=motor.get("axis"),
                          stiffness=str(STIFFNESS), damping=".6", armature=".001",
                          frictionloss="0", limited="false")
    model = mj.MjModel.from_xml_string(ET.tostring(root, encoding="unicode"))
    model.opt.disableflags |= OFF
    return model


class Transmission:
    """Generate dense motor-side trajectories from passive, contact-free releases."""

    def __init__(self, bench, *, backlash=False, flex=False):
        model = _variant(backlash, flex) if backlash or flex else passive_copy(bench)
        self.model = model
        self.motors = model.actuator_trnid[:, 0].copy()
        self.play = [model.joint(name + "_play").id for name in NAMES] if backlash else []
        self.springs = [model.joint(name + "_flex").id for name in NAMES] if flex else []
        if (model.nq != model.nv or model.nq != 6 + len(self.play) + len(self.springs)
                or model.opt.timestep != .002 or list(self.motors[JOINTS]) !=
                [model.joint(name).id for name in NAMES]):
            raise ValueError("Expected a 2 ms hinge model with the original six motors")

    def _release(self, pose, flanks):
        """Hold motor angles fixed, preload springs against gravity, then release."""
        model = self.model
        data = mj.MjData(model)
        data.qpos[self.motors] = np.radians(pose)
        if self.play:
            data.qpos[self.play] = flanks * model.jnt_range[self.play, 1]
        if self.springs:
            for _ in range(8):
                mj.mj_forward(model, data)
                equilibrium = -data.qfrc_bias[self.springs] / STIFFNESS
                if np.max(np.abs(equilibrium - data.qpos[self.springs])) < 1e-10:
                    break
                data.qpos[self.springs] = equilibrium
            else:
                raise ValueError("Spring preload failed to converge")
            data.qacc_warmstart[:] = 0

        states = np.empty((STEPS + 1, model.nq))
        for step in range(STEPS):
            states[step] = data.qpos
            mj.mj_step(model, data)
            if data.ncon:
                raise ValueError("Contact during release")
        states[-1] = data.qpos
        mj.mj_forward(model, data)
        if data.ncon or np.any(data.warning.number) or not np.isfinite(states).all():
            raise ValueError("Invalid release trajectory")
        return np.degrees(states)

    def simulate(self, varied, initial_deg, zero_deg, flanks):
        """Return motor and link degrees at 2 ms intervals and peak deflections."""
        model = self.model
        if not model.opt.disableflags & OFF or not varied.opt.disableflags & OFF:
            raise ValueError("Expected disabled actuators")
        if (initial_deg.shape != (len(flanks), 6) or not len(flanks)
                or not np.isfinite(initial_deg).all() or flanks.shape != (len(flanks), 2)
                or not np.isin(flanks, [-1, 1]).all()):
            raise ValueError("Expected finite six-angle poses and two initial flank signs")
        # Extra hinges shift the motor indices, so copy each change by motor order.
        model.dof_damping[self.motors] = varied.dof_damping
        model.dof_frictionloss[self.motors] = varied.dof_frictionloss
        model.opt.gravity[:] = varied.opt.gravity
        states = np.stack([self._release(pose, sides)
                           for pose, sides in zip(initial_deg, flanks, strict=True)])
        motors = states[:, :, self.motors]
        links = motors.copy()
        peaks = {}
        for key, indices in (("play", self.play), ("flex", self.springs)):
            if indices:
                relative = states[:, :, indices]
                links[:, :, JOINTS] += relative
                peaks[key] = np.abs(relative).max(axis=(0, 1))
        limits = bounds_deg(varied, zero_deg)
        for angles in (motors, links):
            if np.any(angles < limits[:, 0]) or np.any(angles > limits[:, 1]):
                raise ValueError("Motor or link crossed the shared range")
        return motors, links, peaks
