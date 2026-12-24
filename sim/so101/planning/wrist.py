"""A synthetic wrist exposure and a separate, known-size cap detector."""
from dataclasses import asdict, replace
from io import BytesIO
import json
from math import hypot
from pathlib import Path

import mujoco as mj
import numpy as np
from PIL import Image

from interfaces.observations.camera import Camera, Exposure
from . import plan
from .bench import Bench, PROFILE, Post, Stopped, at_start, execute, model_for

WRIST = PROFILE["wrist"]
LENS = Camera(**json.loads((Path(__file__).resolve().parents[3] /
                            "adapters/vision/wrist-v1.json").read_text()))


def optics(data):
    """MuJoCo camera pose to pinhole axes (right, down, forward) at measured joints."""
    camera = data.camera("wrist")
    return camera.xpos * 1000, camera.xmat.reshape(3, 3) * [1, -1, -1]


def capture(model, data):
    """Ray cast visible surfaces including the jaws. Send only a JPEG across the boundary."""
    eye, axes = optics(data)
    rows, cols = np.indices((LENS.height, LENS.width))
    rays = np.stack(((cols - LENS.cx) / LENS.fx, (rows - LENS.cy) / LENS.fy,
                     np.ones_like(rows)), axis=-1).reshape(-1, 3) @ axes.T
    rays /= np.linalg.norm(rays, axis=1)[:, None]
    ids = np.empty(len(rays), dtype=np.int32)
    distances = np.empty(len(rays))
    # Group 3 contains duplicate collision meshes. Keep the actual visual meshes.
    mj.mj_multiRay(model, data, eye/1000, rays.ravel(), np.array([1, 1, 1, 0, 1, 1], np.uint8),
                   1, -1, ids, distances, len(rays), 2.)
    rgb = np.full((len(rays), 3), (30, 40, 50), np.uint8)
    xyz = eye + rays * (distances[:, None] * 1000)
    # Give the two planes distinct, repeatable detail for camera matching.
    # Anchor the print to each surface so it follows the object across views.
    print_map = np.random.default_rng(101).integers(0, 2, (128, 128), dtype=np.uint8)

    def ink(points, spacing_mm):
        x, y = np.floor(points[:, :2] / spacing_mm).astype(int).T % len(print_map)
        return print_map[x, y, None]

    for i in np.unique(ids[ids >= 0]):
        hit = ids == i
        name = model.geom(i).name
        if name == "bench":
            rgb[hit] = [59, 75, 87] + ink(xyz[hit], 10) * 63
        elif name.startswith("post-"):
            top = (data.geom_xpos[i, 2] + model.geom_size[i, 1]) * 1000
            rgb[hit] = [76, 93, 79]
            cap = hit & (np.abs(xyz[:, 2] - top) < .01)
            rgb[cap] = [211, 16, 15] + ink(xyz[cap] - data.geom_xpos[i]*1000, 1) * [40, 65, 45]
        else:
            rgb[hit] = [233, 190, 54] if model.body(model.geom_bodyid[i]).name == "gripper" else [56, 60, 65]
    stream = BytesIO()
    Image.fromarray(rgb.reshape(LENS.height, LENS.width, 3)).save(stream, "JPEG", quality=94)
    return Exposure(LENS, round(data.time*1000), "synthetic", stream.getvalue())


