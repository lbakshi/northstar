"""Advisory nominal arm sweep against private, previously observed scene points.

This only rejects candidate paths. Sparse images, a provisional camera mount,
and unobserved space cannot prove physical clearance.
"""

from math import ceil, isfinite

import mujoco as mj
import numpy as np

from sim.so101.planning.bench import PROFILE as BENCH, model_for
from sim.so101.twin.profile import PROFILE, model_angles_deg
from .wrist_geometry import FOCAL, PRINCIPAL, WIDTH, HEIGHT


# The nominal bench uses five millimetres. Allow additional model and mount
# uncertainty when comparing saved image points with the moving arm.
MAP_MARGIN_MM = BENCH["clearance_mm"] + 8


def _result(blocked, reason, nearest=None, shift=0., image_shift=(0., 0.),
            edge_gain=None):
    return {"blocked": bool(blocked), "reason": reason,
            "nearest_mm": None if nearest is None else round(float(nearest), 2),
            "camera_shift_mm": round(float(shift), 2),
            "image_shift_px": [round(float(v), 2) for v in image_shift],
            "edge_gain_px": ({} if edge_gain is None else
                             {edge: round(float(value), 2)
                              for edge, value in edge_gain.items()}),
            "clearance": "unknown"}


def _edge_gains(start_eye, start_axes, end_eye, end_axes):
    """Predicted inward image motion at the four edge midpoints.

    An edge is projected at several assumed depths. The least favorable shift
    is useful for ranking while the tree's actual distance remains unknown.
    These predictions do not establish clearance or that a cropped edge
    actually contains any part of the target.
    """
    centers = {"left": (0., PRINCIPAL[1]),
               "right": (WIDTH - 1., PRINCIPAL[1]),
               "top": (PRINCIPAL[0], 0.),
               "bottom": (PRINCIPAL[0], HEIGHT - 1.)}
    gains = {}
    for edge, uv in centers.items():
        changes = []
        for depth in (120., 200., 400.):
            local = np.r_[((np.asarray(uv) - PRINCIPAL) * depth / FOCAL), depth]
            world = start_eye + start_axes @ local
            projected = (world - end_eye) @ end_axes
            if projected[2] <= 0:
                return {}
            next_uv = PRINCIPAL + FOCAL * projected[:2] / projected[2]
            index = 0 if edge in ("left", "right") else 1
            sign = 1 if edge in ("left", "top") else -1
            changes.append(sign * (next_uv[index] - uv[index]))
        gains[edge] = min(changes)
    return gains


