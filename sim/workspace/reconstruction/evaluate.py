"""Post-run, simulator-only comparison of an image-derived map with a withheld view.

Nothing in this module is called by the estimator or the survey policy. The
reference renderer and physical scene units stay behind this evaluation boundary.
"""

from __future__ import annotations

import numpy as np

from sim.workspace.exploration_scene import STEP


# One pixel here represents 4 x 4 full-resolution pixels. The same sample grid
# and denominator are used for textured patches and the sparse comparison.
SAMPLE_STRIDE = 4
WITHHELD_OFFSET = (0.23, -0.17, 0.0)
DEPTH_TOLERANCE = 0.18  # simulator units, reported as an experimental choice


def _empty_metrics():
    return dict(supported_pixels=0, supported_area=0.0, coverage_fraction=0.0,
                accurate_coverage_fraction=0.0, median_surface_error=None,
                p90_surface_error=None, median_color_error=None,
                false_surface_pixels=0, false_surface_area=0.0,
                false_gap_fraction=0.0, per_face={})


def _alignment(frames):
    """One origin and one image baseline for the last epoch, after survey ends."""
    if not frames:
        return None
    epoch = frames[-1]["epoch"]
    origin = next((frame for frame in frames if frame["epoch"] == epoch
                   and frame.get("origin") and frame["origin"]["at_ms"] == frame["at_ms"]
                   and frame["origin"]["camera_id"] == frame["camera_id"]
                   and frame["origin"]["vehicle_id"] == frame["vehicle_id"]), None)
    if origin is None:
        return None
    origin_xy = np.asarray(origin["survey"]["slide_steps"], dtype=float) * STEP
    first_pair = next((frame for frame in frames if frame["epoch"] == epoch
                       and frame["status"] == "mapped" and frame.get("pose") is not None), None)
    if first_pair is None:
        return None
    translation = np.linalg.norm(np.asarray(first_pair["pose"], dtype=float)[:, 3])
    pair_xy = np.asarray(first_pair["survey"]["slide_steps"], dtype=float) * STEP
    baseline = float(np.linalg.norm(pair_xy - origin_xy))
    if not np.isfinite(translation) or translation <= 1e-9 or baseline <= 0:
        return None
    return epoch, origin_xy, baseline / translation


def _project(points, lens, offset, scale):
    xyz = np.asarray(points, dtype=float) * scale - offset
    with np.errstate(divide="ignore", invalid="ignore"):
        uv = np.column_stack((lens.cx + lens.fx * xyz[:, 0] / xyz[:, 2],
                              lens.cy + lens.fy * xyz[:, 1] / xyz[:, 2]))
    return xyz[:, 2], uv


