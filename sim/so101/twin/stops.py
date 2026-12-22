"""Counterfactual stops on a private, unloaded MuJoCo bench arm."""

import copy
from itertools import product

import mujoco as mj
import numpy as np

from ..practice import JOINTS
from .profile import PROFILE, TICKS, ZERO_DEG, bounds_deg, model_angles_deg


ELBOW_ZEROS_DEG = (-10, -5, 0)
FRICTION_FACTORS = (0.5, 1.0, 2.0)
INITIAL_SPEEDS_DEG_S = (-20, 0, 20)
HORIZON_S = 1.5
RAMP_S = 0.12
RELEASE_S = 0.35
QUIET_S = 0.2
MAX_SPEED_DEG_S = 1.0
MAX_EXCURSION_DEG = 5.0
# Independent, hypothetical spring-damper restraints on all six joints.
CATCH_DELAYS_S = {"catch_50ms": 0.05, "catch_150ms": 0.15, "catch_250ms": 0.25}
STIFFNESS = 25.0  # N m / rad
DAMPING = 2.0  # N m s / rad
TORQUE_CAP = 2.0  # N m per joint
STRATEGIES = ("torque_off", "ramp_hold", "hold_then_off", *CATCH_DELAYS_S)
DISABLE = int(mj.mjtDisableBit.mjDSBL_ACTUATION)


def _trial(model, q0, velocity, limits, strategy):
    """Start from current simulated state. Stop measuring on first contact."""
    dt = model.opt.timestep
    data = mj.MjData(model)
    data.qpos[:] = q0
    data.qvel[:] = velocity
    data.ctrl[:] = q0
    powered = strategy in ("ramp_hold", "hold_then_off")
    model.opt.disableflags = (model.opt.disableflags & ~DISABLE) | (0 if powered else DISABLE)
    mj.mj_forward(model, data)
    if data.ncon:
        raise ValueError("A pre-stop scenario starts in contact")
    bench = model.geom("bench").id
    site = data.site("gripperframe")
    start_z = min_z = float(site.xpos[2])
    peak_motion = peak_torque = peak_support = terminal_speed = 0.0
    within = True
    latch = None
    hit = None
    steps = round(HORIZON_S / dt)
    for i in range(steps):
        t = i * dt
        if strategy == "hold_then_off" and i == round(RELEASE_S / dt):
            model.opt.disableflags |= DISABLE
            powered = False
        if powered:
            # Integral of a linear velocity ramp down to zero. Keep the final
            # target fixed and let the simulated position servos bear gravity.
            u = min(t + dt, RAMP_S)
            data.ctrl[:] = q0 + velocity * (u - u * u / (2 * RAMP_S))
        elif strategy in CATCH_DELAYS_S and i >= round(CATCH_DELAYS_S[strategy] / dt):
            if latch is None:
                latch = data.qpos.copy()
            torque = STIFFNESS * (latch - data.qpos) - DAMPING * data.qvel
            data.qfrc_applied[:] = np.clip(torque, -TORQUE_CAP, TORQUE_CAP)
            peak_support = max(peak_support, float(np.abs(data.qfrc_applied).max()))
        mj.mj_step(model, data)
        torque = float(np.abs(data.qfrc_actuator).max())
        if not powered and torque:
            raise ValueError("Actuator torque present after simulated power loss")
        peak_torque = max(peak_torque, torque)
        # Align tool and contact observations to the integrated state.
        mj.mj_forward(model, data)
        min_z = min(min_z, float(site.xpos[2]))
        peak_motion = max(peak_motion, float(np.abs(data.qpos - q0).max()))
        within = within and bool(np.all((limits[:, 0] <= data.qpos) & (data.qpos <= limits[:, 1])))
        if i + 1 >= steps - round(QUIET_S / dt):
            terminal_speed = max(terminal_speed, float(np.abs(data.qvel).max()))
        if data.ncon:
            hit = "bench" if any(bench in c.geom for c in data.contact) else "self"
            break
    if np.any(data.warning.number) or not np.isfinite(data.qpos).all():
        raise ValueError("Invalid dynamics during stop comparison")
    duration = round((i + 1) * dt, 6)
    excursion = float(np.degrees(peak_motion))
    speed = float(np.degrees(terminal_speed)) if hit is None else None
    passed = (hit is None and within and excursion <= MAX_EXCURSION_DEG
              and speed <= MAX_SPEED_DEG_S)
    return {
        "passed": passed, "monitored_s": duration, "first_contact": hit,
        "bench_contact_s": duration if hit == "bench" else None,
        "inside_limits": within, "max_joint_change_deg": excursion,
        "terminal_peak_speed_deg_s": speed, "min_tool_z_mm": min_z * 1000,
        "max_tool_drop_mm": (start_z - min_z) * 1000,
        "peak_actuator_nm": peak_torque, "peak_support_nm": peak_support,
    }


