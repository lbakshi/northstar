"""Display-only stereo in the nominal SO-101 base frame. All distances are mm.

Use the encoder poses directly. Sweep planes in inverse depth, compare image
windows in both directions, then connect only locally continuous measurements.
No registration, planning or collision checks depend on these estimates.
"""

import numpy as np

from .wrist_geometry import FOCAL, HEIGHT, PRINCIPAL, WIDTH

# Keep the image grid and rays in the same pixel convention as WristGeometry.
_Y, _X = np.indices((HEIGHT, WIDTH), dtype=np.float32)
_RAYS = np.stack(((_X - PRINCIPAL[0]) / FOCAL, (_Y - PRINCIPAL[1]) / FOCAL,
                  np.ones_like(_X)), axis=-1)
_MAX_VERTICES = 8192
_MAX_TRIANGLES = 14500


def _mean(image, radius=4):
    """Local mean via a summed area table with constant memory per plane."""
    width = 2 * radius + 1
    padded = np.pad(image, (radius + 1, radius), mode="edge")
    sums = padded.cumsum(0, dtype=np.float64).cumsum(1)
    return ((sums[width:, width:] - sums[:-width, width:] -
             sums[width:, :-width] + sums[:-width, :-width]) / width**2).astype(np.float32)


def _warp(gray, u, v):
    # Fractional coordinates matter for the small wrist translation.
    x = np.clip(u, 0, WIDTH - 1.001).astype(np.int32)
    y = np.clip(v, 0, HEIGHT - 1.001).astype(np.int32)
    dx, dy = u - x.astype(np.float32), v - y.astype(np.float32)
    top = gray[y, x] * (1 - dx) + gray[y, x + 1] * dx
    bottom = gray[y + 1, x] * (1 - dx) + gray[y + 1, x + 1] * dx
    return top * (1 - dy) + bottom * dy


def _inside(u, v):
    return (u >= 4) & (u < WIDTH - 4) & (v >= 4) & (v < HEIGHT - 4)


def _sweep(target, source, scale):
    """Return optical depth and corresponding source coordinates per pixel."""
    rotation = (target.axes.T @ source.axes).astype(np.float32)
    offset = ((target.eye - source.eye) @ source.axes).astype(np.float32)
    rx, ry, rz = (_RAYS @ rotation).transpose(2, 0, 1)

    def project(inverse):
        depth = rz + offset[2] * inverse
        f = FOCAL / np.maximum(depth, .001)
        return ((rx + offset[0] * inverse) * f + PRINCIPAL[0],
                (ry + offset[1] * inverse) * f + PRINCIPAL[1], depth)

    weights = np.array([.3, .6, .1], np.float32)
    a, b = target.rgb @ weights, source.rgb @ weights
    avg = _mean(a)
    var = np.maximum(0, _mean(a * a) - avg * avg)
    # Half-pixel steps at small baselines. Bound work at large baselines.
    planes = np.linspace(scale / 2000, scale / 70, min(80, int(scale / 35) + 2), dtype=np.float32)
    scores = np.empty((len(planes), HEIGHT, WIDTH), np.float32)
    for layer, disparity in enumerate(planes):
        u, v, z = project(disparity / scale)
        match = _warp(b, u, v)
        mean = _mean(match)
        variance = np.maximum(0, _mean(match * match) - mean * mean)
        covariance = _mean(a * match) - avg * mean
        corr = covariance / np.sqrt(var * variance + 1.)
        scores[layer] = np.where(_inside(u, v) & (z > 0) & (variance > 6),
                                 corr - np.abs(mean - avg) / 150, -2)

    best = scores.argmax(axis=0)
    yy, xx = np.indices(best.shape)
    peak = scores[best, yy, xx]
    before = scores[np.maximum(best - 1, 0), yy, xx]
    after = scores[np.minimum(best + 1, len(planes) - 1), yy, xx]
    # A second equally plausible peak is ambiguous, even on textured pixels.
    rival = np.full_like(peak, -2)
    for i, score in enumerate(scores):
        np.maximum(rival, score, out=rival, where=np.abs(i - best) > 3)
    sub = np.clip(.5 * (after - before) / np.maximum(.001, 2 * peak - before - after), -.5, .5)
    inverse = np.clip(planes[best] + sub * (planes[1] - planes[0]), planes[0], planes[-1]) / scale
    u, v, ratio = project(inverse)
    ru, rv, _ = project(0)
    valid = (_inside(_X, _Y) & (var > 5) & (peak > .70) & (peak - rival > .035) &
             (best > 0) & (best < len(planes) - 1) & (before > -1) & (after > -1) &
             (np.hypot(u - ru, v - rv) > 1.65) & (np.hypot(u - _X, v - _Y) > 1.1))
    return np.where(valid, 1 / inverse, 0), u, v, ratio


def _consistent_depth(a, b, baseline):
    scale = np.float32(FOCAL * baseline)
    z, u, v, ratio = _sweep(b, a, scale)
    back, x, y, _ = _sweep(a, b, scale)
    i = np.clip(np.rint(v).astype(int), 0, HEIGHT - 1)
    j = np.clip(np.rint(u).astype(int), 0, WIDTH - 1)
    valid = ((z > 0) & (np.abs(back[i, j] - z * ratio) < z * .12) &
             (np.hypot(x[i, j] - _X, y[i, j] - _Y) < 1.25))
    # Smooth within a depth layer. Never grow the mask across rejected pixels.
    nearby = np.lib.stride_tricks.sliding_window_view(np.pad(z * valid, 4), (9, 9))
    same = np.abs(nearby - z[..., None, None]) < z[..., None, None] * .08
    count = same.sum(axis=(-2, -1))
    depth = (nearby * same).sum(axis=(-2, -1)) / np.maximum(1, count)
    return np.where(valid & (count >= 16), depth, 0)


