"""Nominal, image-only SO-101 wrist stereo in the measured base frame (mm).

The saved encoder model and B0033 mount are provisional. Points are visual
evidence, never proof that an unobserved path is clear.
"""

from dataclasses import dataclass
from io import BytesIO
from math import tan, radians

import mujoco as mj
import numpy as np
from PIL import Image

from sim.so101.planning.bench import model_for
from sim.so101.twin.profile import PROFILE, model_angles_deg


WIDTH, HEIGHT = 160, 120
FOCAL = WIDTH / (2 * tan(radians(53.5) / 2))
PRINCIPAL = np.array([(WIDTH - 1) / 2, (HEIGHT - 1) / 2])


@dataclass
class View:
    capture: int
    eye: np.ndarray
    axes: np.ndarray  # columns: camera right, image down, forward
    rgb: np.ndarray
    measured_deg: np.ndarray

    def project(self, xyz_mm):
        point = np.asarray(xyz_mm, dtype=float)
        if point.shape != (3,) or not np.isfinite(point).all():
            return None
        local = (point - self.eye) @ self.axes
        if local[2] <= 0:
            return None
        uv = PRINCIPAL + FOCAL * local[:2] / local[2]
        if not (0 <= uv[0] < WIDTH and 0 <= uv[1] < HEIGHT):
            return None
        return float(uv[0]), float(uv[1]), float(local[2])


class WristGeometry:
    """Recompute camera pose from paired encoder counts, without a live device."""

    def __init__(self):
        self.model = model_for([])
        self.data = mj.MjData(self.model)

    def eye(self, counts):
        self.data.qpos[:] = np.radians(model_angles_deg(self.model, counts))
        mj.mj_fwdPosition(self.model, self.data)
        return self.data.camera("wrist").xpos.copy() * 1000

    def view(self, sample):
        capture = sample["capture"]
        ms = sample.get("ms", capture)
        if (not isinstance(capture, int) or isinstance(capture, bool) or capture < 0
                or not isinstance(ms, int) or isinstance(ms, bool)
                or abs(capture - ms) > 250
                or sample.get("id", PROFILE["arm_id"]) != PROFILE["arm_id"]):
            raise ValueError("Unpaired wrist sample")
        counts = sample["row"][0]
        angles = model_angles_deg(self.model, counts)
        with Image.open(BytesIO(sample["jpeg"])) as image:
            if image.format != "JPEG" or image.width * 3 != image.height * 4:
                raise ValueError("Expected a 4:3 wrist JPEG")
            rgb = np.asarray(image.convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR),
                             dtype=np.uint8)
        eye = self.eye(counts)
        camera = self.data.camera("wrist")
        axes = camera.xmat.reshape(3, 3) * [1, -1, -1]
        return View(capture, eye, axes.copy(), rgb, angles.copy())


def _features(view):
    rgb = view.rgb
    if rgb.shape != (HEIGHT, WIDTH, 3) or rgb.dtype != np.uint8:
        raise ValueError("Expected 120x160 RGB bytes")
    # Widen every channel before weighting. Mirror the browser's Math.round
    # for nonnegative intensities, including exact half steps.
    gray = np.floor((rgb.astype(float) @ [3, 6, 1] + 5) / 10)
    dx = np.abs(gray[5:115, 3:153] - gray[5:115, 7:157])
    dy = np.abs(gray[3:113, 5:155] - gray[7:117, 5:155])
    cross = np.abs(gray[3:113, 3:153] - gray[7:117, 7:157])
    score = np.minimum(dx + cross, dy + cross)
    yy, xx = np.where(score > 35)
    order = np.argsort(-score[yy, xx], kind="stable")
    selected = []
    for index in order:
        x, y = int(xx[index]) + 5, int(yy[index]) + 5
        if any(abs(x - q[0]) < 6 and abs(y - q[1]) < 6 for q in selected):
            continue
        selected.append((x, y))
        if len(selected) == 160:
            break
    if not selected:
        return np.empty((0, 2)), np.empty((0, 25)), np.empty((0, 3), np.uint8)
    pixels = np.asarray(selected, dtype=float)
    patches = np.stack([gray[y-2:y+3, x-2:x+3].reshape(25) for x, y in selected])
    patches -= patches.mean(axis=1, keepdims=True)
    colors = np.stack([rgb[y, x] for x, y in selected])
    return pixels, patches, colors


def triangulate_pair(a, b):
    """Return supported (base XYZ mm, RGB) pairs, or [] on weak evidence."""
    baseline = np.linalg.norm(b.eye - a.eye)
    if not 12 <= baseline <= 250 or b.capture <= a.capture:
        return []
    pa, patches_a, _ = _features(a)
    pb, patches_b, colors_b = _features(b)
    if not len(pa) or len(pb) < 2:
        return []
    costs = ((patches_a[:, None, :] - patches_b[None, :, :]) ** 2).mean(axis=2)
    order = np.argsort(costs, axis=1)
    first, second = order[:, 0], order[:, 1]
    valid = (costs[np.arange(len(pa)), first] < 900) & (
        costs[np.arange(len(pa)), first] < .65 * costs[np.arange(len(pa)), second])
    ranked = np.argsort(costs[np.arange(len(pa)), first], kind="stable")
    used = set()
    estimates = []
    for i in ranked:
        j = int(first[i])
        if not valid[i] or j in used:
            continue
        used.add(j)
        if np.linalg.norm(pa[i] - pb[j]) < 2:
            continue
        u = a.axes @ np.array([(pa[i, 0]-PRINCIPAL[0])/FOCAL,
                               (pa[i, 1]-PRINCIPAL[1])/FOCAL, 1.])
        v = b.axes @ np.array([(pb[j, 0]-PRINCIPAL[0])/FOCAL,
                               (pb[j, 1]-PRINCIPAL[1])/FOCAL, 1.])
        u /= np.linalg.norm(u)
        v /= np.linalg.norm(v)
        dot = float(u @ v)
        den = 1 - dot * dot
        if den < .0007:
            continue
        delta = b.eye - a.eye
        bu, bv = delta @ u, delta @ v
        ta, tb = (bu - dot * bv) / den, (dot * bu - bv) / den
        if not (70 <= ta <= 2000 and 70 <= tb <= 2000):
            continue
        p1, p2 = a.eye + ta * u, b.eye + tb * v
        gap = np.linalg.norm(p1 - p2)
        if gap > 12 or gap > min(ta, tb) * .035:
            continue
        xyz = (p1 + p2) / 2
        projections = [a.project(xyz), b.project(xyz)]
        if any(p is None for p in projections):
            continue
        if (np.linalg.norm(np.asarray(projections[0][:2]) - pa[i]) > 2.5
                or np.linalg.norm(np.asarray(projections[1][:2]) - pb[j]) > 2.5):
            continue
        estimates.append((xyz, colors_b[j]))
    if len(estimates) < 8:
        return []
    cells = {tuple(np.floor(((xyz - b.eye) @ b.axes)[:2] / 100).astype(int))
             for xyz, _ in estimates}
    if len(cells) < 3:
        return []
    return [(xyz.tolist(), color.tolist()) for xyz, color in estimates]
