"""Private powered bench plant. All values from snapshot are scorer truth."""

import mujoco as mj
import numpy as np

from ..twin.profile import (CENTER, DIRECTION, TICKS, ZERO_DEG, bench_model,
                            bounds_deg, model_angles_deg)
from ..twin.transmission import STIFFNESS, Transmission


# New synthetic pose, rounded into the saved encoder frame. Never a bench replay.
START_DEG = np.array([0., -15., 15., 0., 0., 20.])
CONDITIONS = ('baseline', 'backlash', 'flex', 'timing', 'combined')
OFF = int(mj.mjtDisableBit.mjDSBL_ACTUATION)


class Plant:
    def __init__(self, condition='baseline', flank=1):
        if condition not in CONDITIONS or type(flank) is not int or flank not in (-1, 1):
            raise ValueError('Unknown mechanical condition or flank')
        self.condition = condition
        self.flank = flank
        self.reference = bench_model()
        self.limits_deg = bounds_deg(self.reference)
        transmission = Transmission(self.reference,
                                    backlash=condition in ('backlash', 'combined'),
                                    flex=condition in ('flex', 'combined'))
        self.model = transmission.model
        self.motors = transmission.motors
        self.play = transmission.play
        self.springs = transmission.springs
        self.data = mj.MjData(self.model)
        counts = np.rint(CENTER + (START_DEG - ZERO_DEG) / (360 / TICKS * DIRECTION)).astype(int)
        start = model_angles_deg(self.reference, counts)
        self.start_counts = counts.tolist()
        self.goals_deg = start.copy()
        self.data.qpos[self.motors] = np.radians(start)
        if self.play:
            self.data.qpos[self.play] = flank * self.model.jnt_range[self.play, 1]
        if self.springs:
            for _ in range(8):
                mj.mj_forward(self.model, self.data)
                equilibrium = -self.data.qfrc_bias[self.springs] / STIFFNESS
                if np.max(np.abs(equilibrium - self.data.qpos[self.springs])) < 1e-10:
                    break
                self.data.qpos[self.springs] = equilibrium
            else:
                raise ValueError('Spring preload failed')
            self.data.qacc_warmstart[:] = 0
        self.model.opt.disableflags &= ~OFF
        self.powered = True
        self.data.ctrl[:] = np.radians(start)
        mj.mj_forward(self.model, self.data)
        if self.data.ncon or not self.snapshot()['in_range']:
            raise ValueError('Synthetic start is in contact or outside shared limits')

    def cut_power(self):
        self.powered = False
        self.model.opt.disableflags |= OFF

    def step(self, goals_deg=None):
        if goals_deg is not None and self.powered:
            values = np.asarray(goals_deg)
            if values.shape != (6,) or not np.issubdtype(values.dtype, np.number) or not np.isfinite(values).all():
                raise ValueError('Expected six finite motor targets in degrees')
            if np.any(values < self.limits_deg[:, 0]) or np.any(values > self.limits_deg[:, 1]):
                raise ValueError('Motor target outside shared limits')
            self.goals_deg = values.astype(float).copy()
            self.data.ctrl[:] = np.radians(self.goals_deg)
        mj.mj_step(self.model, self.data)
        mj.mj_forward(self.model, self.data)

    def snapshot(self):
        d = self.data
        motor = np.degrees(d.qpos[self.motors])
        link = motor.copy()
        speed = np.degrees(d.qvel[self.motors]).copy()
        for indices in (self.play, self.springs):
            if indices:
                link[1:3] += np.degrees(d.qpos[indices])
                speed[1:3] += np.degrees(d.qvel[indices])
        contacts = [[self.model.geom(i).name for i in c.geom] for c in d.contact]
        finite = all(np.isfinite(values).all() for values in (d.qpos, d.qvel, motor, link, speed, d.site('gripperframe').xpos))
        within = bool(finite and np.all(motor >= self.limits_deg[:, 0]) and np.all(motor <= self.limits_deg[:, 1]) and np.all(link >= self.limits_deg[:, 0]) and np.all(link <= self.limits_deg[:, 1]))
        return {'motors_deg': motor.tolist(), 'links_deg': link.tolist(),
                'speeds_deg_s': speed.tolist(),
                'tool_mm': (d.site('gripperframe').xpos * 1000).tolist(),
                'contacts': contacts, 'in_range': within,
                'warning': bool(not finite or np.any(d.warning.number))}