def _compact(vertices, triangles):
    if not len(triangles):
        return None
    used, index = np.unique(triangles.ravel(), return_inverse=True)
    return dict(vertices=vertices[used].tolist(), triangles=index.reshape(-1, 3).tolist())


def reconstruct(a, b):
    """Create an indexed RGB surface from two measured, overlapping views."""
    baseline = float(np.linalg.norm(a.eye - b.eye))
    if not 6 <= baseline <= 250 or not 0 < b.capture - a.capture <= 12_000:
        return None
    depth = _consistent_depth(a, b, baseline)
    # One vertex per two image pixels. Require support at every intervening
    # pixel along an edge to avoid bridging holes in the stereo measurement.
    z = depth[::2, ::2]
    xyz = (_RAYS[::2, ::2] * z[..., None]) @ b.axes.T + b.eye
    xyz = np.rint(xyz).reshape(-1, 3).astype(np.int64)
    color = b.rgb[::2, ::2].reshape(-1, 3)
    vertices = np.column_stack((xyz, color, np.full(len(color), b.capture)))
    grid = np.arange(z.size).reshape(z.shape)
    tl, tr, bl, br = grid[:-1, :-1], grid[:-1, 1:], grid[1:, :-1], grid[1:, 1:]
    triangles = np.stack((np.stack((tl, tr, br), axis=-1),
                          np.stack((tl, br, bl), axis=-1)), axis=-2).reshape(-1, 3)
    d = z.ravel()[triangles]
    lo = d.min(axis=1)
    ok = (lo > 0) & (np.ptp(d, axis=1) <= np.minimum(24, lo * .06))
    ok &= (np.abs(xyz[triangles]) <= 3000).all(axis=(1, 2))
    yy, xx = np.divmod(triangles, z.shape[1])
    mids = depth[yy + np.roll(yy, 1, axis=1), xx + np.roll(xx, 1, axis=1)]
    ok &= (np.abs(mids - d) <= d * .06).all(axis=1)
    p, q, r = xyz[triangles].transpose(1, 0, 2)
    ok &= np.any(np.cross(q - p, r - p), axis=1)
    if ok.sum() < 12:
        return None
    return _compact(vertices, triangles[ok])


def _projection(view, xyz):
    local = (xyz - view.eye) @ view.axes
    scale = FOCAL / np.maximum(local[:, 2], 1)
    u = local[:, 0] * scale + PRINCIPAL[0]
    v = local[:, 1] * scale + PRINCIPAL[1]
    inside = ((local[:, 2] > 0) & (u >= 0) & (u < WIDTH - 1) &
              (v >= 0) & (v < HEIGHT - 1))
    return u, v, inside


def combine(previous, fresh, view):
    """Replace reobserved facets and retain historical geometry outside them.

    Coverage is tested in the new camera, never by attaching the surface to it.
    Vertices stay at their original measured positions. Do not join triangles
    across different captures or use a color match to manufacture depth.
    """
    if not previous:
        return fresh
    if not fresh:
        return previous
    old = np.asarray(previous["vertices"], dtype=np.int64)
    prior = np.asarray(previous["triangles"], dtype=np.int32)
    new = np.asarray(fresh["vertices"], dtype=np.int64)
    faces = np.asarray(fresh["triangles"], dtype=np.int32)
    # Each triangle spans half of a 2x2 source pixel cell. Splat its center
    # over the central pixel and neighbors to retire duplicate layers.
    coverage = np.zeros((HEIGHT, WIDTH), bool)
    u, v, valid = _projection(view, new[faces, :3].mean(axis=1))
    x, y = np.rint(u[valid]).astype(int), np.rint(v[valid]).astype(int)
    for dx, dy in ((0, 0), (0, -1), (0, 1), (-1, 0), (1, 0)):
        coverage[np.clip(y + dy, 0, HEIGHT - 1), np.clip(x + dx, 0, WIDTH - 1)] = True
    centers = old[prior].mean(axis=1)
    u, v, visible = _projection(view, centers[:, :3])
    x, y = np.rint(u[visible]).astype(int), np.rint(v[visible]).astype(int)
    change = np.linalg.norm(view.rgb[y, x] - centers[visible, 3:6], axis=1)
    keep = ~visible
    keep[visible] = ~coverage[y, x] & (change <= 85)
    prior = prior[keep]
    if not len(prior):
        return fresh
    # Trim whole oldest faces, compacting shared vertices only after selection.
    all_faces = np.vstack((prior, faces + len(old)))[-_MAX_TRIANGLES:]
    vertices = np.vstack((old, new))
    newest = all_faces[::-1].ravel()
    first = np.unique(newest, return_index=True)[1]
    if len(first) > _MAX_VERTICES:
        limit = np.partition(first, _MAX_VERTICES)[_MAX_VERTICES] // 3
        all_faces = all_faces[-limit:]
    return _compact(vertices, all_faces)
