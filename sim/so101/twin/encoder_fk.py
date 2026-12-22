"""Static, encoder-only gripper position from the versioned upright SO-101 model."""

import numpy as np
import mujoco as mj

from ..practice import JOINTS
from .profile import CENTER, COUNT_LIMITS, DIRECTION, TICKS, ZERO_DEG


def _quaternion_matrix(quaternion):
    """Convert one model WXYZ quaternion to a 3x3 rotation matrix."""
    w, x, y, z = quaternion
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ])


class EncoderFK:
    """Predict world XYZ in millimeters from saved counts alone.

    Construction copies static geometry and limits. Prediction uses NumPy only.
    """

    def __init__(self, model, zero_offsets_deg=(0.0, 0.0)):
        if (model.nq, model.nv, model.nu) != (6, 6, 6):
            raise ValueError("Expected the six-hinge SO-101 model")
        corrections = np.asarray(zero_offsets_deg, dtype=float)
        if corrections.shape != (2,) or not np.isfinite(corrections).all():
            raise ValueError("Expected two finite shoulder and elbow zero offsets")
        self._zero_deg = ZERO_DEG.copy()
        self._zero_deg[1:3] += corrections
        self._body = []
        parent = model.body("base").id
        if model.body_parentid[parent] != 0 or model.body_jntnum[parent] != 0:
            raise ValueError("Unexpected base body layout")
        self._base_pos = model.body_pos[parent].copy()
        self._base_rot = _quaternion_matrix(model.body_quat[parent])
        for index, name in enumerate(JOINTS[:5]):
            joint = model.joint(name)
            body = int(model.jnt_bodyid[joint.id])
            actuator = model.actuator(name)
            if (joint.qposadr[0] != index or actuator.id != index
                    or model.body_parentid[body] != parent
                    or model.qpos0[index] != 0
                    or model.jnt_type[joint.id] != mj.mjtJoint.mjJNT_HINGE
                    or not np.allclose(model.jnt_pos[joint.id], 0, atol=1e-12)
                    or not np.allclose(model.jnt_axis[joint.id], [0, 0, 1], atol=1e-12)):
                raise ValueError(f"Unsupported joint layout for {name}")
            self._body.append((model.body_pos[body].copy(),
                               _quaternion_matrix(model.body_quat[body])))
            parent = body
        if model.site("gripperframe").bodyid[0] != parent:
            raise ValueError("Expected gripperframe on gripper body")
        self._site_pos = model.site_pos[model.site("gripperframe").id].copy()
        self._lower = np.maximum(model.jnt_range[:, 0], model.actuator_ctrlrange[:, 0]).copy()
        self._upper = np.minimum(model.jnt_range[:, 1], model.actuator_ctrlrange[:, 1]).copy()

    def predict_mm(self, counts):
        """Accept integer saved counts with shape (N, 6). Return (N, 3) XYZ."""
        values = np.asarray(counts)
        if values.ndim != 2 or values.shape[1] != 6 or values.dtype.kind not in "iu":
            raise ValueError("Expected integer saved counts with shape (N, 6)")
        if not len(values):
            return np.empty((0, 3), dtype=float)
        if (np.any(values < 0) or np.any(values >= TICKS)
                or np.any(values < COUNT_LIMITS[:, 0])
                or np.any(values > COUNT_LIMITS[:, 1])):
            raise ValueError("Encoder counts exceed saved limits")
        angles = np.radians(self._zero_deg) + DIRECTION * (values.astype(np.int64) - CENTER) * (2 * np.pi / TICKS)
        if np.any(angles < self._lower - 1e-12) or np.any(angles > self._upper + 1e-12):
            raise ValueError("Encoder counts exceed model or actuator limits")

        positions = np.broadcast_to(self._base_pos, (len(values), 3)).copy()
        rotations = np.broadcast_to(self._base_rot, (len(values), 3, 3)).copy()
        for index, (offset, fixed_rotation) in enumerate(self._body):
            positions += np.einsum("nij,j->ni", rotations, offset)
            rotations = rotations @ fixed_rotation
            c, s = np.cos(angles[:, index]), np.sin(angles[:, index])
            hinge_rotation = np.zeros_like(rotations)
            hinge_rotation[:, 0, 0] = c
            hinge_rotation[:, 0, 1] = -s
            hinge_rotation[:, 1, 0] = s
            hinge_rotation[:, 1, 1] = c
            hinge_rotation[:, 2, 2] = 1
            rotations = rotations @ hinge_rotation
        return (positions + np.einsum("nij,j->ni", rotations, self._site_pos)) * 1000
