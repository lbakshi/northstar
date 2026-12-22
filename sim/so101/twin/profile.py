"""Read recorded counts in two distinct frames. Model alignment is provisional."""

import json
from pathlib import Path
import xml.etree.ElementTree as ET

import mujoco as mj
import numpy as np

from ..practice import JOINTS, MODEL


PROFILE = json.loads(Path(__file__).with_name("bench-v1.json").read_text())
TICKS = PROFILE["counts_per_turn"]
CENTER = PROFILE["center_count"]
ZERO_DEG = np.asarray(PROFILE["assumptions"]["model_deg_at_center"], dtype=float)
DIRECTION = np.asarray(PROFILE["assumptions"]["positive_count_direction"])
SAVED = [PROFILE["saved"][name] for name in JOINTS]
COUNT_LIMITS = np.array([[j["range_min"], j["range_max"]] for j in SAVED])


def bench_xml():
    """Fresh in-memory scene for the rigid reference or a private mechanical variant."""
    xml = ET.parse(MODEL)
    xml.find("compiler").set("meshdir", str(MODEL.parent / "assets"))
    z = PROFILE["assumptions"]["bench_plane_z_m"]
    ET.SubElement(xml.find("worldbody"), "geom", name="bench", type="plane",
                  pos=f"0 0 {z}", size="1 1 0.01")
    return xml.getroot()


def bench_model():
    """Load a private copy. The training arm has no plane and stays unchanged."""
    m = mj.MjModel.from_xml_string(ET.tostring(bench_xml(), encoding="unicode"))
    if (m.nq, m.nv, m.nu) != (6, 6, 6):
        raise ValueError("Expected the six-hinge upright arm")
    for i, name in enumerate(JOINTS):
        j, a = m.joint(name), m.actuator(name)
        if (j.id, j.qposadr[0], j.dofadr[0], a.id, a.trnid[0]) != (i,) * 5:
            raise ValueError(f"Unexpected model order for {name}")
    return m


def _counts(values):
    values = np.asarray(values, dtype=object)
    if values.ndim not in (1, 2) or values.shape[-1] != 6 or any(
        isinstance(v, bool) or not isinstance(v, (int, np.integer)) or not 0 <= v < TICKS
        for v in values.flat
    ):
        raise ValueError("Expected six integer encoder counts from 0 through 4095 per sample")
    return values.astype(int)


def original_to_saved(values):
    """Only for the old hand sweep, before the new signed offsets were written."""
    offsets = np.array([j["homing_offset"] for j in SAVED])
    return (_counts(values) + PROFILE["original_homing_offset"] - offsets) % TICKS


def bounds_deg(model, zero_deg=ZERO_DEG):
    zero_deg = np.asarray(zero_deg, dtype=float)
    if zero_deg.shape != (len(JOINTS),) or not np.isfinite(zero_deg).all():
        raise ValueError("Expected six finite midpoint angles")
    endpoints = zero_deg[:, None] + (COUNT_LIMITS - CENTER) * (360 / TICKS) * DIRECTION[:, None]
    lower = np.maximum.reduce([endpoints.min(axis=1), np.degrees(model.jnt_range[:, 0]),
                               np.degrees(model.actuator_ctrlrange[:, 0])])
    upper = np.minimum.reduce([endpoints.max(axis=1), np.degrees(model.jnt_range[:, 1]),
                               np.degrees(model.actuator_ctrlrange[:, 1])])
    if np.any(lower >= upper):
        raise ValueError("Saved and simulated ranges do not overlap")
    return np.column_stack((lower, upper))


def model_angles_deg(model, counts, zero_deg=ZERO_DEG):
    values = _counts(counts)
    if values.ndim != 1:
        raise ValueError("Expected one pose")
    limits = bounds_deg(model, zero_deg)
    angles = zero_deg + DIRECTION * (values - CENTER) * (360 / TICKS)
    invalid = (angles < limits[:, 0]) | (angles > limits[:, 1])
    if invalid.any():
        names = ", ".join(np.asarray(JOINTS)[invalid])
        raise ValueError(f"Outside the shared encoder and model ranges: {names}")
    return angles


def estimate_pose(model, counts, *, original=False):
    saved = original_to_saved(counts) if original else _counts(counts)
    data = mj.MjData(model)
    angles = model_angles_deg(model, saved)
    data.qpos[:] = np.radians(angles)
    mj.mj_forward(model, data)
    tool = data.site("gripperframe")
    quat = np.empty(4)
    mj.mju_mat2Quat(quat, tool.xmat)
    return {
        "input_frame": "original" if original else "saved",
        "saved_counts": saved.tolist(),
        "estimated_deg": angles.tolist(),
        "tool_mm": (tool.xpos * 1000).tolist(),
        "tool_quat_wxyz": quat.tolist(),
        "contacts": int(data.ncon),
    }


def audit_archive(directory):
    """Read only three named snapshot files. No dependency on a local device."""
    directory = Path(directory)
    saved = json.loads((directory / "northstar.json").read_text())
    if saved != PROFILE["saved"]:
        raise ValueError("Archived calibration differs from bench-v1")
    original = json.loads((directory / "original-calibration.json").read_text())
    for i, name in enumerate(JOINTS, 1):
        if original.get(name) != dict(id=i, drive_mode=0, homing_offset=PROFILE["original_homing_offset"],
                                      range_min=0, range_max=TICKS - 1):
            raise ValueError(f"Unexpected original profile for {name}")
    trace = np.loadtxt(directory / "manual-travel.csv", delimiter=",", ndmin=2)
    if (trace.shape[1] != 7 or len(trace) < 2 or not np.isfinite(trace).all()
            or np.any(np.diff(trace[:, 0]) <= 0) or np.any(trace[:, 1:] % 1)):
        raise ValueError("Expected increasing timestamps and six integer counts")
    raw = trace[:, 1:].astype(int)
    saved_trace = original_to_saved(raw)
    if np.any(np.abs(np.diff(saved_trace, axis=0)) >= TICKS / 2):
        raise ValueError("Ambiguous wrap in the centered sweep")
    low, high = saved_trace.min(axis=0), saved_trace.max(axis=0)
    margins = np.column_stack((COUNT_LIMITS[:, 0] - low, high - COUNT_LIMITS[:, 1]))
    expected = np.array([34, 34, 34, 34, 57, 34])
    if not np.array_equal(margins, np.column_stack((expected, expected))):
        raise ValueError("Sweep does not reproduce the recorded clearance at both ends")
    return {
        "samples_per_joint": len(trace), "count_readings": int(raw.size),
        "duration_s": float(trace[-1, 0] - trace[0, 0]),
        "original_wraps": (abs(np.diff(raw, axis=0)) > TICKS / 2).sum(axis=0).tolist(),
        "observed_counts": np.column_stack((low, high)).tolist(),
        "travel_deg": ((high - low) * (360 / TICKS)).tolist(),
        "margins_counts": margins.tolist(),
    }
