"""Incremental, image-only sparse reconstruction in first-camera coordinates."""
from collections import deque
from dataclasses import dataclass

import cv2 as cv
import numpy as np

from interfaces.observations.camera import Exposure


MIN_MATCHES = 18
MIN_TRACKS = 12
MAX_ERROR_PX = 2.0
MIN_PARALLAX_DEG = 1.5
MAX_GAP_MS = 5000
MEMORY_MS = 15000
REFERENCE_LIMIT = 5


@dataclass
class Keyframe:
    pixels: np.ndarray
    rays: np.ndarray
    descriptors: np.ndarray
    focal: float
    at_ms: int
    source: tuple[str, str]
    pose: np.ndarray | None = None   # first camera to this camera, [R|t]
    tracks: dict | None = None       # keypoint index -> landmark ID


def _features(frame):
    camera = frame.camera
    image = cv.imdecode(np.frombuffer(frame.jpeg, np.uint8),
                        cv.IMREAD_COLOR | cv.IMREAD_IGNORE_ORIENTATION)
    if image is None or image.shape[:2] != (camera.height, camera.width):
        raise ValueError("JPEG does not match camera profile")
    keys, descriptors = cv.SIFT_create(nfeatures=1500).detectAndCompute(
        cv.cvtColor(image, cv.COLOR_BGR2GRAY), None)
    if len(keys) < MIN_MATCHES:
        return image, None
    # Discard duplicate feature orientations for the same pixel.
    pixels = np.array([key.pt for key in keys])
    _, keep = np.unique(np.rint(pixels), axis=0, return_index=True)
    if len(keep) < MIN_MATCHES:
        return image, None
    pixels = pixels[keep]
    K = np.array([[camera.fx, 0, camera.cx], [0, camera.fy, camera.cy], [0, 0, 1.]], float)
    rays = cv.undistortPoints(pixels[:, None], K, np.array(camera.distortion, float)).reshape(-1, 2)
    if not np.isfinite(rays).all():
        raise ValueError("Invalid lens correction")
    return image, Keyframe(pixels, rays, descriptors[keep], max(camera.fx, camera.fy), frame.at_ms,
                           (camera.vehicle_id, camera.camera_id))


def _matches(a, b):
    def good(x, y):
        pairs = cv.BFMatcher().knnMatch(x.descriptors, y.descriptors, k=2)
        return {m.queryIdx: m.trainIdx for m, n in pairs if m.distance < .75*n.distance}
    back = good(b, a)
    return [(i, j) for i, j in good(a, b).items() if back.get(j) == i]


def _bootstrap(a, b, pairs):
    i, j = np.array(pairs).T
    x, y = a.rays[i], b.rays[j]
    tol = 1.25 / min(a.focal, b.focal)
    # Pure rotation and single-plane correspondences cannot establish a robust map.
    _, planar = cv.findHomography(x, y, cv.RANSAC, 2*tol)
    if planar is not None and planar.mean() > .85:
        return None
    E, mask = cv.findEssentialMat(x, y, np.eye(3), method=cv.RANSAC, prob=.999, threshold=tol)
    if E is None or E.shape != (3, 3):
        return None
    count, R, t, inliers = cv.recoverPose(E, x, y, np.eye(3), mask=mask)
    if count < max(MIN_MATCHES, .45*len(pairs)):
        return None
    return np.column_stack((R, t)), [p for p, ok in zip(pairs, inliers.ravel()) if ok]


def _error(pose, xyz, rays, focal):
    local = xyz @ pose[:, :3].T + pose[:, 3]
    with np.errstate(divide="ignore", invalid="ignore"):
        err = np.linalg.norm(local[:, :2]/local[:, 2:] - rays, axis=1)*focal
    return np.where(local[:, 2] > 0, err, np.inf)


