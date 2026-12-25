"""Image-only recovery for a single simulated Practice wrist camera."""
from collections import Counter
from dataclasses import replace

import cv2 as cv
import numpy as np

from .camera_review import CameraReview
from .visual_map import (
    MAX_ERROR_PX, MIN_MATCHES, VisualMap, _error, _matches, _track, _triangulate,
)


def _pooled(matches, landmarks):
    """One vote per landmark and per observed feature, dropping ambiguous assignments."""
    pairs = {(ref.tracks[i], j) for ref, pairs in matches for i, j in pairs
             if ref.tracks.get(i) in landmarks}
    ids = Counter(key for key, _ in pairs)
    pixels = Counter(j for _, j in pairs)
    return sorted((key, j) for key, j in pairs if ids[key] == pixels[j] == 1)


def _flow(source, target, pairs, corners, images):
    """A local projective fit seeds the search. Measure each corner both ways."""
    if len(pairs) < MIN_MATCHES:
        return None
    i, j = np.array(pairs).T
    warp, mask = cv.findHomography(source.pixels[i], target.pixels[j], cv.RANSAC, MAX_ERROR_PX)
    if warp is None or mask.sum() < MIN_MATCHES:
        return None
    inliers = mask.ravel().astype(bool)
    if any(min(np.ptp(rays, axis=0)) < .10 for rays in (
            source.rays[i[inliers]], target.rays[j[inliers]])):
        return None
    image = images[target.at_ms]
    aligned = cv.warpPerspective(images[source.at_ms], warp, image.shape[::-1])
    start = cv.perspectiveTransform(corners[:, None, :], warp)[:, 0]
    options = dict(winSize=(19, 19), maxLevel=0)
    end, found, error = cv.calcOpticalFlowPyrLK(aligned, image, start, None, **options)
    back, returned, reverse = cv.calcOpticalFlowPyrLK(image, aligned, end, None, **options)
    valid = (found[:, 0] > 0) & (returned[:, 0] > 0)
    valid &= (error[:, 0] < 10) & (reverse[:, 0] < 10)
    valid &= np.linalg.norm(start - back, axis=1) < .5
    valid &= np.linalg.norm(start - end, axis=1) < MAX_ERROR_PX
    for pixels in (corners, start, end):
        valid &= ((pixels > 12) & (pixels < np.array(image.shape[::-1]) - 12)).all(axis=1)
    return end, valid


def _corner_pose(camera, images, older, ref, current, pairs):
    """Triangulate temporary anchors from two past poses, then test the third image."""
    if not older:
        return None
    gray = images[ref.at_ms]
    corners = cv.goodFeaturesToTrack(gray, 800, .02, 10)
    if corners is None or len(corners) < MIN_MATCHES:
        return None
    corners = cv.cornerSubPix(gray, corners, (4, 4), (-1, -1),
                              (cv.TERM_CRITERIA_EPS | cv.TERM_CRITERIA_COUNT, 20, .01))[:, 0]
    now = _flow(ref, current, pairs, corners, images)
    if now is None:
        return None
    K = np.array([[camera.fx, 0, camera.cx], [0, camera.fy, camera.cy], [0, 0, 1.]], float)

    for previous, _ in older:
        past = _flow(ref, previous, _matches(ref, previous), corners, images)
        if past is None:
            continue
        shared = np.flatnonzero(now[1] & past[1])
        if len(shared) < MIN_MATCHES:
            continue

        def rays(points):
            return cv.undistortPoints(points[shared, None, :].astype(float), K,
                                      np.array(camera.distortion, float)).reshape(-1, 2)

        a = replace(ref, rays=rays(corners), tracks={})
        b = replace(previous, rays=rays(past[0]))
        c = replace(current, rays=rays(now[0]))
        measured = _triangulate(a, b, [(k, k) for k in range(len(shared))])
        anchors = {i: (xyz,) for (i, _), xyz, _ in measured}
        a.tracks = {i: i for i in anchors}
        fit = _track(a, c, [(i, i) for i in anchors], anchors)
        if fit and len(fit[1]) >= MIN_MATCHES:
            return fit[0]
    return None


