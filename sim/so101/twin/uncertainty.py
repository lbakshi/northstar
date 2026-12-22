"""Seeded, simulation-only SO-101 encoder and gravity sensitivity study.

All perturbation sizes here are assumptions, not calibration measurements.
"""

import mujoco as mj
import numpy as np

from sim.so101.practice import JOINTS
from sim.so101.twin.profile import CENTER, DIRECTION, TICKS


TICKS_PER_DEG = TICKS / 360.0
JOINT_COUNT = len(JOINTS)
HALF_PLAY = 6


def _tool_mm(model, data, angles_deg):
    data.qpos[:] = np.radians(angles_deg)
    data.qvel[:] = 0
    mj.mj_forward(model, data)
    return data.site("gripperframe").xpos.copy() * 1000


def _summary(errors_mm):
    values = np.asarray(errors_mm, dtype=float)
    within = int(np.count_nonzero(values <= 5))
    return {
        "count": len(values),
        "median_mm": float(np.median(values)),
        "p95_mm": float(np.percentile(values, 95)),
        "worst_mm": float(np.max(values)),
        "within_5mm_count": within,
        "within_5mm_fraction": within / len(values),
    }


def _reversal(model, pose):
    """Synthetic elbow play. The output stays still until the other flank engages."""
    index = JOINTS.index("elbow_flex")
    data = mj.MjData(model)
    output = 0
    rows = []
    for tick in [*range(19), *range(17, -19, -1)]:
        output = int(np.clip(output, tick - HALF_PLAY, tick + HALF_PLAY))
        motor = pose.copy()
        link = pose.copy()
        motor[index] += tick / TICKS_PER_DEG
        link[index] += output / TICKS_PER_DEG
        estimate = _tool_mm(model, data, motor)
        actual = _tool_mm(model, data, link)
        rows.append({"motor_delta_ticks": tick, "link_delta_ticks": output,
                     "tool_error_mm": float(np.linalg.norm(actual - estimate))})
    return {"joint": JOINTS[index], "start_deg": pose.tolist(), "samples": rows}


def _validate(model, bounds_deg, zero_deg, samples, seed):
    if not isinstance(model, mj.MjModel) or model.nq != JOINT_COUNT or model.nu != JOINT_COUNT:
        raise ValueError("Expected a six-joint, six-actuator MuJoCo model")
    if model.opt.timestep <= 0 or not np.isclose(model.opt.timestep, 0.002):
        raise ValueError("Expected the upright model with 0.002 s timestep")
    model.site("gripperframe")
    bench = model.geom("bench")
    if bench.type != mj.mjtGeom.mjGEOM_PLANE or not np.isclose(bench.pos[2], 0):
        raise ValueError("Expected a bench plane at world z=0")
    for index, name in enumerate(JOINTS):
        joint = model.joint(name)
        actuator = model.actuator(name)
        if (joint.id, joint.qposadr[0], actuator.id, actuator.trnid[0]) != (index,) * 4:
            raise ValueError(f"Unexpected joint or actuator layout: {name}")
    bounds = np.asarray(bounds_deg, dtype=float)
    zero = np.asarray(zero_deg, dtype=float)
    if bounds.shape != (JOINT_COUNT, 2) or zero.shape != (JOINT_COUNT,):
        raise ValueError("Expected bounds (6, 2) and zero (6,)")
    if not np.isfinite(bounds).all() or not np.isfinite(zero).all():
        raise ValueError("Bounds and zero must be finite")
    if type(samples) is not int or not 1 <= samples <= 100000:
        raise ValueError("samples must be an integer from 1 to 100000")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    count_endpoints = zero[:, None] + DIRECTION[:, None] * (
        np.array([0, TICKS - 1]) - CENTER) / TICKS_PER_DEG
    count_low = count_endpoints.min(axis=1)
    count_high = count_endpoints.max(axis=1)
    low = np.maximum.reduce((bounds[:, 0], np.degrees(model.jnt_range[:, 0]),
                             np.degrees(model.actuator_ctrlrange[:, 0]), count_low))
    high = np.minimum.reduce((bounds[:, 1], np.degrees(model.jnt_range[:, 1]),
                              np.degrees(model.actuator_ctrlrange[:, 1]), count_high))
    # Include a half tick for rounding in addition to the 19 ticks of perturbations.
    margin = (11 + 2 + HALF_PLAY + 0.5) / TICKS_PER_DEG
    low += margin
    high -= margin
    if np.any(low >= high):
        raise ValueError("No safe interior after intersecting model and count limits")
    return low, high, zero