def _triangulate(a, b, pairs):
    if not pairs:
        return []
    i, j = np.array(pairs).T
    xyzw = cv.triangulatePoints(a.pose, b.pose, a.rays[i].T, b.rays[j].T).T
    valid = np.abs(xyzw[:, 3]) > 1e-9
    xyz = xyzw[:, :3] / np.where(valid, xyzw[:, 3], 1)[:, None]
    errors = np.maximum(_error(a.pose, xyz, a.rays[i], a.focal),
                        _error(b.pose, xyz, b.rays[j], b.focal))
    def directions(view):
        center = -view.pose[:, :3].T @ view.pose[:, 3]
        delta = xyz-center
        return delta / np.maximum(np.linalg.norm(delta, axis=1, keepdims=True), 1e-9)
    cosines = (directions(a)*directions(b)).sum(axis=1)
    valid &= (errors <= MAX_ERROR_PX) & (np.abs(cosines) < np.cos(np.radians(MIN_PARALLAX_DEG)))
    return [(pairs[k], xyz[k], errors[k]) for k in np.flatnonzero(valid)]


def _fit_pose(xyz, rays, focal, indices):
    ok, r, t, _ = cv.solvePnPRansac(xyz[indices], rays[indices], np.eye(3), None,
                                     iterationsCount=150, reprojectionError=MAX_ERROR_PX/focal,
                                     flags=cv.SOLVEPNP_EPNP)
    if not ok:
        return None, None
    pose = np.column_stack((cv.Rodrigues(r)[0], t))
    return pose, _error(pose, xyz, rays, focal)


def _spread(rays, stable):
    """Limit the influence of a single highly textured patch on the pose fit."""
    indices = np.flatnonzero(stable)
    bins = np.floor(rays[indices]*10)  # 0.1-wide cells in normalized image coordinates
    _, assignment, counts = np.unique(bins, axis=0, return_inverse=True, return_counts=True)
    ordered = indices[np.argsort(assignment, kind="stable")]
    start = np.repeat(np.cumsum(counts)-counts, counts)
    return ordered[np.arange(len(ordered))-start < 3]


