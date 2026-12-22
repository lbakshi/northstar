"""Deterministic, simulation-only fixed-tool wrist motion comparison."""

import math

import mujoco as mj
import numpy as np

from sim.so101.practice import JOINTS


TOOL = "gripperframe"
TARGET_MM = (330.0, 30.0, 285.0)  # Synthetic, unrelated to recorded bench poses.
WRIST_ENDPOINTS_DEG = ((-28.0, 35.0, 22.0), (28.0, -35.0, 8.0))
SETTLE_S = 0.3
MOTION_S = 2.0
KNOTS = 41
RAMP_FRACTION = 0.10


def _tool(model, data):
    mj.mj_forward(model, data)
    return data.site(TOOL).xpos.copy()


def _ik(model, data, target, wrist, bounds, seed):
    """Solve the three positioning joints with a damped tool-site Jacobian."""
    q = np.asarray(seed, dtype=float).copy()
    q[3:] = wrist
    q[:3] = np.clip(q[:3], bounds[:3, 0], bounds[:3, 1])
    jac = np.zeros((3, model.nv))
    for _ in range(200):
        data.qpos[:] = q
        error = target - _tool(model, data)
        if np.linalg.norm(error) < 1e-6:
            return q
        mj.mj_jacSite(model, data, jac, None, model.site(TOOL).id)
        j = jac[:, :3]
        step = j.T @ np.linalg.solve(j @ j.T + 0.00002 * np.eye(3), error)
        q[:3] = np.clip(q[:3] + np.clip(step, -0.12, 0.12), bounds[:3, 0], bounds[:3, 1])
    return None


def _progress(t, timing):
    if timing == "smoothstep":
        return t * t * (3 - 2 * t)
    if timing != "trapezoid":
        raise ValueError("Unknown timing profile")
    # Integrate a unit-area, symmetric trapezoidal velocity profile.
    edge = min(t, 1 - t)
    area = edge**2 / (2 * RAMP_FRACTION) if edge < RAMP_FRACTION else edge - RAMP_FRACTION / 2
    distance = area / (1 - RAMP_FRACTION)
    return distance if t < .5 else 1 - distance


def _simulate(model, path, target, bounds, timing="smoothstep", *, data=None):
    """Return metrics and synchronized joint (rad) and tool (m) samples from t=0."""
    if data is None:
        data = mj.MjData(model)
        data.qpos[:] = path[0]
    data.ctrl[:] = path[0]
    mj.mj_forward(model, data)
    dt = model.opt.timestep
    move_steps = math.ceil(MOTION_S / dt)
    settle_steps = math.ceil(SETTLE_S / dt)
    positions = [data.site(TOOL).xpos.copy()]
    joints = [data.qpos[:6].copy()]
    torques = []
    effort = 0.0
    bench = model.geom("bench").id
    contacts = int(data.ncon > 0)
    bench_contacts = int(any(bench in c.geom for c in data.contact))
    for step in range(move_steps + settle_steps):
        if step < move_steps:
            t = (step + 1) / move_steps
            u = _progress(t, timing) * (len(path) - 1)
            k = min(int(u), len(path) - 2)
            data.ctrl[:] = (1 - (u - k)) * path[k] + (u - k) * path[k + 1]
        else:
            data.ctrl[:] = path[-1]
        speed = data.qvel.copy()
        mj.mj_step(model, data)
        torque = data.qfrc_actuator.copy()
        torques.append(torque)
        effort += float(np.sum(np.abs(torque * (speed + data.qvel) * .5)) * dt)
        # mj_step integrates qpos after evaluating contacts and the site.
        mj.mj_forward(model, data)
        pos = data.site(TOOL).xpos.copy()
        positions.append(pos)
        joints.append(data.qpos[:6].copy())
        contacts += int(data.ncon > 0)
        bench_contacts += int(any(bench in c.geom for c in data.contact))
    if np.any(data.warning.number):
        raise ValueError("MuJoCo warning during motion comparison")
    pos = np.asarray(positions)
    joints = np.asarray(joints)
    travel = np.sum(np.abs(np.diff(joints, axis=0)), axis=0)
    metrics = {
        "max_tool_drift_mm": round(float(np.max(np.linalg.norm(pos - target, axis=1))) * 1000, 3),
        "rms_tool_drift_mm": round(float(np.sqrt(np.mean(np.sum((pos - target) ** 2, axis=1)))) * 1000, 3),
        "joint_travel_deg": np.degrees(travel).round(3).tolist(),
        "total_joint_travel_deg": round(float(np.degrees(travel).sum()), 3),
        "peak_actuator_torque_nm": round(float(np.max(np.abs(torques))), 4),
        "absolute_actuator_work_j": round(effort, 4),
        "duration_s": round((move_steps + settle_steps) * dt, 4),
        "contact_samples": int(contacts),
        "bench_contact_samples": int(bench_contacts),
        "inside_limits": bool(np.all((joints >= bounds[:, 0]) & (joints <= bounds[:, 1]))),
        "min_tool_height_mm": round(float(pos[:, 2].min()) * 1000, 3),
        "settled": bool(max(abs(np.degrees(data.qpos - path[-1]))) <= .25
                        and max(abs(np.degrees(data.qvel))) <= 1),
        "final_tool_mm": (pos[-1] * 1000).round(3).tolist(),
        "final_joint_deg": np.degrees(data.qpos[:6]).round(3).tolist(),
    }
    return metrics, joints, pos


