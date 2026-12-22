"""Validate frozen shoulder and elbow zero estimates on new simulated reaches."""

import numpy as np

from .encoder_fk import EncoderFK
from .heights import _metrics, _readings, _trace
from .profile import bounds_deg


TARGETS_MM = ((300, 0, 130), (310, -30, 260), (300, 30, 390))


def validate_reaches(model, truth_deg, estimates_deg):
    """Score count-only tool estimates on targets absent from the height study.

    Truth offsets generate integer encoder observations only. The frozen fitted
    offsets go to EncoderFK. MuJoCo positions score both predictions afterward.
    No offset or world position is supplied to predict_mm.
    """
    truth = np.asarray(truth_deg, dtype=float)
    estimates = np.asarray(estimates_deg, dtype=float)
    if (truth.ndim != 2 or truth.shape[1:] != (2,) or not len(truth)
            or estimates.shape != truth.shape
            or not np.isfinite(truth).all() or not np.isfinite(estimates).all()):
        raise ValueError("Expected nonempty matching finite (N, 2) offsets in degrees")
    if not np.isclose(model.opt.timestep, .002) or model.opt.disableflags:
        raise ValueError("Expected the unmodified 2 ms bench dynamics")
    bounds = bounds_deg(model)
    traces = [_trace(model, bounds, target) for target in TARGETS_MM]
    before = []
    after = []
    baseline = EncoderFK(model)
    for true, fit in zip(truth, estimates, strict=True):
        predictor = EncoderFK(model, fit)
        for joint_rad, actual, _ in traces:
            counts = _readings(joint_rad, true[None, :])[0]
            predicted = baseline.predict_mm(counts)
            corrected = predictor.predict_mm(counts)
            before.append(predicted - actual)
            after.append(corrected - actual)
    return {
        "simulation": True,
        "targets_xyz_mm": [list(t) for t in TARGETS_MM],
        "trials": len(truth),
        "samples_per_target": len(traces[0][0]),
        "before": _metrics(np.concatenate(before)),
        "after": _metrics(np.concatenate(after)),
    }
