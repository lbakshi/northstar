"""Blind simulated joint calibration and scoring. No servo or camera interface."""

import numpy as np

from .calibration_check import validate_reaches
from .gravity_fit import (GravityFit, JOINTS, MOVING_READS, REST_READS, STEPS_PER_READ,
                          TICK_DEG, passive_copy, passive_motion, scale_gripper)
from .profile import CENTER, DIRECTION, ZERO_DEG, bounds_deg


# Nominal encoder-frame angles only. No start specifies an absolute angle in the hidden arm.
_PROBES = [
    (-70, -40, 25), (-70, 0, 25), (-60, -55, -30), (-60, 0, -30),
    (-50, -70, 25), (-45, 10, -30), (-45, 35, 25), (-35, -60, -30),
    (-30, -30, 25), (-25, 20, 25), (-10, -70, 25), (0, -50, -30),
    (20, -70, 25), (30, -45, -30),
]
HEADINGS = (0, -90, 90)
_ANGLES = np.array([[pan, s, e, w, 0, 20] for pan in HEADINGS for s, e, w in _PROBES])
STARTS = np.rint(CENTER + (_ANGLES - ZERO_DEG) / (TICK_DEG * DIRECTION)).astype(int)
TOLERANCE_DEG = .25
STUDY_SEED = 20261222


def _observe(model, hidden_deg, phase_ticks):
    """Synthesize quantized encoder histories. Hidden angles stay with the simulator."""
    zero = ZERO_DEG.copy()
    zero[JOINTS] += hidden_deg
    initial = zero + (STARTS - CENTER + phase_ticks) * TICK_DEG * DIRECTION
    limits = bounds_deg(model, zero)
    motions = np.stack([passive_motion(model, pose) for pose in initial])
    if np.any(motions < limits[:, 0]) or np.any(motions > limits[:, 1]):
        raise ValueError("Passive trace exceeds the simulated calibration range")
    static = np.repeat(initial[:, None, :], REST_READS, axis=1)
    return np.rint(CENTER + (np.concatenate([static, motions], axis=1) - zero)
                   / (TICK_DEG * DIRECTION)).astype(int)


def _score(truth, estimates):
    errors = np.abs(estimates - truth)
    passed = errors <= TOLERANCE_DEG
    return {
        "cases": len(errors), "both_within_tolerance": int(passed.all(axis=1).sum()),
        "joint_pass_counts": passed.sum(axis=0).tolist(),
        "median_abs_deg": np.median(errors, axis=0).tolist(),
        "p95_abs_deg": np.percentile(errors, 95, axis=0).tolist(),
        "worst_abs_deg": errors.max(axis=0).tolist(),
    }


def _vary_dynamics(model, bench, damping, friction, azimuth):
    """Apply unknown joint drag and a half-degree gravity tilt to the generator only."""
    model.dof_damping[JOINTS] = bench.dof_damping[JOINTS] * (1 + damping)
    model.dof_frictionloss[JOINTS] = bench.dof_frictionloss[JOINTS] * (1 + friction)
    tilt = np.radians(.5)
    model.opt.gravity[:] = np.linalg.norm(bench.opt.gravity) * np.array([
        np.cos(azimuth) * np.sin(tilt), np.sin(azimuth) * np.sin(tilt), -np.cos(tilt)
    ])


def _no_gravity_control(bench, estimator):
    """Distinct absolute poses at the same counts are indistinguishable without motion."""
    model = passive_copy(bench)
    model.opt.gravity[:] = 0
    phase = np.zeros(STARTS.shape)
    left = _observe(model, np.array([-1., -1.]), phase)
    right = _observe(model, np.array([1., 1.]), phase)
    if not np.array_equal(left, right):
        raise ValueError("Gravity-free control has an unintended angle reference")
    try:
        estimator.estimate(left)
    except ValueError as exc:
        if "Insufficient distinct moving traces" not in str(exc):
            raise
        return {"identical_histories": True, "offset_pairs_deg": [[-1, -1], [1, 1]],
                "estimate_rejected": True}
    raise ValueError("Static traces incorrectly returned a calibration")


