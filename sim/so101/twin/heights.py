"""Matched MuJoCo reaches. Only integer encoder readings enter the predictor."""

from itertools import product

import mujoco as mj
import numpy as np

from .encoder_fk import EncoderFK
from .motion import MOTION_S, SETTLE_S, reach_and_rotate
from .profile import CENTER, DIRECTION, TICKS, ZERO_DEG, bounds_deg, model_angles_deg


HEIGHTS_MM = (100, 175, 250, 325, 400)
XY_MM = tuple(product((290, 310, 330), (-60, 0, 60)))
PERIOD_S = .05
LEVELS = 21
# Independent symmetric midpoint errors in degrees and optional integer noise in ticks.
CONDITIONS = {
    "aligned": (0, 0, 0),
    "shoulder_only": (1, 0, 0),
    "elbow_only": (0, 1, 0),
    "both_025": (.25, .25, 0),
    "both_025_noise": (.25, .25, 2),
    "both_050": (.5, .5, 0),
    "both_050_noise": (.5, .5, 2),
    "both_100": (1, 1, 0),
    "both_100_noise": (1, 1, 2),
    "wide_elbow": (1, 5, 0),
}


def _offsets(shoulder, elbow):
    def levels(span):
        return np.linspace(-span, span, LEVELS) if span else [0.0]

    return np.array(list(product(levels(shoulder), levels(elbow))))


def _readings(joint_rad, offsets_deg):
    """Each virtual arm has one pair of true zero angles throughout the trace."""
    zero = np.tile(ZERO_DEG, (len(offsets_deg), 1))
    zero[:, 1:3] += offsets_deg
    turns = (np.degrees(joint_rad)[None, :, :] - zero[:, None, :]) / (360 * DIRECTION)
    return np.rint(CENTER + turns * TICKS).astype(np.int64)


def _trace(model, bounds, target):
    """Use identical dynamics for all sensor conditions, checking every physics step."""
    approach, wrist = reach_and_rotate(model, bounds, target)
    stride = round(PERIOD_S / model.opt.timestep)
    steps = round(MOTION_S / model.opt.timestep)
    # Each phase contributes 40 moving samples, then one settled sample.
    indices = np.r_[np.arange(stride, steps + 1, stride), -1]
    for metrics, joints, tool in (approach, wrist):
        if (metrics["contact_samples"] or not metrics["inside_limits"] or not metrics["settled"]
                or not np.isfinite(joints).all() or not np.isfinite(tool).all()):
            raise ValueError(f"Invalid or unsettled trajectory at {target} mm")
    joint_rad = np.concatenate([phase[1][indices] for phase in (approach, wrist)])
    actual_mm = np.concatenate([phase[2][indices] for phase in (approach, wrist)]) * 1000
    peak_drift = np.linalg.norm(wrist[2] * 1000 - target, axis=1).max()
    return joint_rad, actual_mm, float(peak_drift)


def _metrics(errors):
    """Summarize Euclidean error and absolute vertical error, with no axis cancellation."""
    distance = np.linalg.norm(errors, axis=-1)
    within = int(np.count_nonzero(distance <= 5))
    return {
        "count": int(distance.size),
        "median_mm": float(np.median(distance)),
        "p95_mm": float(np.percentile(distance, 95)),
        "worst_mm": float(np.max(distance)),
        "p95_abs_z_mm": float(np.percentile(np.abs(errors[..., 2]), 95)),
        "within_5mm_count": within,
        "within_5mm_fraction": within / distance.size,
    }


def _score(errors):
    # Axes: reach, fixed offset pair, timestamp, XYZ.
    arrival = errors.shape[2] // 2 - 1
    hold = errors[:, :, arrival:]
    passes = np.all(np.linalg.norm(hold, axis=-1) <= 5, axis=-1)
    return {
        "approach": _metrics(errors[:, :, :arrival]),
        "at_height": _metrics(hold),
        "settled": _metrics(errors[:, :, [arrival, -1]]),
        "sampled_paths": int(passes.size),
        "sampled_paths_always_within_5mm": int(np.count_nonzero(passes)),
    }, passes.all(axis=0)