def uncertainty_study(model, bounds_deg, zero_deg, samples=2048, seed=101):
    """Compare paired synthetic tool-position estimates and gravity tracking.

    Coordinates are gripperframe XYZ in world frame, millimeters. Input model is
    left unchanged. No physical encoder readings or actuator commands are used.
    """
    low, high, zero = _validate(model, bounds_deg, zero_deg, samples, seed)
    rng = np.random.default_rng(seed)
    data = mj.MjData(model)
    poses = []
    attempts = 0
    while len(poses) < samples and attempts < samples * 100:
        attempts += 1
        pose = rng.uniform(low, high)
        xyz = _tool_mm(model, data, pose)
        if xyz[2] < 60 or data.ncon:
            continue
        poses.append((pose, xyz))
    if len(poses) < samples:
        raise ValueError("Insufficient contact-free reachable poses in supplied bounds")

    cases = {key: [] for key in ("quantization", "shoulder_reference", "count_noise",
                                 "reversal_play", "combined")}
    for true_deg, true_xyz in poses:
        counts = np.rint(CENTER + (true_deg - zero) * TICKS_PER_DEG / DIRECTION)
        base = zero + DIRECTION * (counts - CENTER) / TICKS_PER_DEG
        reference = base.copy()
        reference[1] += DIRECTION[1] * 11 / TICKS_PER_DEG
        noise = base + DIRECTION * rng.integers(-2, 3, JOINT_COUNT) / TICKS_PER_DEG
        # Sample either fully engaged flank. _reversal separately tracks a change in direction.
        play = base + DIRECTION * rng.choice((-HALF_PLAY, HALF_PLAY), JOINT_COUNT) / TICKS_PER_DEG
        combined = reference + (noise - base) + (play - base)
        for key, estimate in (("quantization", base), ("shoulder_reference", reference),
                              ("count_noise", noise), ("reversal_play", play),
                              ("combined", combined)):
            cases[key].append(float(np.linalg.norm(_tool_mm(model, data, estimate) - true_xyz)))

    # Common position controls and identical initial states; only gravity differs.
    dynamic_count = min(12, samples)
    dynamic = {"gravity_on": [], "gravity_off": []}
    contact_steps = {key: 0 for key in dynamic}
    poses_with_contact = {key: 0 for key in dynamic}
    original_gravity = model.opt.gravity.copy()
    try:
        for pose, commanded in poses[:dynamic_count]:
            target = np.radians(pose)
            for key, gravity in (("gravity_on", original_gravity), ("gravity_off", np.zeros(3))):
                model.opt.gravity[:] = gravity
                mj.mj_resetData(model, data)
                data.qpos[:] = target
                data.ctrl[:] = target
                mj.mj_forward(model, data)
                contacted = bool(data.ncon)
                for _ in range(100):
                    mj.mj_step(model, data)
                    mj.mj_forward(model, data)
                    if data.ncon:
                        contact_steps[key] += 1
                        contacted = True
                if np.any(data.warning.number):
                    raise ValueError("MuJoCo warning during gravity comparison")
                poses_with_contact[key] += int(contacted)
                achieved = data.site("gripperframe").xpos.copy() * 1000
                dynamic[key].append(float(np.linalg.norm(achieved - commanded)))
    finally:
        model.opt.gravity[:] = original_gravity

    return {
        "simulation": True,
        "seed": seed,
        "requested_samples": samples,
        "accepted_samples": len(poses),
        "rejected_candidates": attempts - len(poses),
        "joint_order": list(JOINTS),
        "tool_frame": "gripperframe XYZ in world frame, mm",
        "evidence": "Synthetic assumptions in MuJoCo. Physical tool errors are unknown.",
        "assumptions": {
            "center_count": CENTER, "ticks_per_revolution": TICKS,
            "count_signs": DIRECTION.tolist(),
            "shoulder_reference_ticks": 11,
            "count_noise_ticks_uniform_integer": [-2, 2],
            "reversal_play_ticks_directional": [-HALF_PLAY, HALF_PLAY],
            "contact_clearance_min_tool_z_mm": 60,
            "dynamic_duration_s": 100 * model.opt.timestep,
            "dynamic_pose_count": dynamic_count,
        },
        "effective_sampling_bounds_deg": np.column_stack((low, high)).tolist(),
        "estimation_error": {key: _summary(value) for key, value in cases.items()},
        "quasistatic_reversal": _reversal(model, poses[0][0]),
        "dynamic_tracking_error": {
            key: {**_summary(value), "contact_steps": contact_steps[key],
                  "poses_with_contact": poses_with_contact[key]}
            for key, value in dynamic.items()},
    }