def calibration_study(bench, trials=100, seed=STUDY_SEED):
    """Pair continuous hidden offsets across sensor and model stress tests."""
    if type(trials) is not int or not 1 <= trials <= 500:
        raise ValueError("trials must be an integer from 1 to 500")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    estimator = GravityFit(bench)
    control = _no_gravity_control(bench, estimator)
    nominal = passive_copy(bench)
    varied = passive_copy(bench)
    heavier = passive_copy(bench)
    scale_gripper(heavier, 1.05)

    # Independent streams keep each trial unchanged when extending a run.
    children = np.random.SeedSequence(seed).spawn(trials)
    truth = []
    fits = {k: [] for k in ("rounded", "noisy", "varied_dynamics", "heavier_gripper", "wide_elbow")}
    for child in children:
        rng = np.random.default_rng(child)
        hidden = rng.uniform(-1., 1., 2)
        truth.append(hidden)
        phase = rng.uniform(-.5, .5, STARTS.shape)
        damping = rng.uniform(-.05, .05, 2)
        friction = rng.uniform(-.1, .1, 2)
        azimuth = rng.uniform(0, 2 * np.pi)
        for model in (varied, heavier):
            _vary_dynamics(model, bench, damping, friction, azimuth)
        counts = _observe(nominal, hidden, phase)
        noise = rng.integers(-2, 3, counts.shape)
        # No commands, offsets, unquantized states or perturbed models enter the fit.
        fits["rounded"].append(estimator.estimate(counts))
        fits["noisy"].append(estimator.estimate(counts + noise))
        fits["varied_dynamics"].append(estimator.estimate(_observe(varied, hidden, phase) + noise))
        fits["heavier_gripper"].append(estimator.estimate(_observe(heavier, hidden, phase) + noise))
        fits["wide_elbow"].append(estimator.estimate(_observe(nominal, hidden * [1, 5], phase) + noise))

    scores = {}
    truth = np.asarray(truth)
    for name, records in fits.items():
        reference = truth * [1, 5] if name == "wide_elbow" else truth
        fixed = np.stack([r["fixed_dynamics_deg"] for r in records])
        drag = np.stack([r["fitted_dynamics_deg"] for r in records])
        estimated = np.stack([r["fitted_mass_deg"] for r in records])
        scores[name] = {
            "uncorrected": _score(reference, np.zeros_like(reference)),
            "fixed_dynamics": _score(reference, fixed),
            "fitted_dynamics": _score(reference, drag),
            "fitted_mass_and_dynamics": _score(reference, estimated),
        }
        if name in ("noisy", "varied_dynamics", "heavier_gripper"):
            scores[name]["held_out_reaches"] = validate_reaches(bench, reference, estimated)
    return {
        "simulation": True, "seed": seed, "trials_per_condition": trials,
        "estimated_joints": ["shoulder_lift", "elbow_flex"],
        "criterion_both_abs_deg": TOLERANCE_DEG,
        "primary_estimator": "fitted_mass_and_dynamics",
        "observation": "Integer counts at rest and in passive motion, with known timing.",
        "assumptions": {
            "starts_per_trial": len(STARTS), "pan_headings_deg": HEADINGS,
            "stationary_reads": REST_READS, "moving_reads": MOVING_READS,
            "sample_period_s": STEPS_PER_READ * bench.opt.timestep,
            "zero_half_ranges_deg": [1, 1], "wide_elbow_half_ranges_deg": [1, 5],
            "noise_half_range_ticks_except_rounded": 2, "initial_phase_half_range_ticks": .5,
            "varied_damping_fraction": .05, "varied_friction_fraction": .10,
            "varied_gravity_tilt_deg": .5, "heavier_gripper_mass_scale": 1.05,
            "held_out_sensor": "Rounded counts without added noise after freezing offsets.",
            "scope": "Simulation only. No real joint zeros, loads or base tilt were measured.",
        },
        "no_gravity_control": control, "scores": scores,
    }
