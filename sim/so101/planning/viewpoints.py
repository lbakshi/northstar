"""Advisory wrist views on the simulated one-post bench. No execution or scene access."""
from base64 import b64decode
from dataclasses import replace
from io import BytesIO
from itertools import product
from math import hypot, isfinite
from numbers import Real

import mujoco as mj
import numpy as np
from PIL import Image

from interfaces.observations.camera import Exposure
from . import plan
from .bench import Bench, PROFILE, model_for
from .wrist import LENS, WRIST, locate, optics
from ..twin.profile import bounds_deg


# Visible table samples, in image coordinates. Relative surfaces can explain
# supported directions but cannot provide a distance for collision checking.
COLS, ROWS = 12, 9
SIZE = np.array([LENS.width, LENS.height])
FOCAL = np.array([LENS.fx, LENS.fy])
PRINCIPAL = np.array([LENS.cx, LENS.cy])
UNCERTAINTY = WRIST["uncertainty_mm"]


def _support(surface, at_ms):
    seen = np.zeros((ROWS, COLS), bool)
    if surface is None:
        return seen, False
    if (not isinstance(surface, dict) or surface.get("simulation") is not True
            or surface.get("motion_permitted") is not False
            or surface.get("vehicle_id") != LENS.vehicle_id or surface.get("camera_id") != LENS.camera_id
            or surface.get("calibration") != LENS.calibration or type(surface.get("at_ms")) is not int
            or surface["at_ms"] != at_ms or surface.get("units") != "initial_baseline"
            or surface.get("frame") != "first_camera_right_down_forward"
            or any(type(surface.get(k)) is not bool for k in ("pending_change", "disputed", "stale"))
            or type(surface.get("patch_count")) is not int or surface["patch_count"] < 0
            or not isinstance(surface.get("patches_b64"), str)):
        raise ValueError("Expected the matching synthetic relative surface snapshot")
    conflict = surface["pending_change"] or surface["disputed"]
    data = b64decode(surface["patches_b64"], validate=True)
    if len(data) != 40 * surface["patch_count"]:
        raise ValueError("Inconsistent patch count")
    if not data or surface.get("pose") is None or surface["stale"]:
        return seen, conflict
    pose = np.asarray(surface["pose"], float)
    xyz = np.frombuffer(data, "<f4").reshape(-1, 10)[:, :3]
    if pose.shape != (3, 4) or not np.isfinite(pose).all() or not np.isfinite(xyz).all():
        raise ValueError("Invalid relative patch projection")
    camera = xyz @ pose[:, :3].T + pose[:, 3]
    front = camera[camera[:, 2] > 0]
    uv = front[:, :2] / front[:, 2:] * FOCAL + PRINCIPAL
    inside = uv[((uv >= 0) & (uv < SIZE)).all(axis=1)]
    x, y = (inside / SIZE * (COLS, ROWS)).astype(int).T
    seen[y, x] = True
    return seen, conflict


def _plane(uv, eye, axes, height):
    rays = np.column_stack(((uv - PRINCIPAL) / FOCAL, np.ones(len(uv)))) @ axes.T
    valid = (rays[:, 2] < -1e-4) & (eye[2] > height)
    return valid, eye + rays[valid] * ((height - eye[2]) / rays[valid, 2:])


def _bounded_cap(rgb, eye, axes, prior):
    """A partial disk can constrain a prior for observation only, never finish a task leg."""
    r, g, b = rgb.transpose(2, 0, 1)
    v, u = np.where((r > 185) & (g < 95) & (b < 90))
    if len(u) < 50:
        return False
    valid, points = _plane(np.column_stack((u, v)), eye, axes, prior.height_mm)
    if not valid.all():
        return False
    # The true center must be inside a radius-sized disk around EVERY
    # observed cap pixel. Intersect outer boxes and tighten each coordinate
    # using its minimum possible distance on the other axis.
    xy = points[:, :2] - (prior.x_mm, prior.y_mm)
    radius = prior.radius_mm + .1  # nominal synthetic raster tolerance in mm
    low, high = xy.max(0) - radius, xy.min(0) + radius
    for _ in range(2):
        distance = np.maximum(0, np.maximum(low - xy, xy - high))
        if (low > high).any() or (distance > radius).any():
            return False
        span = np.sqrt(radius**2 - distance[:, ::-1]**2)
        low = np.maximum(low, (xy - span).max(0))
        high = np.minimum(high, (xy + span).min(0))
    return bool((low <= high).all() and np.linalg.norm(np.maximum(abs(low), abs(high))) <= UNCERTAINTY)