class MappedPath:
    """Reuse a MuJoCo model while checking short, measured-origin candidates."""

    def __init__(self):
        self.model = model_for([])
        self.data = mj.MjData(self.model)
        # Visual meshes occur twice. The collision mesh includes the links,
        # both jaws and the attached camera housing.
        self.moving = tuple(i for i in range(self.model.ngeom)
                            if self.model.geom_contype[i]
                            and self.model.body(self.model.geom_bodyid[i]).name
                            not in ("world", "base"))
        if not self.moving:
            raise ValueError("Missing moving arm geometry")

    def _pose(self, counts):
        self.data.qpos[:] = np.radians(model_angles_deg(self.model, counts))
        mj.mj_fwdPosition(self.model, self.data)
        eye = self.data.camera("wrist")
        return eye.xpos.copy() * 1000, eye.xmat.reshape(3, 3).copy() * [1, -1, -1]

    def assess(self, sample, delta, rows, *, tracking_limits=(2,) * 6):
        """Return a nominal veto and camera motion estimate, never a motion grant.

        ``rows`` are TaskScene rows in nominal_arm_base_mm with a capture time.
        A stale point can veto a path but cannot certify free space.
        """
        # A new observation may add a possible obstacle without clearing an
        # occluded one. Keep checking even if the union exceeds one map page.
        if isinstance(rows, list) and len(rows) > 4096:
            closest = None
            for index in range(0, len(rows), 4096):
                page = self.assess(sample, delta, rows[index:index+4096],
                                   tracking_limits=tracking_limits)
                if page["blocked"]:
                    return page
                if closest is None or page["nearest_mm"] < closest["nearest_mm"]:
                    closest = page
            return closest
        try:
            if (not isinstance(sample, dict) or sample.get("id") != PROFILE["arm_id"]
                    or sample.get("state") != "Holding" or sample.get("busy", []) != []
                    or any(sample.get("faults", []))):
                raise ValueError("Missing paired Holding sample")
            simulation = sample.get("simulation") is True
            capture = sample["capture"]
            ms = sample.get("ms", capture if simulation else None)
            if (type(capture) is not int or capture < (0 if simulation else 1_000_000_000_000)
                    or type(ms) is not int or abs(capture-ms) > 25):
                raise ValueError("Missing paired capture and pose times")
            measured, goals = sample["row"][:2]
            if (not isinstance(delta, (list, tuple)) or len(delta) != 6
                    or any(type(value) is not int or abs(value) > 24 for value in delta)
                    or delta[5] or not any(delta)):
                raise ValueError("Invalid short fixed-jaw request")
            if (len(measured) != 6 or len(goals) != 6
                    or any(type(v) is not int for v in [*measured, *goals])
                    or any(abs(a-b) > limit for a, b, limit in
                           zip(measured, goals, tracking_limits, strict=True))):
                raise ValueError("Measured pose differs from current targets")
            bounds = sample.get("bounds")
            if (not isinstance(bounds, (list, tuple)) or len(bounds) != 6
                    or any(not isinstance(pair, (list, tuple)) or len(pair) != 2
                           or any(type(value) is not int for value in pair)
                           or not pair[0] <= change <= pair[1]
                           for pair, change in zip(bounds, delta))):
                raise ValueError("Candidate exceeds observed joint bounds")
            target = [g+d for g, d in zip(goals, delta)]
            start_deg = model_angles_deg(self.model, measured)
            end_deg = model_angles_deg(self.model, target)
            if not isinstance(rows, list):
                raise ValueError("Invalid map")
            for row in rows:
                if (not isinstance(row, (list, tuple)) or len(row) != 7
                        or any(type(x) not in (int, float) or not isfinite(x)
                               or abs(x) > 3000 for x in row[:3])
                        or any(type(v) is not int or not 0 <= v <= 255
                               for v in row[3:6])
                        or type(row[6]) is not int or row[6] < (0 if simulation else 1_000_000_000_000)
                        or row[6] > capture):
                    raise ValueError("Invalid or future map point")
            points = np.asarray([row[:3] for row in rows], dtype=float).reshape(-1, 3)
            start_eye, start_axes = self._pose(measured)
            world_center = start_eye + start_axes[:, 2] * 200
            nearest = float("inf")
            count = max(1, ceil(float(np.abs(end_deg-start_deg).sum()) /
                                BENCH["sample_sum_deg"]))
            for q in np.linspace(start_deg, end_deg, count + 1):
                self.data.qpos[:] = np.radians(q)
                mj.mj_fwdPosition(self.model, self.data)
                for i in self.moving if len(points) else ():
                    # MuJoCo stores a mesh's local AABB with a center offset.
                    # The box contains the entire collision mesh, even when
                    # its center differs from the geom origin.
                    local = (points - self.data.geom_xpos[i] * 1000) @ self.data.geom_xmat[i].reshape(3, 3)
                    aabb = self.model.geom_aabb[i] * 1000
                    outside = np.maximum(np.abs(local - aabb[:3]) - aabb[3:], 0)
                    closest = float(np.linalg.norm(outside, axis=1).min())
                    nearest = min(nearest, closest)
            end_eye, end_axes = self._pose(target)
            local_center = (world_center - end_eye) @ end_axes
            if local_center[2] <= 0:
                raise ValueError("Camera projection became invalid")
            image_shift = FOCAL * local_center[:2] / local_center[2]
            shift = float(np.linalg.norm(end_eye-start_eye))
            edge_gain = _edge_gains(start_eye, start_axes, end_eye, end_axes)
            if nearest <= MAP_MARGIN_MM:
                return _result(True, "Mapped point near the nominal swept arm", nearest,
                               shift, image_shift, edge_gain)
            return _result(False, "No mapped point near the nominal sweep",
                           None if not len(points) else nearest, shift, image_shift,
                           edge_gain)
        except (KeyError, ValueError, TypeError, IndexError, OverflowError, FloatingPointError):
            return _result(True, "Map or measured pose cannot support this candidate")