def _ambiguity(model, predictor, counts):
    """Two static, contact-free configurations with identical six-count input."""
    prediction = predictor.predict_mm(counts[None, :])[0]
    points = []
    for shift in (-1, 1):
        zero = ZERO_DEG.copy()
        zero[1:3] += shift
        data = mj.MjData(model)
        data.qpos[:] = np.radians(model_angles_deg(model, counts, zero))
        mj.mj_forward(model, data)
        if data.ncon:
            raise ValueError("Ambiguity example starts in contact")
        points.append(data.site("gripperframe").xpos.copy() * 1000)
    return {
        "counts": counts.tolist(), "predicted_mm": prediction.tolist(),
        "shoulder_elbow_deg": [[-1, -1], [1, 1]],
        "possible_positions_mm": np.array(points).tolist(),
        "separation_mm": float(np.linalg.norm(points[0] - points[1])),
    }


def _panel(model, predictor, bounds, z, xy, seed):
    targets = [(x, y, z) for x, y in xy]
    traces = [_trace(model, bounds, target) for target in targets]
    peak = [trace[2] for trace in traces]
    truth = np.stack([trace[1] for trace in traces])
    arrival = truth.shape[1] // 2 - 1
    target_errors = truth[:, [arrival, -1]] - np.asarray(targets)[:, None, :]
    conditions = {}
    passes = {}
    for name, (shoulder, elbow, noise) in CONDITIONS.items():
        # Keep noise paired across heights and alignment ranges.
        rng = np.random.default_rng(seed)
        offsets = _offsets(shoulder, elbow)
        errors = []
        for joints, actual, _ in traces:
            counts = _readings(joints, offsets)
            if noise:
                counts += rng.integers(-noise, noise + 1, size=counts.shape)
            # The predictor receives no state, target, height, time or hidden offsets.
            predicted = predictor.predict_mm(counts.reshape(-1, 6))
            errors.append(predicted.reshape(len(offsets), len(joints), 3) - actual)
        conditions[name], passes[name] = _score(np.stack(errors))
    return {
        "target_height_mm": z,
        "target_count": len(targets),
        "actual_z_range_at_height_mm": [float(truth[:, arrival:, 2].min()),
                                        float(truth[:, arrival:, 2].max())],
        "tracking": {"settled": _metrics(target_errors), "peak_wrist_drift_mm": max(peak),
                     "paths_within_5mm": sum(d <= 5 for d in peak)},
        "prediction": conditions,
    }, passes


def height_study(model, seed=101):
    """Score fixed-grid alignment sensitivity without fitting to any observations."""
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if not np.isclose(model.opt.timestep, .002) or model.opt.disableflags:
        raise ValueError("Expected the unmodified 2 ms bench dynamics")
    bounds = bounds_deg(model)
    predictor = EncoderFK(model)
    panels, passes = zip(*(_panel(model, predictor, bounds, height, XY_MM, seed)
                           for height in HEIGHTS_MM))
    overall = {}
    for name in CONDITIONS:
        stats = [panel["prediction"][name]["at_height"] for panel in panels]
        total = sum(s["count"] for s in stats)
        successes = sum(s["within_5mm_count"] for s in stats)
        all_heights = np.logical_and.reduce([p[name] for p in passes])
        overall[name] = {
            "count": total, "within_5mm_count": successes,
            "within_5mm_fraction": successes / total,
            "worst_mm": max(s["worst_mm"] for s in stats),
            "offset_pairs_always_within_5mm": int(all_heights.sum()),
            "offset_pairs": int(all_heights.size),
        }
    return {
        "simulation": True, "seed": seed, "tool": "gripperframe",
        "predictor_input": "Six integer saved-frame counts only",
        "assumptions": "Fixed hidden joint zeros affect sensing only. Every condition shares the same motions.",
        "phase_samples": "40 moving samples and one settled sample per phase. At height includes arrival and the wrist phase.",
        "targets_xy_mm": XY_MM, "reach_count": len(XY_MM) * len(HEIGHTS_MM),
        "phase_motion_s": MOTION_S, "phase_settle_s": SETTLE_S, "sample_period_s": PERIOD_S,
        "conditions": {
            name: {"shoulder_plus_minus_deg": s, "elbow_plus_minus_deg": e,
                   "levels_per_varied_joint": LEVELS, "offset_pairs": len(_offsets(s, e)),
                   "uniform_noise_plus_minus_ticks": n}
            for name, (s, e, n) in CONDITIONS.items()
        },
        "by_height": panels,
        "all_at_height_samples": overall,
        "same_counts_example": _ambiguity(model, predictor, np.array([2047] * 6)),
    }