def _cross_check(ref, current, pairs, pose, landmarks):
    """Check the flow fit against independent descriptor tracks from the map."""
    prior = [(ref.tracks[i], j) for i, j in pairs if ref.tracks.get(i) in landmarks]
    if len(prior) < 3:
        return None
    xyz = np.array([landmarks[k][0] for k, _ in prior])
    uv = np.array([current.rays[j] for _, j in prior])
    residual = _error(pose, xyz, uv, current.focal)
    tracks = {j: k for (k, j), e in zip(prior, residual) if e <= MAX_ERROR_PX}
    if len(tracks) < max(3, len(prior) / 2):
        return None
    rejected = [(k, j) for (k, j), e in zip(prior, residual) if e > 2 * MAX_ERROR_PX]
    return pose, tracks, list(residual[residual <= MAX_ERROR_PX]), rejected


class WristTracking(VisualMap):
    """First try normal registration. A failed view can still share many older tracks."""

    def __init__(self):
        super().__init__(review=CameraReview(), per_camera_history=True)
        self._images = {}
        self.recovery = ""

    def _advance(self, frame, image, current):
        self.recovery = ""
        result = super()._advance(frame, image, current)
        if current is not None:
            self._images[frame.at_ms] = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
        if (result[0] == "unregistered" and self.views and not self.review.pending
                and not self.review.blocked(current.source)):
            result = self._recover(frame.camera, image, current) or result
        self._images = {ref.at_ms: self._images[ref.at_ms] for ref in self.references}
        return result

    def _recover(self, camera, image, current):
        matches = [(ref, _matches(ref, current)) for ref in reversed(self.references)
                   if ref.source == current.source]
        known = _pooled(matches, self.landmarks)
        # The PnP solver only needs a feature-to-landmark index for its first input.
        pooled = replace(current, tracks={key: key for key, _ in known})
        pooled_fit = _track(pooled, current, known, self.landmarks)
        for index, (ref, pairs) in enumerate(matches):
            if len(pairs) < MIN_MATCHES:
                continue
            if pooled_fit:
                fit = pooled_fit
                method = "Recovered from landmarks across earlier views."
            else:
                pose = _corner_pose(camera, self._images, matches[index+1:], ref, current, pairs)
                if pose is None:
                    continue
                fit = _cross_check(ref, current, pairs, pose, self.landmarks)
                if fit is None:
                    continue
                method = "Recovered from corners tracked across three views."

            pose, tracks, errors, rejected = fit
            candidate = replace(current, pose=pose, tracks=tracks)
            # Do not reintroduce a rejected landmark as a "new" triangulation.
            used = {j for _, j in known} | set(tracks) | {j for _, j in rejected}
            new = _triangulate(ref, candidate, [(i, j) for i, j in pairs
                                                 if i not in ref.tracks and j not in used])
            if len(new) < MIN_MATCHES:
                continue
            current.pose, current.tracks = pose, tracks
            hold, _ = self.review.inspect(ref, current, self.landmarks, rejected)
            if not hold:
                for key in tracks.values():
                    xyz, rgb, _ = self.landmarks[key]
                    self.landmarks[key] = xyz, rgb, current.at_ms
                for (i, j), xyz, error in new:
                    self.serial += 1
                    u, v = current.pixels[j].astype(int)
                    self.landmarks[self.serial] = xyz, image[v, u, ::-1].tolist(), current.at_ms
                    current.tracks[j] = ref.tracks[i] = self.serial
                    errors.append(error)
                self._remember(current)
            self.last_registered = current.at_ms
            self.views += 1
            self.recovery = method
            return "mapped", errors, rejected
