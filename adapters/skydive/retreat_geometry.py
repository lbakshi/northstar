"""Nominal direction check for a short retreat from a wrist-image hazard.

The image supplies angular bearings only. This check cannot establish the
hazard's depth, contact state, physical clearance or stopping distance.
"""

from itertools import product
from math import ceil, isfinite

import mujoco as mj
import numpy as np

from .mapped_path import MappedPath, BENCH, model_angles_deg
from .wrist_geometry import FOCAL, PRINCIPAL, WIDTH, HEIGHT


# Padded image rectangle reduces sensitivity to pixel-box imprecision.
BOX_PADDING = 40  # Normalized units, or about six pixels horizontally.
PROJECTION_EPS_MM = 1e-6


def _invalid():
    return {"away_mm": 0.0, "approaches": True, "clearance": "unknown"}


def _box_bounds(box):
    if (not isinstance(box, (list, tuple)) or len(box) != 4
            or any(type(v) not in (int, float) or not isfinite(v)
                   or not 0 <= v <= 1000 for v in box)
            or not box[0] < box[2] or not box[1] < box[3]):
        raise ValueError("Expected a finite image box")
    return (max(0., box[0] - BOX_PADDING) * WIDTH / 1000,
            max(0., box[1] - BOX_PADDING) * HEIGHT / 1000,
            min(1000., box[2] + BOX_PADDING) * WIDTH / 1000,
            min(1000., box[3] + BOX_PADDING) * HEIGHT / 1000)


class RetreatGeometry:
    """Compare all jaw, gripper and camera collision boxes to initial rays."""

    def __init__(self):
        self.path = MappedPath()
        self.model = self.path.model
        self.data = self.path.data
        # A wrist image localizes a nearby strand relative to the distal tool.
        # Other links remain covered by MappedPath's separate whole-arm check.
        self.moving = tuple(i for i in self.path.moving
                            if self.model.body(self.model.geom_bodyid[i]).name
                            in ("gripper", "moving_jaw_so101_v1"))
        if not self.moving or not any(self.model.geom(i).name == "camera-housing"
                                      for i in self.moving):
            raise ValueError("Incomplete gripper collision geometry")
        self.signs = np.asarray(list(product((-1., 1.), repeat=3)))

    def _moving_corners(self):
        positions = []
        for geom in self.moving:
            aabb = self.model.geom_aabb[geom] * 1000
            local = aabb[:3] + self.signs * aabb[3:]
            rotation = self.data.geom_xmat[geom].reshape(3, 3)
            positions.append(self.data.geom_xpos[geom] * 1000 + local @ rotation.T)
        return np.vstack(positions)

    @staticmethod
    def _rays(axes, rect):
        uv = product((rect[0], rect[2]), (rect[1], rect[3]))
        local = np.asarray([[(u - PRINCIPAL[0]) / FOCAL,
                             (v - PRINCIPAL[1]) / FOCAL, 1.] for u, v in uv])
        rays = local @ axes.T
        return rays / np.linalg.norm(rays, axis=1)[:, None]

    def assess(self, sample, delta, box, *, tracking_limits=(2,) * 6):
        """Veto a nominal approach; return only an advisory signed shift.

        A positive away_mm means all sampled moving corners withdrew along
        every padded box-corner ray in this provisional model. It is never a
        physical clearance or contact assertion.
        """
        try:
            rect = _box_bounds(box)
            baseline = self.path.assess(sample, delta, [],
                                        tracking_limits=tracking_limits)
            if baseline["blocked"] or not isinstance(sample, dict):
                return _invalid()
            measured, goals = sample["row"][:2]
            start = model_angles_deg(self.model, measured)
            target = model_angles_deg(self.model,
                                      [g + d for g, d in zip(goals, delta)])
            steps = max(1, ceil(float(np.abs(target - start).sum()) /
                                BENCH["sample_sum_deg"]))
            self.data.qpos[:] = np.radians(start)
            mj.mj_fwdPosition(self.model, self.data)
            axes = self.data.camera("wrist").xmat.reshape(3, 3) * [1, -1, -1]
            rays = self._rays(axes, rect)
            initial = self._moving_corners()
            prior = initial
            for pose in np.linspace(start, target, steps + 1)[1:]:
                self.data.qpos[:] = np.radians(pose)
                mj.mj_fwdPosition(self.model, self.data)
                current = self._moving_corners()
                if np.max((current - prior) @ rays.T) > PROJECTION_EPS_MM:
                    return _invalid()
                prior = current
            away = float(np.min((initial - prior) @ rays.T))
            return {"away_mm": round(max(0., away), 3), "approaches": False,
                    "clearance": "unknown"}
        except (ValueError, TypeError, KeyError, IndexError, OverflowError,
                FloatingPointError):
            return _invalid()
