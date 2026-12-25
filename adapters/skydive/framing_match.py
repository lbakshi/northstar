"""Match distributed subject features across two wrist images. No depth inference."""

import numpy as np


_SHAPE = (240, 320)
_PATCH = 11


def _check_cancelled(cancelled):
    if cancelled():
        raise InterruptedError("Framing match cancelled")


def _box_sum(values, radius):
    """Centered box sum with zero padding, using an integral image."""
    padded = np.pad(values, radius)
    integral = np.pad(padded, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    side = radius * 2 + 1
    return (integral[side:, side:] - integral[:-side, side:]
            - integral[side:, :-side] + integral[:-side, :-side])


def _features(image, mask, cancelled):
    pixels = image.astype(np.float32)
    gx = np.zeros(_SHAPE, np.float32)
    gy = np.zeros(_SHAPE, np.float32)
    gx[:, 1:-1] = (pixels[:, 2:] - pixels[:, :-2]) * .5
    gy[1:-1] = (pixels[2:] - pixels[:-2]) * .5
    xx = _box_sum(gx * gx, 2)
    yy = _box_sum(gy * gy, 2)
    xy = _box_sum(gx * gy, 2)
    # The smaller eigenvalue rewards corners over long, repeated edges.
    score = .5 * (xx + yy - np.sqrt((xx - yy) ** 2 + 4 * xy * xy))
    valid = _box_sum(mask.astype(np.float32), _PATCH // 2) >= 105
    valid[:7] = valid[-7:] = False
    valid[:, :7] = valid[:, -7:] = False
    score[~valid] = 0
    if not np.any(score > 100):
        return np.empty((0, 2)), np.empty((0, _PATCH * _PATCH))
    # Quotas and suppression ensure the evidence spans the subject rather than
    # coming from one bright detail or a dense patch of repeated texture.
    points = []
    for top in range(8, 232, 28):
        _check_cancelled(cancelled)
        for left in range(8, 312, 32):
            patch = score[top:min(top + 28, 232), left:min(left + 32, 312)].copy()
            for _ in range(3):
                index = int(np.argmax(patch))
                strength = float(patch.flat[index])
                if strength < 100:
                    break
                dy, dx = np.unravel_index(index, patch.shape)
                y, x = top + dy, left + dx
                points.append((x, y, strength))
                patch[max(0, dy - 6):dy + 7, max(0, dx - 6):dx + 7] = 0
    points.sort(key=lambda point: -point[2])
    chosen = []
    for x, y, _ in points:
        if all((x - px) ** 2 + (y - py) ** 2 >= 49 for px, py in chosen):
            chosen.append((x, y))
        if len(chosen) == 180:
            break
    descriptors = []
    retained = []
    radius = _PATCH // 2
    for x, y in chosen:
        part = pixels[y - radius:y + radius + 1,
                      x - radius:x + radius + 1].copy().reshape(-1)
        part -= part.mean()
        norm = np.linalg.norm(part)
        if norm < 65:
            continue
        descriptors.append(part / norm)
        retained.append((x, y))
    return np.asarray(retained, np.float64).reshape(-1, 2), np.asarray(
        descriptors, np.float32).reshape(-1, _PATCH * _PATCH)


def _similarity(source, target):
    delta = source[1] - source[0]
    length = float(delta @ delta)
    if length < 18 ** 2:
        return None
    advance = target[1] - target[0]
    a = float(delta @ advance / length)
    b = float((delta[0] * advance[1] - delta[1] * advance[0]) / length)
    if not (a > 0 and .88 <= np.hypot(a, b) <= 1.14 and abs(b) <= .22):
        return None
    offset = target[0] - np.array((a * source[0, 0] - b * source[0, 1],
                                    b * source[0, 0] + a * source[0, 1]))
    if max(abs(offset)) > 55:
        return None
    return np.array([[a, -b, offset[0]], [b, a, offset[1]]])


def _apply(matrix, points):
    return points @ matrix[:, :2].T + matrix[:, 2]


def register(before, after, before_mask, after_mask, cancelled):
    """Return (2x3 before-to-after similarity, inlier count), or None.

    Inputs are 320x240 uint8 grayscale and boolean estimated subject masks.
    This routine uses no camera calibration, depth, motion, or external state.
    """
    if not callable(cancelled):
        raise ValueError("Expected cancellation callback")
    for image in (before, after):
        if not isinstance(image, np.ndarray) or image.shape != _SHAPE or image.dtype != np.uint8:
            raise ValueError("Expected 240x320 uint8 grayscale images")
    for mask in (before_mask, after_mask):
        if not isinstance(mask, np.ndarray) or mask.shape != _SHAPE or mask.dtype != np.bool_:
            raise ValueError("Expected 240x320 boolean subject masks")
    _check_cancelled(cancelled)
    src, src_desc = _features(before, before_mask, cancelled)
    dst, dst_desc = _features(after, after_mask, cancelled)
    if min(len(src), len(dst)) < 10:
        return None
    _check_cancelled(cancelled)
    affinity = src_desc @ dst_desc.T
    distance = np.linalg.norm(src[:, None] - dst[None, :], axis=2)
    affinity[distance > 80] = -1
    best = np.argmax(affinity, axis=1)
    first = affinity[np.arange(len(src)), best]
    second = np.partition(affinity, -2, axis=1)[:, -2]
    reverse = np.argmax(affinity, axis=0)
    good = ((first > .83) & (first - second > .055)
            & (reverse[best] == np.arange(len(src))))
    origins = src[good]
    targets = dst[best[good]]
    if len(origins) < 9:
        return None
    # A complete consensus gets the same least-squares fit regardless of seed.
    best_inliers = np.empty(0, np.int64)
    best_error = float("inf")
    order = np.arange(len(origins))
    for i in range(len(origins)):
        if i % 8 == 0:
            _check_cancelled(cancelled)
        if len(best_inliers) == len(origins):
            break
        for j in range(i + 1, len(origins)):
            matrix = _similarity(origins[[i, j]], targets[[i, j]])
            if matrix is None:
                continue
            error = np.linalg.norm(_apply(matrix, origins) - targets, axis=1)
            inliers = order[error <= 2.5]
            residual = float(error[inliers].sum())
            if (len(inliers) > len(best_inliers)
                    or len(inliers) == len(best_inliers) and residual < best_error):
                best_inliers, best_error = inliers, residual
                if len(inliers) == len(origins):
                    break
    # Two independent groups drifting apart cannot both describe the subject.
    if len(best_inliers) < max(9, .6 * len(origins)):
        return None
    selected = origins[best_inliers]
    # Require 2D spread and at least six coarse cells, so a local moving patch
    # cannot establish a global subject transform by itself.
    if (np.ptp(selected[:, 0]) < 55 or np.ptp(selected[:, 1]) < 35
            or len(set(map(tuple, (selected // (32, 28)).astype(int)))) < 6):
        return None
    x, y = selected.T
    design = np.column_stack((x, -y, np.ones(len(x)), np.zeros(len(x))))
    other = np.column_stack((y, x, np.zeros(len(x)), np.ones(len(x))))
    fit = np.linalg.lstsq(np.vstack((design, other)),
                          np.r_[targets[best_inliers, 0], targets[best_inliers, 1]],
                          rcond=None)[0]
    a, b, tx, ty = fit
    matrix = np.array([[a, -b, tx], [b, a, ty]])
    residual = np.linalg.norm(_apply(matrix, selected) - targets[best_inliers], axis=1)
    if (not (a > 0 and .88 <= np.hypot(a, b) <= 1.14 and abs(b) <= .22)
            or max(abs(tx), abs(ty)) > 55 or np.median(residual) > 1.5
            or np.max(residual) > 3):
        return None
    _check_cancelled(cancelled)
    return matrix, int(len(best_inliers))
