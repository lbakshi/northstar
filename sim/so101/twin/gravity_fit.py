"""Estimate two joint zero errors from timed, passive encoder motion in simulation."""

import copy

import mujoco as mj
import numpy as np

from .profile import COUNT_LIMITS, DIRECTION, TICKS, model_angles_deg


REST_READS = 41
MOVING_READS = 50
STEPS_PER_READ = 5
TICK_DEG = 360 / TICKS
JOINTS = slice(1, 3)  # shoulder lift and elbow flex
OFF = int(mj.mjtDisableBit.mjDSBL_ACTUATION)


def passive_copy(bench):
    """Keep the estimator, trace generator and powered benchmark independent."""
    if not np.isclose(bench.opt.timestep, .002) or bench.opt.disableflags:
        raise ValueError("Expected the original 2 ms bench dynamics")
    model = copy.copy(bench)
    model.opt.disableflags |= OFF
    return model


def scale_gripper(model, scale):
    """Change mass and inertia together at the same center of mass, in a private model."""
    body = model.body("gripper").id
    model.body_mass[body] *= scale
    model.body_inertia[body] *= scale
    mj.mj_setConst(model, mj.MjData(model))


def passive_motion(model, initial_deg):
    """Simulate half a second from rest. Abort the entire case on contact or limit crossing."""
    if not model.opt.disableflags & OFF:
        raise ValueError("Expected disabled actuators")
    data = mj.MjData(model)
    data.qpos[:] = np.radians(initial_deg)
    steps = MOVING_READS * STEPS_PER_READ
    states = np.empty((steps + 1, 6))
    for i in range(steps):
        states[i] = data.qpos
        mj.mj_step(model, data)
        if data.ncon:
            raise ValueError("Contact during passive trace")
    states[-1] = data.qpos
    mj.mj_forward(model, data)
    if data.ncon or np.any(data.warning.number) or not np.isfinite(states).all():
        raise ValueError("Invalid passive trace")
    if np.any(states < model.jnt_range[:, 0]) or np.any(states > model.jnt_range[:, 1]):
        raise ValueError("Joint limit crossed during passive trace")
    return np.degrees(states[STEPS_PER_READ::STEPS_PER_READ])


def _features(displacement):
    # An unknown fraction of the first tick shifts every displacement together.
    # Downweight the mean by half while retaining the full change over time.
    return (displacement - .5 * displacement.mean(axis=0)).ravel()


class GravityFit:
    """Only the nominal dynamics and integer count histories are available here."""

    def __init__(self, bench):
        self._model = passive_copy(bench)
        self._lighter = passive_copy(bench)
        self._heavier = passive_copy(bench)
        scale_gripper(self._lighter, .99)
        scale_gripper(self._heavier, 1.01)
        self._templates = {}

    def _template(self, start):
        key = tuple(start)
        if key in self._templates:
            return self._templates[key]
        model = self._model
        q0 = model_angles_deg(model, start)
        damping = model.dof_damping[JOINTS].copy()
        friction = model.dof_frictionloss[JOINTS].copy()
        gravity = model.opt.gravity.copy()

        def response(params):
            initial = q0.copy()
            initial[JOINTS] += params[:2]
            model.dof_damping[JOINTS] = damping * (1 + params[2:4])
            model.dof_frictionloss[JOINTS] = friction * (1 + params[4:6])
            model.opt.gravity[:] = gravity
            model.opt.gravity[:2] += np.radians(params[6:]) * np.linalg.norm(gravity)
            return _features((passive_motion(model, initial) - initial)[:, JOINTS])

        # Local numerical derivatives at nominal parameters. No scored offsets
        # or measured output positions are used to build these columns.
        try:
            baseline = response(np.zeros(8))
            columns = []
            for delta in np.diag([.25, .25, .01, .01, .02, .02, .25, .25]):
                columns.append((response(delta) - response(-delta)) / (2 * delta.sum()))
        finally:
            model.dof_damping[JOINTS] = damping
            model.dof_frictionloss[JOINTS] = friction
            model.opt.gravity[:] = gravity
        changes = passive_motion(self._heavier, q0) - passive_motion(self._lighter, q0)
        columns.append(_features(changes[:, JOINTS]) / .02)
        self._templates[key] = baseline, np.column_stack(columns)
        return self._templates[key]

    def estimate(self, readings):
        """Fit zeros alone, with drag and gravity direction, and with gripper mass."""
        values = np.asarray(readings)
        if (values.ndim != 3 or values.shape[1:] != (REST_READS + MOVING_READS, 6)
                or values.shape[0] < 4 or values.dtype.kind not in "iu"):
            raise ValueError("Expected at least four integer encoder histories of shape (91, 6)")
        if np.any(values < COUNT_LIMITS[:, 0]) or np.any(values > COUNT_LIMITS[:, 1]):
            raise ValueError("Encoder history outside saved limits")
        rest = values[:, :REST_READS].astype(float)
        moving = values[:, REST_READS:].astype(float)
        span = np.ptp(rest, axis=1)
        if span.max() > 4:
            raise ValueError("Initial encoder readings are not stationary")
        # Both extremes of bounded ±2 tick noise uniquely locate the resting count.
        starts = np.rint(np.where(span == 4, rest.min(axis=1) + 2, rest.mean(axis=1))).astype(int)
        if len(np.unique(starts[:, JOINTS], axis=0)) < 4 or np.ptp(moving[:, :, JOINTS], axis=1).max() <= 4:
            raise ValueError("Insufficient distinct moving traces to identify both zeros")
        if np.ptp(starts[:, 0]) * TICK_DEG < 90:
            raise ValueError("Need multiple pan headings to distinguish tilt from joint zero")
        residuals, matrices = [], []
        for initial, trace in zip(starts, moving, strict=True):
            nominal, design = self._template(initial)
            observed = _features((trace - initial)[:, JOINTS] * (TICK_DEG * DIRECTION[JOINTS]))
            residuals.append(observed - nominal)
            matrices.append(design)
        design = np.vstack(matrices)
        residuals = np.concatenate(residuals)
        fit, _, rank, _ = np.linalg.lstsq(design, residuals, rcond=1e-6)
        if rank != design.shape[1]:
            raise ValueError("Unobservable calibration with these dynamics")
        fixed = np.linalg.lstsq(design[:, :2], residuals, rcond=None)[0]
        drag = np.linalg.lstsq(design[:, :8], residuals, rcond=None)[0]
        return {"fixed_dynamics_deg": fixed, "fitted_dynamics_deg": drag[:2],
                "fitted_mass_deg": fit[:2], "gripper_mass_fraction": fit[8],
                "damping_fraction": fit[2:4], "friction_fraction": fit[4:6],
                "gravity_tilt_deg": fit[6:8]}