def _wrist_paths(model, bounds_deg, target_mm):
    """Plan the direct and fully corrected joint paths for a fixed tool target."""
    bounds = np.asarray(bounds_deg, dtype=float)
    if bounds.shape != (6, 2) or not np.all(np.isfinite(bounds)) or np.any(bounds[:, 0] >= bounds[:, 1]):
        raise ValueError("bounds_deg must be finite increasing (6,2) limits")
    if model.nq != 6 or model.nu != 6 or model.opt.timestep <= 0:
        raise ValueError("expected the six-actuator upright SO-101 model")
    for i, name in enumerate(JOINTS):
        if model.joint(name).qposadr[0] != i or model.actuator(name).id != i:
            raise ValueError("unexpected joint or actuator layout")
    bounds = np.radians(bounds)
    wrist = np.radians(np.asarray(WRIST_ENDPOINTS_DEG))
    if np.any(wrist < bounds[3:, 0]) or np.any(wrist > bounds[3:, 1]):
        raise ValueError("synthetic wrist endpoints exceed supplied bounds")
    target = np.asarray(target_mm, dtype=float) / 1000
    data = mj.MjData(model)
    starts = (np.zeros(6), np.radians([10, -25, 35, 0, 0, 0]),
              np.radians([-10, 20, -30, 0, 0, 0]))
    endpoints = []
    for w in wrist:
        solutions = [_ik(model, data, target, w, bounds, seed) for seed in starts]
        feasible = [q for q in solutions if q is not None]
        if not feasible:
            raise ValueError("synthetic tool target is infeasible within supplied bounds")
        endpoints.append(min(feasible, key=lambda q: np.sum(np.abs(q[:3]))))
    a, b = endpoints
    fractions = np.linspace(0, 1, KNOTS)
    direct = np.asarray([a + t * (b - a) for t in fractions])
    corrected = direct.copy()
    for k in range(1, KNOTS - 1):
        solved = _ik(model, data, target, direct[k, 3:], bounds, direct[k])
        if solved is None:
            raise ValueError(f"Tool path infeasible at knot {k}")
        corrected[k] = solved
    return direct, corrected


