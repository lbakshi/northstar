"""Practice stereo from two measured wrist exposures. Depth is advisory only."""

from io import BytesIO

import numpy as np
from PIL import Image
import mujoco as mj

from .bench import model_for
from ..twin.profile import bounds_deg
from .wrist import LENS, optics


def _empty():
    return np.empty((0, 3), dtype=float)


def _read(view, model):
    if (not isinstance(view, dict) or view.get("simulation") is not True
            or view.get("motion_permitted") is not False
            or type(view.get("capture")) is not int or view["capture"] < 0
            or view.get("id") != LENS.vehicle_id):
        raise ValueError("Unpaired Practice exposure")
    angles = np.asarray(view["measured_deg"])
    if angles.shape != (6,) or angles.dtype.kind not in "iuf" or not np.isfinite(angles).all():
        raise ValueError("Invalid measured pose")
    limits = bounds_deg(model)
    if np.any(angles < limits[:, 0]) or np.any(angles > limits[:, 1]):
        raise ValueError("Pose outside Practice limits")
    data = mj.MjData(model)
    data.qpos[:] = np.radians(angles)
    mj.mj_forward(model, data)
    eye, axes = optics(data)
    with Image.open(BytesIO(view["jpeg"])) as image:
        if image.format != "JPEG" or image.size != (LENS.width, LENS.height):
            raise ValueError("Unexpected wrist image")
        gray = np.asarray(image.convert("L"), dtype=np.float32)
    return gray, eye, axes


def _periodic(image):
    """A tiled field can have a unique-looking peak on one epipolar line.

    Test the entire image for displaced copies of its edges first. Applying
    the negative Laplacian to autocorrelation gives the summed horizontal
    and vertical gradient correlations, suppressing smooth backgrounds.
    """
    corr = np.fft.irfft2(np.abs(np.fft.rfft2(image.astype(float))) ** 2)
    edges = 4 * corr
    for axis in (0, 1):
        edges -= np.roll(corr, 1, axis) + np.roll(corr, -1, axis)
    energy = edges[0, 0]
    # Ignore the central peak and its neighbours within one patch radius.
    edges = np.fft.fftshift(edges)
    y, x = (n // 2 for n in edges.shape)
    edges[y-8:y+9, x-8:x+9] = 0
    return energy <= 0 or edges.max() > .55 * energy


def _corners(image):
    # Pick one high-contrast, two-dimensional detail per 20-pixel cell.
    dx = image[1:-1, 2:] - image[1:-1, :-2]
    dy = image[2:, 1:-1] - image[:-2, 1:-1]
    score = np.minimum(dx * dx, dy * dy)
    found = []
    for y in range(18, image.shape[0] - 18, 20):
        for x in range(18, image.shape[1] - 18, 20):
            tile = score[y - 1:y + 19, x - 1:x + 19]
            index = np.argmax(tile)
            strength = tile.flat[index]
            if strength > 180:
                row, col = np.unravel_index(index, tile.shape)
                found.append((float(strength), x + col, y + row))
    return [(x, y) for _, x, y in sorted(found, reverse=True)[:240]]


def _patch(image, x, y, radius=8):
    x, y = int(round(x)), int(round(y))
    if (x < radius or y < radius or x + radius >= image.shape[1]
            or y + radius >= image.shape[0]):
        return None
    patch = image[y-radius:y+radius+1, x-radius:x+radius+1].ravel()
    patch = patch - patch.mean()
    norm = np.linalg.norm(patch)
    return patch / norm if norm > 90 else None


def _ray(pixel, axes):
    u, v = pixel
    direction = axes @ np.array([(u - LENS.cx) / LENS.fx,
                                 (v - LENS.cy) / LENS.fy, 1.])
    return direction / np.linalg.norm(direction)


def _pixel(point, eye, axes):
    local = axes.T @ (point - eye)
    if local[2] <= 0:
        return None
    return np.array([LENS.cx + LENS.fx * local[0] / local[2],
                     LENS.cy + LENS.fy * local[1] / local[2]])


def _triangulate(a, b, eye_a, axes_a, eye_b, axes_b):
    ray_a, ray_b = _ray(a, axes_a), _ray(b, axes_b)
    cosine = float(ray_a @ ray_b)
    if cosine > .99985:  # Less than one degree of parallax.
        return None
    solution = np.linalg.lstsq(np.column_stack((ray_a, -ray_b)), eye_b - eye_a,
                               rcond=None)[0]
    if (solution < 40).any() or (solution > 900).any():
        return None
    point_a, point_b = eye_a + solution[0] * ray_a, eye_b + solution[1] * ray_b
    point = (point_a + point_b) / 2
    if (np.linalg.norm(point_a-point_b) > 2.5
            or np.linalg.norm(_pixel(point, eye_a, axes_a) - a) > 1.5
            or np.linalg.norm(_pixel(point, eye_b, axes_b) - b) > 1.5):
        return None
    return point


def triangulate(first, second, cancelled=lambda: False):
    """Return supported image matches in the arm base frame, or an empty (0,3).

    The input is deliberately Practice-only. Unknown or conflicting evidence
    produces no point; these points never certify obstacle clearance.
    """
    if cancelled():
        return _empty()
    try:
        if (first["id"] != second["id"] or first["jpeg"] == second["jpeg"]
                or second["capture"] <= first["capture"]
                or second["capture"] - first["capture"] > 15000):
            return _empty()
        model = model_for([])
        image_a, eye_a, axes_a = _read(first, model)
        image_b, eye_b, axes_b = _read(second, model)
    except (KeyError, TypeError, ValueError, OSError):
        return _empty()
    baseline = np.linalg.norm(eye_b-eye_a)
    if baseline < 4 or baseline > 100 or _periodic(image_a) or _periodic(image_b):
        return _empty()
    points = []
    claimed = set()
    for a in _corners(image_a):
        if cancelled():
            return _empty()
        template = _patch(image_a, *a)
        if template is None:
            continue
        ray = _ray(a, axes_a)
        # Sample a range of plausible scene depths, then search adjacent pixels.
        projected = [_pixel(eye_a + depth * ray, eye_b, axes_b)
                     for depth in np.geomspace(45, 850, 200)]
        candidates = set()
        for pixel in projected:
            if pixel is not None:
                x, y = np.rint(pixel).astype(int)
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        candidates.add((x+dx, y+dy))
        scored = []
        for b in candidates:
            patch = _patch(image_b, *b)
            if patch is not None:
                scored.append((float(template @ patch), b))
        if len(scored) < 2:
            continue
        scored.sort(reverse=True)
        best, b = scored[0]
        # A distinct second peak has to be well below the best one.
        rival = max((score for score, other in scored[1:]
                     if np.linalg.norm(np.subtract(b, other)) > 4), default=-1.)
        if (best < .87 or best-rival < .055 or b in claimed
                or np.linalg.norm(np.subtract(a, b)) < 3):
            continue
        point = _triangulate(a, b, eye_a, axes_a, eye_b, axes_b)
        if point is None:
            continue
        claimed.add(b)
        points.append(point)
    if len(points) < 8:
        return _empty()
    return np.asarray(points)