def _track(a, b, matches, landmarks, disputed=None):
    pairs = [(i,j) for i,j in matches if a.tracks.get(i) in landmarks]
    if len(pairs) < MIN_TRACKS:
        return None
    xyz = np.array([landmarks[a.tracks[i]][0] for i,_ in pairs])
    rays = np.array([b.rays[j] for _,j in pairs])
    # Never fit the checking camera's pose to the very points it must verify.
    stable = np.array([disputed is None or a.tracks[i] not in disputed for i, _ in pairs])
    if stable.sum() < MIN_TRACKS:
        return None
    pose, errors = _fit_pose(xyz, rays, b.focal, stable)
    if pose is None:
        return None
    if disputed is not None and np.mean(errors[stable] <= MAX_ERROR_PX) < 2/3:
        # In the synthetic survey, compare competing fits on the same distributed
        # sample. A moving patch can have more matches than the whole background.
        sample = _spread(rays, stable)
        if len(sample) >= MIN_TRACKS:
            other, residuals = _fit_pose(xyz, rays, b.focal, sample)
            current = np.count_nonzero(errors[sample] <= MAX_ERROR_PX)
            if other is not None and np.count_nonzero(residuals[sample] <= MAX_ERROR_PX) >= max(
                    MIN_TRACKS, .5*len(sample), current + MIN_TRACKS//2):
                pose, errors = other, residuals
                stable = np.zeros(len(pairs), bool)
                stable[sample] = True
    good = np.flatnonzero(errors <= MAX_ERROR_PX)
    anchors = good[stable[good]]
    if len(anchors) < max(MIN_TRACKS, .5*stable.sum()):
        return None
    # A few nearby matches do not justify extrapolating pose across the image.
    if min(np.ptp(rays[anchors], axis=0)) < .10:
        return None
    tracks = {pairs[k][1]: a.tracks[pairs[k][0]] for k in good}
    rejected = [(a.tracks[i], j) for (i,j), e in zip(pairs, errors) if e > 2*MAX_ERROR_PX]
    return pose, tracks, list(errors[good]), rejected


class VisualMap:
    """Small rolling keyframe window. Never combine independently scaled pairs."""
    def __init__(self, *, per_camera_history=False, review=None):
        self.review = review
        self.per_camera_history = per_camera_history
        self.references = deque(maxlen=None if per_camera_history else REFERENCE_LIMIT)
        self.landmarks = {}  # ID -> (xyz, RGB, last seen ms)
        self.serial = 0
        self.views = 0
        self.epoch = 0
        self.origin = None
        self.last_registered = None
        self.clocks = {}
        self.dispute = None
        self.cameras = {}
        self.latest = -1

    def _remember(self, current):
        if self.per_camera_history:
            # Each active source gets a rolling window in the same coordinate frame.
            indices = [i for i, ref in enumerate(self.references) if ref.source == current.source]
            if len(indices) >= REFERENCE_LIMIT:
                del self.references[indices[0]]
        self.references.append(current)

    def _advance(self, frame, image, current):
        if current is None:
            return "need_features", [], []
        if not self.references:
            self.origin = dict(vehicle_id=frame.camera.vehicle_id, camera_id=frame.camera.camera_id,
                               at_ms=frame.at_ms)
            current.pose = np.eye(3, 4)
            current.tracks = {}
            self._remember(current)
            self.last_registered = frame.at_ms
            return "first_view", [], []

        references = list(reversed(self.references))
        if self.per_camera_history:
            # Prefer continuous tracks. New or returning cameras can still join via any source.
            references.sort(key=lambda ref: ref.source != current.source)
        if self.review:
            references.sort(key=lambda ref: (ref.source in self.review.limited,
                                              ref.source == current.source and self.review.blocked(current.source)))
        if self.dispute:
            anchor, _ = self.dispute
            references = [anchor] + [ref for ref in references if ref is not anchor]
        for ref in references:
            pairs = _matches(ref, current)
            if len(pairs) < MIN_MATCHES:
                continue
            if not self.views:
                initial = _bootstrap(ref, current, pairs)
                if initial is None:
                    return "need_parallax", [], []
                current.pose, pairs = initial
                current.tracks, errors, rejected = {}, [], []
            else:
                disputed = self.review.disputed_ids() if self.review else None
                tracked = _track(ref, current, pairs, self.landmarks, disputed)
                if tracked is None:
                    continue
                current.pose, current.tracks, errors, rejected = tracked
                pairs = [(i,j) for i,j in pairs if i not in ref.tracks]

            # A moving patch can mimic disparity. Establish a new reference before
            # accepting additional depth there, and keep the stable background.
            changed = len(rejected) >= max(6, .1*len(current.tracks))
            hold, replacements = changed, []
            if self.review and self.views:
                hold, replacements = self.review.inspect(ref, current, self.landmarks, rejected)
            new = [] if hold or replacements else _triangulate(ref, current, pairs)
            if not self.views and len(new) < MIN_MATCHES:
                return "need_parallax", [], []
            if not self.review:
                for key, _ in rejected:
                    self.landmarks.pop(key, None)
            if not self.review or not hold:
                for key in current.tracks.values():
                    xyz, rgb, _ = self.landmarks[key]
                    self.landmarks[key] = xyz, rgb, frame.at_ms
            for key, j, xyz, error in replacements:
                self.landmarks.pop(key, None)
                self.serial += 1
                u, v = current.pixels[j].astype(int)
                self.landmarks[self.serial] = xyz, image[v,u,::-1].tolist(), frame.at_ms
                current.tracks[j] = self.serial
                errors.append(error)
            for (i,j), xyz, error in new:
                self.serial += 1
                u, v = current.pixels[j].astype(int)
                self.landmarks[self.serial] = xyz, image[v,u,::-1].tolist(), frame.at_ms
                current.tracks[j] = ref.tracks[i] = self.serial
                errors.append(error)
            self.views = self.views+1 if self.views else 2
            self.last_registered = frame.at_ms
            # Keep a translation baseline even during a stationary sequence.
            if self.review:
                self.review.last_seen[current.source] = frame.at_ms
                if replacements or (not hold and (new or frame.at_ms-self.references[-1].at_ms >= 1000)):
                    self._remember(current)
                return "mapped", errors, rejected
            if changed:
                self.dispute = current, {j for _, j in rejected}
            elif self.dispute and ref is self.dispute[0]:
                # New points elsewhere cannot settle the disputed patch.
                recovered = self.dispute[1].intersection(i for (i, _), _, _ in new)
                if len(recovered) >= 6:
                    self.dispute = None
            if new or changed or frame.at_ms-self.references[-1].at_ms >= 1000:
                self._remember(current)
            return "mapped", errors, rejected
        return "unregistered", [], []

    def observe(self, frame: Exposure):
        camera = frame.camera
        key = camera.vehicle_id, camera.camera_id
        if self.review:
            if frame.time_source != "synthetic":
                raise ValueError("Camera review is simulation only")
            self.review.events.clear()
        if self.cameras.get(key, camera) != camera:
            raise ValueError("Camera calibration changed within a session")
        if frame.at_ms < self.latest or frame.at_ms <= self.clocks.get(key, -1):
            raise ValueError("Late or duplicate image")
        image, current = _features(frame)
        self.cameras[key] = camera
        self.latest = self.clocks[key] = frame.at_ms
        while self.references and frame.at_ms-self.references[0].at_ms > MEMORY_MS:
            self.references.popleft()
        if self.dispute and frame.at_ms-self.dispute[0].at_ms > MEMORY_MS:
            self.dispute = None
        if self.last_registered is not None and (not self.references or
                                                 frame.at_ms-self.last_registered > MAX_GAP_MS):
            self.references.clear()
            self.origin = None
            self.landmarks.clear()
            self.last_registered = None
            self.views = 0
            if self.review:
                self.review = type(self.review)()
            self.epoch += 1
            self.dispute = None
        self.landmarks = {k:p for k,p in self.landmarks.items() if frame.at_ms-p[2] <= MEMORY_MS}
        status, errors, rejected = self._advance(frame, image, current)
        linked = status == "mapped"
        visible = current.tracks if linked else {}
        # Only preserve features still associated with a recent reference frame.
        tracked = {k for ref in self.references for k in ref.tracks.values()}
        self.landmarks = {k:p for k,p in self.landmarks.items() if k in tracked}
        ids = {key:i for i,key in enumerate(self.landmarks)}
        points = [[*xyz.tolist(), *rgb] for xyz,rgb,_ in self.landmarks.values()]
        ages = [frame.at_ms-ms for _,_,ms in self.landmarks.values()]
        pixels = [[*current.pixels[j].tolist(), ids[k]] for j,k in visible.items() if k in ids]
        conflicts = [current.pixels[j].tolist() for _,j in rejected]
        state = dict(vehicle_id=camera.vehicle_id, camera_id=camera.camera_id,
                     calibration=camera.calibration, at_ms=frame.at_ms, time_source=frame.time_source,
                     frame="first_camera_right_down_forward", units="initial_baseline", epoch=self.epoch,
                     origin=self.origin.copy() if self.origin else None,
                     motion_permitted=False, status=status, points=points, pixels=pixels,
                     ages_ms=ages, landmark_ids=list(ids), views=self.views, rejected=len(rejected),
                     changes_px=conflicts, pending_change=self.dispute is not None,
                     pose=current.pose.tolist() if linked else None,
                     error_px=float(np.median(errors)) if errors else None)
        if self.review:
            state["review"] = self.review.report(key, camera, current if linked else None)
            state["pending_change"] = bool(self.review.pending)
        state.update(view_plan(state, camera.width, camera.height))
        return state


def view_plan(state, width, height):
    """Prioritize a specific weak sector. Missing points are never treated as free space."""
    advice = {
        "first_view": "Seek an overlapping view from a different position.",
        "need_features": "Look for textured details that both views can see.",
        "need_parallax": "Seek more lateral separation while keeping the same details visible.",
        "unregistered": "Recover overlap with the last mapped view before extending the map.",
    }
    if state["status"] in advice:
        return dict(view_advice=advice[state["status"]], action="reobserve", sector=None)
    sectors = ("upper left", "upper right", "lower left", "lower right")

    def distribution(pixels):
        counts = [0]*4
        for u, v, *_ in pixels:
            counts[int(u>=width/2)+2*int(v>=height/2)] += 1
        return counts

    if state["pending_change"]:
        conflicts = distribution(state["changes_px"])
        sector = sectors[conflicts.index(max(conflicts))] if max(conflicts) >= 6 else None
        area = f"the {sector} of this view" if sector else "the disputed landmarks"
        return dict(view_advice=f"Several matches disagree. Recheck {area} from another angle.",
                    action="recheck", sector=sector)
    counts = distribution(state["pixels"])
    if min(counts) < 4:
        sector = sectors[counts.index(min(counts))]
        return dict(view_advice=f"Seek another angle on the {sector} of this view.",
                    action="reobserve", sector=sector)
    return dict(view_advice="Reuse the tracked landmarks. No extra survey requested.",
                action="reuse", sector=None)