def reach_and_rotate(model, bounds_deg, target_mm):
    """Approach from a common pose, then repeat the 50% correction from the first study."""
    direct, corrected = _wrist_paths(model, bounds_deg, target_mm)
    start = np.radians([0, 0, 0, 0, 0, 22])
    data = mj.MjData(model)
    data.qpos[:] = start
    target = np.asarray(target_mm) / 1000
    bounds = np.radians(bounds_deg)
    approach = _simulate(model, np.array([start, direct[0]]), target, bounds, "trapezoid", data=data)
    wrist = _simulate(model, direct + .5 * (corrected - direct), target, bounds, "trapezoid", data=data)
    return approach, wrist


def compare_motion(model, bounds_deg):
    """Compare interpolation with Jacobian-corrected paths at shared endpoints.

    Returns measured motion, candidate failures, and an explicitly gated choice.
    The work metric integrates absolute actuator torque times joint speed. It is
    a mechanical effort proxy, not electrical energy or hardware validation.
    """
    direct, corrected = _wrist_paths(model, bounds_deg, TARGET_MM)
    bounds = np.radians(bounds_deg)
    target = np.asarray(TARGET_MM) / 1000
    baseline, _, _ = _simulate(model, direct, target, bounds)
    candidates = []
    for timing in ("smoothstep", "trapezoid"):
        for gain in (0.25, 0.5, 0.75, 1.0):
            path = direct + gain * (corrected - direct)
            metrics, _, _ = _simulate(model, path, target, bounds, timing)
            accepted = (metrics["max_tool_drift_mm"] < baseline["max_tool_drift_mm"]
                        and metrics["total_joint_travel_deg"] <= 1.3 * baseline["total_joint_travel_deg"]
                        and metrics["absolute_actuator_work_j"] <= 1.5 * baseline["absolute_actuator_work_j"]
                        and metrics["peak_actuator_torque_nm"] <= 1.25 * baseline["peak_actuator_torque_nm"]
                        and metrics["inside_limits"] and metrics["settled"]
                        and metrics["contact_samples"] == 0)
            candidates.append({"gain": gain, "timing": timing, "accepted": bool(accepted), "metrics": metrics})
    accepted = [c for c in candidates if c.get("accepted")]
    if not accepted:
        raise ValueError("no optimized trajectory satisfies drift, travel, effort and contact criteria")
    choice = min(accepted, key=lambda c: (c["metrics"]["max_tool_drift_mm"],
                                          c["metrics"]["total_joint_travel_deg"]))
    selected = direct + choice["gain"] * (corrected - direct)
    economical = min((c for c in accepted if c["metrics"]["max_tool_drift_mm"] <= 5),
                     key=lambda c: (c["metrics"]["absolute_actuator_work_j"],
                                    c["metrics"]["total_joint_travel_deg"]), default=None)
    economy_path = None
    if economical:
        economy_path = np.degrees(direct + economical["gain"] * (corrected - direct)).round(6).tolist()
    return {
        "simulation": True, "target_tool_mm": list(TARGET_MM),
        "endpoint_joint_deg": np.degrees(direct[[0, -1]]).round(3).tolist(),
        "baseline": baseline, "candidates": candidates,
        "selected": "optimized",
        "selected_gain": choice["gain"], "selected_timing": choice["timing"],
        "selected_path_deg": np.degrees(selected).round(6).tolist(),
        "lowest_work_gain_within_5mm": economical["gain"] if economical else None,
        "lowest_work_timing_within_5mm": economical["timing"] if economical else None,
        "lowest_work_path_deg": economy_path,
        "move_s": MOTION_S, "settle_s": SETTLE_S, "interpolation": "linear between knots",
        "baseline_timing": "smoothstep", "trapezoid_ramp_fraction": RAMP_FRACTION,
        "selection_criteria": {"drift": "strictly below direct", "travel_ratio_max": 1.3,
                               "work_ratio_max": 1.5, "peak_torque_ratio_max": 1.25,
                               "contacts": 0, "inside_limits": True, "settled": True},
    }