def _render_patches(patches, lens, offset, scale, shape):
    height, width = shape
    z_buffer = np.full((height, width), np.inf, np.float32)
    rgb_buffer = np.zeros((height, width, 3), np.uint8)
    if len(patches) == 0:
        return z_buffer, rgb_buffer
    # Test only the actual quadrilateral footprint at sample locations. Rounding
    # vertices on a coarse image would inflate small 1-2 pixel patches.
    valid = np.isfinite(patches).all(axis=1)
    patches = patches[valid]
    if len(patches) == 0:
        return z_buffer, rgb_buffer
    z, center = _project(patches[:, :3], lens, offset, scale)
    zu, end_u = _project(patches[:, :3] + patches[:, 3:6], lens, offset, scale)
    zv, end_v = _project(patches[:, :3] + patches[:, 6:9], lens, offset, scale)
    center /= SAMPLE_STRIDE
    u = end_u / SAMPLE_STRIDE - center
    v = end_v / SAMPLE_STRIDE - center
    det = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    finite = ((z > 0) & (zu > 0) & (zv > 0) & np.isfinite(center).all(axis=1)
              & np.isfinite(u).all(axis=1) & np.isfinite(v).all(axis=1)
              & (np.abs(det) > 1e-9))
    patches, z, center, u, v, det = (array[finite] for array in (patches, z, center, u, v, det))
    if len(patches) == 0:
        return z_buffer, rgb_buffer
    # Most footprints are smaller than one sample pixel. Broader patches get
    # candidate pixels from their projected bounds, with a finite radius cap.
    reach = np.abs(u) + np.abs(v)
    max_radius = min(4, max(1, int(np.ceil(np.max(reach) + .5))))
    ids = []
    depths = []
    rows = []
    rounded = np.rint(center).astype(np.int32)
    for dy in range(-max_radius, max_radius + 1):
        for dx in range(-max_radius, max_radius + 1):
            x = rounded[:, 0] + dx
            y = rounded[:, 1] + dy
            displacement_x = x - center[:, 0]
            displacement_y = y - center[:, 1]
            alpha = (displacement_x * v[:, 1] - displacement_y * v[:, 0]) / det
            beta = (u[:, 0] * displacement_y - u[:, 1] * displacement_x) / det
            inside = ((x >= 0) & (x < width) & (y >= 0) & (y < height)
                      & (np.abs(alpha) <= 1) & (np.abs(beta) <= 1))
            rows_here = np.flatnonzero(inside)
            if len(rows_here):
                ids.append(y[inside] * width + x[inside])
                depths.append(z[inside])
                rows.append(rows_here)
    if not ids:
        return z_buffer, rgb_buffer
    ids = np.concatenate(ids)
    depths = np.concatenate(depths)
    rows = np.concatenate(rows)
    order = np.lexsort((depths, ids))
    selected = order[np.unique(ids[order], return_index=True)[1]]
    z_buffer.flat[ids[selected]] = depths[selected]
    rgb_buffer.reshape((-1, 3))[ids[selected]] = np.clip(patches[rows[selected], 9:12], 0, 255).astype(np.uint8)
    return z_buffer, rgb_buffer


def _render_sparse(points, lens, offset, scale, shape):
    height, width = shape
    z_buffer = np.full((height, width), np.inf, np.float32)
    rgb_buffer = np.zeros((height, width, 3), np.uint8)
    if len(points) == 0:
        return z_buffer, rgb_buffer
    z, uv = _project(points[:, :3], lens, offset, scale)
    for i in range(len(points)):
        if z[i] <= 0 or not np.isfinite(uv[i]).all():
            continue
        x, y = np.rint(uv[i] / SAMPLE_STRIDE).astype(int)
        if 0 <= x < width and 0 <= y < height and z[i] < z_buffer[y, x]:
            z_buffer[y, x] = z[i]
            rgb_buffer[y, x] = np.clip(points[i, 3:6], 0, 255).astype(np.uint8)
    return z_buffer, rgb_buffer


def _metrics(z_est, rgb_est, rgb_true, z_true, faces, lens):
    metrics = _empty_metrics()
    surface = z_true > 0
    gap = ~surface
    predicted = np.isfinite(z_est)
    overlap = predicted & surface
    error = np.abs(z_est[overlap] - z_true[overlap])
    accurate = overlap & (np.abs(z_est - z_true) <= DEPTH_TOLERANCE)
    pixel_area = (z_true.astype(float) ** 2) / (lens.fx * lens.fy) * SAMPLE_STRIDE**2
    predicted_area = (z_est.astype(float) ** 2) / (lens.fx * lens.fy) * SAMPLE_STRIDE**2
    metrics.update(
        visible_pixels=int(np.count_nonzero(surface)),
        visible_area=float(np.sum(pixel_area[surface])),
        gap_pixels=int(np.count_nonzero(gap)),
        supported_pixels=int(np.count_nonzero(overlap)),
        supported_area=float(np.sum(pixel_area[overlap])),
        coverage_fraction=float(np.count_nonzero(overlap) / max(1, np.count_nonzero(surface))),
        accurate_coverage_fraction=float(np.count_nonzero(accurate) / max(1, np.count_nonzero(surface))),
        median_surface_error=float(np.median(error)) if len(error) else None,
        p90_surface_error=float(np.percentile(error, 90)) if len(error) else None,
        false_surface_pixels=int(np.count_nonzero(predicted & gap)),
        false_surface_area=float(np.sum(predicted_area[predicted & gap])),
        false_gap_fraction=float(np.count_nonzero(predicted & gap) / max(1, np.count_nonzero(gap))),
    )
    if np.any(overlap):
        color_error = np.abs(rgb_est[overlap].astype(float) - rgb_true[overlap, ::-1].astype(float))
        metrics["median_color_error"] = float(np.median(np.mean(color_error, axis=1)))
    for face in np.unique(faces[surface]):
        on_face = surface & (faces == face)
        valid = on_face & predicted
        face_error = np.abs(z_est[valid] - z_true[valid])
        metrics["per_face"][str(int(face))] = dict(
            visible_pixels=int(np.count_nonzero(on_face)),
            supported_pixels=int(np.count_nonzero(valid)),
            coverage_fraction=float(np.count_nonzero(valid) / max(1, np.count_nonzero(on_face))),
            median_surface_error=float(np.median(face_error)) if len(face_error) else None,
        )
    return metrics


