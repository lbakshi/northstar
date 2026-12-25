"""Fixed synthetic tree plane for disconnected SO-101 Practice rehearsals.

The renderer and ground truth scorer live here; callers making decisions should
receive only the JPEG, never the score, plane coordinates or gap measurement.
All external coordinates and distances are millimetres in the MuJoCo base frame.
"""

from io import BytesIO

import mujoco as mj
import numpy as np
from PIL import Image

from .bench import PROFILE as ROUTE, at_start, model_for
from .wrist import LENS, optics


class TreeTarget:
    """A reproducible printed plane registered to the direct route's start."""

    PLANE_DEPTH_MM = 230.0

    def __init__(self):
        start = at_start(model_for([]), ROUTE["scenes"]["direct"]["start_deg"])
        self.reference_eye, self.reference_axes = optics(start.data)
        height, width = LENS.height, LENS.width
        v, u = np.indices((height, width))
        self.rays = self._pin(u, v).reshape(-1, 3)
        ty, tx = np.mgrid[-22:330, -40:404]
        printed = self._tree(tx, ty)
        self.points = (self._pin(tx[printed] - 94, ty[printed] - 51)
                       * self.PLANE_DEPTH_MM)
        self.texture = np.random.default_rng(55).integers(0, 3, (256, 256))

    @staticmethod
    def _pin(u, v):
        return np.stack([(u - LENS.cx) / LENS.fx,
                         (v - LENS.cy) / LENS.fy, np.ones_like(u)], -1)

    @staticmethod
    def _project(points):
        return (points[..., 0] / points[..., 2] * LENS.fx + LENS.cx,
                points[..., 1] / points[..., 2] * LENS.fy + LENS.cy)

    @staticmethod
    def _tree(u, v):
        return (((v >= -22) & (v <= 282) &
                 (abs(u - 182) <= (v + 22) * 221 / 304)) |
                ((v > 282) & (v <= 329) & (abs(u - 182) <= 26)))

    def distance_mm(self, xyz):
        """Signed plane distance: positive on the reference camera side."""
        points = np.asarray(xyz, dtype=float)
        if points.ndim != 2 or points.shape[1] != 3:
            raise ValueError("Expected Nx3 base-frame millimetre points")
        return self.PLANE_DEPTH_MM - ((points - self.reference_eye)
                                      @ self.reference_axes[:, 2])

    def gap_mm(self, model, data):
        """Conservative whole-arm bound using each body's geometry radius."""
        physical = model.geom_bodyid != 0
        outer = (1000 * data.geom_xpos[physical] - self.reference_eye) @ self.reference_axes[:, 2]
        outer += 1000 * model.geom_rbound[physical]
        return float(self.PLANE_DEPTH_MM - outer.max())

    def render(self, model, data):
        """Return a synthetic JPEG and separate exact coverage/occlusion score."""
        eye, axes = optics(data)
        offset = (eye - self.reference_eye) @ self.reference_axes
        directions = self.rays @ axes.T
        plane_directions = directions @ self.reference_axes
        depth = (self.PLANE_DEPTH_MM - offset[2]) / plane_directions[:, 2]
        x, y = self._project(offset + plane_directions * depth[:, None])
        x += 94
        y += 51

        # Raycast native arm and bench in front of the printed plane.
        lengths = np.linalg.norm(directions, axis=1)
        ids = np.empty(len(self.rays), dtype=np.int32)
        distances = np.empty(len(self.rays))
        mj.mj_multiRay(model, data, eye / 1000,
                       (directions / lengths[:, None]).ravel(),
                       np.array([1, 1, 1, 0, 1, 1], np.uint8),
                       1, -1, ids, distances, len(self.rays), 2.)
        front = (ids >= 0) & (distances * 1000 < lengths * depth)
        shape = self._tree(x, y) & (depth > 0)
        rgb = np.full((len(self.rays), 3), [37, 49, 63], np.uint8)
        grain = self.texture[(x // 5).astype(int) % 256,
                             (y // 5).astype(int) % 256]
        rgb[shape] = [12, 90, 30] + grain[shape, None] * [32, 50, 31]
        rgb[shape & (y > 282)] = [175, 96, 47]
        ornaments = [(183, 24), (151, 77), (218, 91), (91, 159),
                     (178, 138), (258, 171), (46, 244), (133, 215),
                     (214, 247), (285, 224), (337, 257)]
        colors = ([250, 202, 60], [233, 67, 68], [224, 237, 255])
        for index, (ux, vy) in enumerate(ornaments):
            rgb[shape & ((x - ux)**2 + (y - vy)**2 < 11**2)] = colors[index % 3]
        for geom in np.unique(ids[front]):
            keep = (ids == geom) & front
            body = model.body(model.geom_bodyid[geom]).name
            rgb[keep] = [233, 190, 54] if body == "gripper" else [68, 80, 90]
        output = BytesIO()
        Image.fromarray(rgb.reshape(LENS.height, LENS.width, 3)).save(
            output, format="JPEG", quality=96)

        # Score from all known printed points, independent of rendered pixels.
        point_camera = ((self.points @ self.reference_axes.T + self.reference_eye - eye)
                        @ axes)
        u, v = self._project(point_camera)
        visible = ((u >= 0) & (u < LENS.width) & (v >= 0) &
                   (v < LENS.height) & (point_camera[:, 2] > 0))
        score = {"inside": float(visible.mean()),
                 "hidden": int((front & shape).sum()),
                 "edges": [float(edge) for edge in
                           (u.min(), v.min(), u.max(), v.max())]}
        return output.getvalue(), score