def _pose(model, data, measured):
    data.qpos[:] = np.radians(measured)
    mj.mj_fwdPosition(model, data)
    return optics(data)


def _table(rgb, eye, axes, supported):
    # Only backproject the known printed table in this fixture, never the jaws
    # or unknown pixels. Retain unsupported rays as priorities for stereo.
    uv = (np.indices((ROWS, COLS))[::-1].reshape(2, -1).T + .5) * SIZE / (COLS, ROWS)
    u, v = uv.astype(int).T
    colors = rgb[v, u].astype(float)
    printed = np.minimum(np.linalg.norm(colors - [59, 75, 87], axis=1),
                         np.linalg.norm(colors - [122, 138, 150], axis=1)) < 15
    valid, points = _plane(uv[printed], eye, axes, 0)
    missing = ~supported.ravel()[printed][valid]
    # A gap toward one edge needs a directed view. Scattered gaps benefit
    # more from keeping a broad overlap with the previous image.
    pixels = uv[printed][valid] / SIZE
    directed = missing.any() and np.linalg.norm(pixels[missing].mean(0) - pixels.mean(0)) > 1/6
    return points, missing, directed


def _parallax(center, history, eye):
    old = center - np.asarray(history)
    new = center - eye
    return np.linalg.norm(np.cross(old, new), axis=1) / (
        np.linalg.norm(old, axis=1) * np.linalg.norm(new))


def _ranked(model, data, bounds, measured, post, history, rgb, coverage, conflict):
    """Compare predicted overlap and parallax. No future image or hidden model is sampled."""
    table, missing, directed = coverage
    xy = (post.x_mm, post.y_mm)
    center = np.array([*xy, post.height_mm])
    theta = np.arange(24)*np.pi/12
    ring = center + (post.radius_mm + UNCERTAINTY) * np.column_stack(
        (np.cos(theta), np.sin(theta), np.zeros_like(theta)))
    # The jaws occupy the same image region with a fixed aperture and rigid
    # camera mount. Reject projected caps crossing the current jaw silhouette.
    r, g, b = rgb.astype(int).transpose(2, 0, 1)
    jaw = ((r > 165) & (g > 125) & (b < 100)) | ((r >= 45) & (r < 70) & (b < 75))
    points = np.vstack([ring, center, table])
    _, current = _pose(model, data, measured)
    views = []
    for pan, lift, elbow, flex in product((-5, 0, 5), repeat=4):
        delta = np.array([pan, lift, elbow, flex, 0, 0])
        goal = measured + delta
        if not delta.any() or (goal < bounds[:, 0]).any() or (goal > bounds[:, 1]).any():
            continue
        eye, axes = _pose(model, data, goal)
        camera = (points - eye) @ axes
        uv = camera[:, :2] / np.maximum(camera[:, 2:], 1e-6) * FOCAL + PRINCIPAL
        inside = (camera[:, 2] > 0) & ((uv >= 5) & (uv < SIZE-5)).all(axis=1)
        u, v = uv[inside].astype(int).T
        inside[inside] = ~jaw[v, u]
        if not inside[:len(ring)+1].all():
            continue
        # Translation with enough angular separation from all accepted views.
        separation = _parallax(center, history, eye)
        if separation.min() <= np.sin(np.radians(1.5)):
            continue
        overlap = inside[len(ring)+1:]
        if overlap.sum() < 12:
            continue
        margin = np.minimum(uv[:len(ring)]/SIZE, 1-uv[:len(ring)]/SIZE).min()
        # Prefer independent evidence across the image when the map disagrees.
        # Otherwise direct stereo overlap toward the missing parts of the table.
        if conflict:
            benefit = overlap.sum()*min(separation.min()/.12, 1)
        elif directed:
            rays = uv[len(ring)+1:][overlap & missing] / SIZE
            benefit = 4*np.minimum(rays, 1-rays).min(axis=1).sum()
        else:
            benefit = np.count_nonzero(overlap & missing)
        # Favor lateral stereo for localized gaps and after an unproductive pair.
        if directed or (len(history) > 1 and missing.all()):
            baseline = eye - history[-1]
            forward = abs(baseline @ (current[:, 2]+axes[:, 2])) / (2*np.linalg.norm(baseline))
            benefit -= 40*forward
        utility = (benefit + .3*overlap.sum() + 35*min(separation.min(), .2)
                   + 12*margin - .1*np.abs(delta).sum())
        views.append((float(utility), goal.tolist(), int(np.count_nonzero(overlap & missing))))
    return sorted(views, reverse=True)