def locate(frame, measured_deg, at_ms):
    """Recover one cap on its known plane. No world geometry or rendered depth input."""
    if (not isinstance(frame, Exposure) or frame.camera != LENS
            or frame.time_source != "synthetic" or frame.at_ms != at_ms
            or frame.camera.vehicle_id != PROFILE["arm_id"]):
        raise ValueError("Unpaired synthetic wrist frame")
    angles = np.asarray(measured_deg, dtype=float)
    if angles.shape != (6,) or not np.isfinite(angles).all():
        raise ValueError("Invalid wrist pose")
    with Image.open(BytesIO(frame.jpeg)) as image:
        if image.size != (LENS.width, LENS.height) or image.format != "JPEG":
            raise ValueError("Unexpected wrist image")
        r, g, b = np.asarray(image.convert("RGB")).transpose(2, 0, 1)
    v, u = np.where((r > 185) & (g < 95) & (b < 90))
    if (len(u) < 50 or min(u.min(), v.min()) < 2 or u.max() >= LENS.width-2
            or v.max() >= LENS.height-2):
        raise ValueError("Missing or cropped marker")
    # Recompute FK in an empty model. The scene's post location is private.
    model = model_for([])
    data = mj.MjData(model)
    data.qpos[:] = np.radians(angles)
    mj.mj_forward(model, data)
    eye, axes = optics(data)
    rays = np.column_stack(((u-LENS.cx)/LENS.fx, (v-LENS.cy)/LENS.fy, np.ones(len(u)))) @ axes.T
    height, radius = WRIST["post_height_mm"], WRIST["post_radius_mm"]
    if eye[2] <= height or (rays[:, 2] >= -1e-4).any():
        raise ValueError("No forward intersection with marker plane")
    depth = (height - eye[2]) / rays[:, 2]
    points = eye[:2] + depth[:, None] * rays[:, :2]
    # Perspective area per pixel on a horizontal plane is proportional to depth cubed.
    area = depth**3 / ((eye[2] - height)*LENS.fx*LENS.fy)
    center = np.average(points, axis=0, weights=area)
    extent = np.linalg.norm(points - center, axis=1)
    coverage = area.sum() / (np.pi * radius**2)
    if not .94 <= coverage <= 1.06 or extent.max() > radius + .6:
        raise ValueError("Incomplete or ambiguous marker")
    return Post(*map(float, center), radius, height)


def run_wrist(name, *, max_nodes, sample, on_frame):
    """A single marked post of known size. Only the renderer and scorer see its placement."""
    truth = Post(*WRIST["layouts_xy_mm"][name], WRIST["post_radius_mm"], WRIST["post_height_mm"])
    arm = at_start(model_for([truth]), WRIST["start_deg"])
    views = []
    uncertainty = WRIST["uncertainty_mm"]

    def observe():
        now = round(arm.data.time * 1000)
        measured = np.degrees(arm.data.qpos).tolist()
        frame = capture(arm.model, arm.data)
        entry = dict(at_ms=now, measured_deg=measured, camera_id=LENS.camera_id,
                     calibration=LENS.calibration)
        views.append(entry)
        if on_frame:
            on_frame(frame)
        if sample and now > 0:
            sample(arm.model, arm.data, "recheck")
        try:
            post = locate(frame, measured, now)
        except (OSError, ValueError) as error:
            entry["problem"] = str(error)
            raise Stopped("need_observation") from error
        entry["estimate"] = asdict(post)
        return post

    try:
        first = observe()
    except Stopped as stop:
        return dict(simulation=True, motion_permitted=False, profile=PROFILE["id"],
                    arm_id=PROFILE["arm_id"], scene=name, frame=PROFILE["frame"],
                    reason=str(stop), views=views, route_deg=(), preflight=None, execution=None)
    padded = replace(first, radius_mm=first.radius_mm + uncertainty,
                     height_mm=first.height_mm + uncertainty)
    report = plan(views[0]["measured_deg"], WRIST["goal_deg"], [padded], max_nodes=max_nodes)

    def confirm():
        current = observe()
        if hypot(first.x_mm-current.x_mm, first.y_mm-current.y_mm) > uncertainty:
            raise Stopped("scene_changed")

    if report["reason"] == "planned":
        result = execute(arm, report["route_deg"], checker=Bench([padded]),
                         sample=sample, recheck=confirm)
        report.update(reason=result["reason"], execution=result)
    # Never feed scoring information back into the estimator or planner.
    error = hypot(truth.x_mm-first.x_mm, truth.y_mm-first.y_mm)
    return dict(report, scene=name, views=views, first_error_mm=round(error, 4),
                uncertainty_mm=uncertainty)