def _summary(results):
    times = [r["bench_contact_s"] for r in results if r["first_contact"] == "bench"]
    return {
        "cases": len(results), "passed": sum(r["passed"] for r in results),
        "bench_contacts": len(times), "self_contacts": sum(r["first_contact"] == "self" for r in results),
        "bench_time_range_s": [min(times), max(times)] if times else None,
        "limit_violations": sum(not r["inside_limits"] for r in results),
        "max_joint_change_deg": max(r["max_joint_change_deg"] for r in results),
        "max_tool_drop_mm": max(r["max_tool_drop_mm"] for r in results),
        "peak_actuator_nm": max(r["peak_actuator_nm"] for r in results),
        "peak_support_nm": max(r["peak_support_nm"] for r in results),
    }


def compare_stops(bench):
    """Pair every strategy with the same 54 inputs. Never alter the caller's model."""
    model = copy.copy(bench)
    if not np.isclose(model.opt.timestep, 0.002) or model.opt.disableflags:
        raise ValueError("Expected the unmodified 2 ms bench dynamics")
    friction = model.dof_frictionloss.copy()
    scenarios = PROFILE["pre_stop_scenarios"]
    rest = []
    rows = []
    for elbow in ELBOW_ZEROS_DEG:
        zero = ZERO_DEG.copy()
        zero[JOINTS.index("elbow_flex")] = elbow
        limits = np.radians(bounds_deg(model, zero))
        # The last resting observation is an alignment check only. Never
        # integrate that pose or use it as a command target.
        data = mj.MjData(model)
        data.qpos[:] = np.radians(model_angles_deg(model, PROFILE["recorded_rest_counts"], zero))
        mj.mj_forward(model, data)
        rest.append({"elbow_center_deg": elbow, "contacts": data.ncon,
                     "tool_z_mm": float(data.site("gripperframe").xpos[2] * 1000)})
        for case, factor, speed in product(scenarios, FRICTION_FACTORS, INITIAL_SPEEDS_DEG_S):
            model.dof_frictionloss[:] = friction * factor
            q0 = np.radians(model_angles_deg(model, case["pre_stop_counts"], zero))
            v = np.zeros(6)
            v[JOINTS.index(case["joint"])] = np.radians(speed)
            rows.append({
                "scenario": case["label"], "elbow_center_deg": elbow, "friction_scale": factor,
                "initial_speed_deg_s": speed,
                "results": {s: _trial(model, q0, v, limits, s) for s in STRATEGIES},
            })
    return {
        "simulation": True,
        "evidence": "Pre-stop proxies. Trigger speeds in servo units were not used as velocities.",
        "history": [{**s, "recorded_joint_delta_deg": (s["rest_count"] - s["trigger_count"]) * 360 / TICKS}
                    for s in scenarios],
        "recorded_rest_alignment": rest,
        "conditions": {
            "horizon_s": HORIZON_S, "ramp_s": RAMP_S, "delayed_release_s": RELEASE_S,
            "catch_delay_s": CATCH_DELAYS_S, "catch_stiffness_nm_rad": STIFFNESS,
            "catch_damping_nm_s_rad": DAMPING, "catch_cap_nm": TORQUE_CAP,
            "friction_multipliers": FRICTION_FACTORS, "elbow_centers_deg": ELBOW_ZEROS_DEG,
            "trigger_joint_initial_speeds_deg_s": INITIAL_SPEEDS_DEG_S,
        },
        "criteria": {"quiet_window_s": QUIET_S, "terminal_max_deg_s": MAX_SPEED_DEG_S,
                     "max_joint_change_deg": MAX_EXCURSION_DEG, "contacts": 0, "inside_limits": True},
        "summary": {s: _summary([row["results"][s] for row in rows]) for s in STRATEGIES},
        "zero_speed_torque_off": _summary([r["results"]["torque_off"] for r in rows
                                           if r["initial_speed_deg_s"] == 0]),
        "trials": rows,
    }