def evaluate(scene, lens, frames, patches):
    """Score the final map against one uncaptured translated view.

    `patches` is active Nx12 [center XYZ, half-U XYZ, half-V XYZ, RGB].
    Returned error and area units use the simulator's scene coordinates, which
    the estimator never receives. Coverage and errors are separately reported.
    """
    if not frames or frames[-1].get("survey", {}).get("direction") is not None:
        raise ValueError("Evaluate only a completed autonomous survey")
    align = _alignment(frames)
    if align is None:
        return dict(available=False, evaluation_reason="no_registered_translation",
                    surface=_empty_metrics(), sparse=_empty_metrics())
    epoch, origin_xy, scale = align
    offset = np.array([*WITHHELD_OFFSET[:2], 0.0], float)
    at = np.array([*origin_xy, 0.0], float) + offset
    rgb, depth, faces = scene.reference(lens, tuple(map(float, at)))
    if rgb.shape[:2] != (lens.height, lens.width) or depth.shape != rgb.shape[:2] or faces.shape != depth.shape:
        raise ValueError("Simulator reference shape differs from lens")
    rgb_true = rgb[::SAMPLE_STRIDE, ::SAMPLE_STRIDE]
    z_true = depth[::SAMPLE_STRIDE, ::SAMPLE_STRIDE]
    face_true = faces[::SAMPLE_STRIDE, ::SAMPLE_STRIDE]
    patch_array = np.asarray(patches, dtype=float).reshape((-1, 12))
    final = frames[-1]
    sparse = np.asarray(final["points"], dtype=float).reshape((-1, 6))
    surface_z, surface_rgb = _render_patches(patch_array, lens, offset, scale, z_true.shape)
    sparse_z, sparse_rgb = _render_sparse(sparse, lens, offset, scale, z_true.shape)
    return dict(available=True, epoch=epoch, scale_scene_units_per_map_unit=scale,
                withheld_offset_scene_units=list(WITHHELD_OFFSET), sample_stride=SAMPLE_STRIDE,
                accurate_depth_tolerance_scene_units=DEPTH_TOLERANCE,
                surface=_metrics(surface_z, surface_rgb, rgb_true, z_true, face_true, lens),
                sparse=_metrics(sparse_z, sparse_rgb, rgb_true, z_true, face_true, lens))


class PanelReference:
    """Held-out truth for the shared camera-review challenge's parallel panels."""

    def __init__(self, scene):
        self.scene = scene

    def reference(self, lens, xyz):
        # The challenge fills the field with a background panel. There may be
        # zero known gap pixels. Report the denominator alongside the error.
        import cv2 as cv
        color = cv.imdecode(np.frombuffer(self.scene.view(lens, xyz), np.uint8), cv.IMREAD_COLOR)
        depth = np.zeros(color.shape[:2], np.float32)
        labels = np.zeros_like(depth, np.int32)
        x = (np.arange(lens.width) - lens.cx) / lens.fx
        y = (np.arange(lens.height) - lens.cy) / lens.fy
        for index, panel in enumerate(self.scene._surfaces, 1):
            z = panel.z - xyz[2]
            inside_x = np.abs(x*z + xyz[0] - panel.x) <= panel.width/2
            inside_y = np.abs(y*z + xyz[1] - panel.y) <= panel.height/2
            visible = inside_x[None, :] & inside_y[:, None] & ((depth == 0) | (depth > z))
            depth[visible], labels[visible] = z, index
        return color, depth, labels