class WristViewpoints:
    """One budget per offline Practice run. Only settled decision frames belong here."""
    def __init__(self, budget=4):
        if type(budget) is not int or not 1 <= budget <= 40:
            raise ValueError("Expected an image budget from 1 to 40")
        self.budget = budget
        self.last_ms = -1
        self.observations = 0
        self.prior = None
        self.history = []
        self.model = model_for([])
        self.data = mj.MjData(self.model)
        self.bounds = bounds_deg(self.model)

    def observe(self, frame, measured_deg, at_ms, surface=None):
        """Return a JSON-compatible view proposal. This method never drives the arm."""
        if (not isinstance(frame, Exposure) or frame.camera != LENS or frame.time_source != "synthetic"
                or type(at_ms) is not int or at_ms != frame.at_ms or at_ms <= self.last_ms
                or self.observations >= self.budget):
            raise ValueError("Expected a fresh paired synthetic wrist frame within the image budget")
        if (not isinstance(measured_deg, (tuple, list, np.ndarray)) or np.shape(measured_deg) != (6,)
                or any(isinstance(v, bool) or not isinstance(v, Real) or not isfinite(v) for v in measured_deg)):
            raise ValueError("Expected six finite measured joint angles")
        measured = np.asarray(measured_deg, float)
        if (measured < self.bounds[:, 0]).any() or (measured > self.bounds[:, 1]).any():
            raise ValueError("Wrist pose outside joint limits")
        seen, conflict = _support(surface, at_ms)
        try:
            with Image.open(BytesIO(frame.jpeg)) as image:
                if image.size != tuple(SIZE) or image.format != "JPEG":
                    raise ValueError("Unexpected wrist image")
                rgb = np.asarray(image.convert("RGB"))
        except OSError as error:
            raise ValueError("Unreadable wrist JPEG") from error

        self.last_ms = at_ms
        self.observations += 1
        result = dict(simulation=True, motion_permitted=False, vehicle_id=LENS.vehicle_id,
                      camera_id=LENS.camera_id, calibration=LENS.calibration, at_ms=at_ms,
                      measured_deg=measured.tolist(), observations=self.observations, budget=self.budget,
                      frame=PROFILE["frame"], viewpoint_deg=None, route_deg=[], uncertainty_mm=None)
        eye, axes = _pose(self.model, self.data, measured)
        partial = False
        try:
            post = locate(frame, measured, at_ms)
        except ValueError:
            if self.prior is None or not _bounded_cap(rgb, eye, axes, self.prior):
                return dict(result, reason="need_observation")
            post = self.prior
            partial = True
        if self.prior is None:
            self.prior = post
        if hypot(post.x_mm-self.prior.x_mm, post.y_mm-self.prior.y_mm) > UNCERTAINTY:
            return dict(result, reason="scene_changed")
        self.history.append(eye)
        result.update(uncertainty_mm=UNCERTAINTY, partial=partial, disputed=conflict)
        coverage = _table(rgb, eye, axes, seen)
        table, missing, _ = coverage
        center = np.array([post.x_mm, post.y_mm, post.height_mm])
        if not partial and not conflict:
            if surface is None and len(self.history) > 1 and (
                    _parallax(center, self.history[:-1], eye) > np.sin(np.radians(1.5))).any():
                return dict(result, reason="view_checked")
            if surface is not None and len(table) and not missing.any():
                return dict(result, reason="view_checked")
        if self.observations >= self.budget:
            return dict(result, reason="budget_exhausted")

        padded = replace(post, radius_mm=post.radius_mm+UNCERTAINTY,
                         height_mm=post.height_mm+UNCERTAINTY)
        try:
            bench = Bench([padded])
            if not bench.clear(measured, measured):
                return dict(result, reason="clearance_unresolved")
        except ValueError:
            return dict(result, reason="clearance_unresolved")
        choices = _ranked(self.model, self.data, bench.bounds, measured, post, self.history,
                          rgb, coverage, conflict)
        for _, goal, gain in choices[:6]:
            if not bench.clear(measured, goal):
                continue
            report = plan(measured.tolist(), goal, [padded], max_nodes=0)
            if report["reason"] == "planned":
                reason = "reveal_marker" if partial else "check_disagreement" if conflict else "missing_surface"
                return dict(result, reason=reason, viewpoint_deg=goal,
                            route_deg=[list(p) for p in report["route_deg"]],
                            expected_overlap=gain, clearance_mm=PROFILE["clearance_mm"])
        return dict(result, reason="no_checked_view")
