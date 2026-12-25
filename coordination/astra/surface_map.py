"""Incremental, camera-only surfels in the sparse map's first-camera frame.

Each patch is a centre, two tangent half-vectors and RGB. No connectivity is
inferred between patches. Coordinates use the initial baseline as one unit.
"""
import base64
from collections import deque
from dataclasses import dataclass
from hashlib import blake2b

import cv2 as cv
import numpy as np

from interfaces.observations.camera import Camera, Exposure
from .visual_map import MEMORY_MS, MIN_PARALLAX_DEG


_FIELDS = ("vehicle_id", "camera_id", "calibration", "at_ms", "time_source", "image",
           "epoch", "pose", "status", "points", "landmark_ids", "ages_ms", "pixels",
           "pending_change", "changes_px")
STRIDE = 2
STALE_MS = 3000
MIN_RECTIFIED_Z = .35
MAX_CANVAS = 3_000_000
EMPTY = np.empty((0, 12), np.float32)


def observation(frame):
    """Strip survey decisions and unrelated metadata at the integration boundary."""
    allowed = {k: frame[k] for k in _FIELDS}
    origin = frame["origin"]
    allowed["origin"] = {k: origin[k] for k in ("vehicle_id", "camera_id", "at_ms")} if origin else None
    if "review" in frame:
        review = frame["review"]
        allowed["review"] = dict(
            status=review["status"], targets=review.get("targets", []),
            cameras=[{k: camera[k] for k in ("vehicle_id", "camera_id", "status")}
                     for camera in review["cameras"]],
            events=[{k: event[k] for k in ("vehicle_id", "camera_id", "event")}
                    for event in review["events"]])
    return allowed


@dataclass
class Delta:
    add: np.ndarray
    remove: np.ndarray
    disputed: np.ndarray
    reason: str
    area: str
    sources: tuple


@dataclass
class _View:
    camera: Camera
    at_ms: int
    image: np.ndarray
    pose: np.ndarray
    tracks: dict

    @property
    def key(self):
        return self.camera.vehicle_id, self.camera.camera_id, self.at_ms

    @property
    def center(self):
        return -self.pose[:, :3].T @ self.pose[:, 3]

    @property
    def K(self):
        c = self.camera
        return np.array([[c.fx, 0., c.cx], [0., c.fy, c.cy], [0., 0., 1.]])

    def project(self, xyz):
        local = xyz @ self.pose[:, :3].T + self.pose[:, 3]
        if not any(self.camera.distortion):
            with np.errstate(divide="ignore", invalid="ignore"):
                uv = local[:, :2] / local[:, 2:]
            return uv * (self.camera.fx, self.camera.fy) + (self.camera.cx, self.camera.cy), local[:, 2]
        uv = cv.projectPoints(local.astype(float), np.zeros(3), np.zeros(3), self.K,
                               np.array(self.camera.distortion, float))[0].reshape(-1, 2)
        return uv, local[:, 2]


def _read(camera, s):
    jpeg = base64.b64decode(s["image"].removeprefix("data:image/jpeg;base64,"), validate=True)
    Exposure(camera, s["at_ms"], s["time_source"], jpeg)
    image = cv.imdecode(np.frombuffer(jpeg, np.uint8), cv.IMREAD_COLOR | cv.IMREAD_IGNORE_ORIENTATION)
    if image is None or image.shape[:2] != (camera.height, camera.width):
        raise ValueError("Image and lens dimensions disagree")
    tracks = {s["landmark_ids"][i]: s["points"][i][:3] for _, _, i in s["pixels"]
              if s["ages_ms"][i] == 0}
    pose = np.eye(3, 4) if s["status"] == "first_view" else np.asarray(s["pose"], float)
    if pose.shape != (3, 4) or not np.isfinite(pose).all():
        raise ValueError("Invalid registered pose")
    return _View(camera, s["at_ms"], image, pose, tracks), blake2b(jpeg, digest_size=16).digest()


def _tracked_window(left, right, axes, focal, xyz):
    """Find a finite stereo window when an outer corner approaches the horizon."""
    valid = np.ones(len(xyz), bool)
    rays = []
    for view in (left, right):
        uv, z = view.project(xyz)
        local = (xyz - view.center) @ axes.T
        valid &= (z > 0) & (local[:, 2] >= MIN_RECTIFIED_Z * z)
        valid &= (uv >= 0).all(axis=1) & (uv < [view.camera.width, view.camera.height]).all(axis=1)
        rays.append(local)
    if valid.sum() < 6:
        return None
    # Include both ends of each correspondence and leave room for nearby texture.
    points = np.vstack([r[valid] for r in rays])
    uv = points[:, :2] * focal / points[:, 2:]
    margin = .1 * min(left.camera.height, right.camera.height)
    low, high = np.percentile(uv, [2, 98], axis=0)
    return [low - margin, high + margin], xyz[valid]


def _rectify(left, right):
    """Rotate both cameras so disparity runs left to right, even for vertical travel."""
    line = right.center - left.center
    baseline = np.linalg.norm(line)
    x = line / baseline
    y = np.cross(left.pose[2, :3] + right.pose[2, :3], x)
    if np.linalg.norm(y) < 1e-6:
        return None
    y /= np.linalg.norm(y)
    axes = np.array([x, y, np.cross(x, y)])
    focal = min(left.camera.fx, right.camera.fx)
    xyz = np.array(list(left.tracks.values()))
    corners = []
    for view in (left, right):
        c = view.camera
        uv = np.array([[0., 0], [c.width, 0], [0, c.height], [c.width, c.height]])
        rays = cv.undistortPoints(uv, view.K, np.array(c.distortion, float)).reshape(-1, 2)
        local = np.c_[rays, np.ones(4)] @ view.pose[:, :3] @ axes.T
        if local[:, 2].min() < MIN_RECTIFIED_Z:
            break
        corners.extend(local[:, :2] * focal / local[:, 2:])
    cropped = len(corners) < 8 or np.prod(np.ptp(corners, axis=0)) > MAX_CANVAS
    if cropped:
        window = _tracked_window(left, right, axes, focal, xyz)
        if window is None:
            return None
        corners, xyz = window
    lower = np.floor(np.min(corners, axis=0))
    size = np.ceil(np.max(corners, axis=0) - lower).astype(int)
    if np.prod(size) > MAX_CANVAS:
        return None
    K = np.array([[focal, 0, -lower[0]], [0, focal, -lower[1]], [0, 0, 1.]])

    def warp(view):
        maps = cv.initUndistortRectifyMap(view.K, np.array(view.camera.distortion, float),
                                           axes @ view.pose[:, :3].T, K, tuple(size), cv.CV_32FC1)
        image = cv.remap(view.image, *maps, cv.INTER_LINEAR)
        valid = ((maps[0] >= 2) & (maps[0] < view.camera.width - 2)
                 & (maps[1] >= 2) & (maps[1] < view.camera.height - 2))
        if cropped:
            # The inverse ray must face the source camera and still pass the
            # original projection floor when normalized to source depth one.
            a, b, c = axes @ view.pose[2, :3]
            row, col = np.ogrid[:size[1], :size[0]]
            z = a * (col + lower[0]) + b * (row + lower[1]) + c * focal
            valid &= (z > 0) & (z * MIN_RECTIFIED_Z <= focal)
            image[~valid] = 0
            valid = cv.erode(valid.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)
        return image, valid

    # Constrain search with sparse landmarks observed in this exposure.
    local = (xyz - left.center) @ axes.T
    disparity = focal * baseline / local[:, 2]
    near, far = np.percentile(disparity, [2, 98])
    start = max(1, int(.7 * near) - 4)
    span = int(np.ceil((1.3 * far + 5 - start) / 16)) * 16
    if span <= 0 or start + span > size[0] or span > 512:
        return None
    return axes, lower, focal, baseline, start, span, warp(left), warp(right)


def _match(a, b, start, span):
    # Match twice. Padding preserves evidence near the smaller-disparity boundary.
    matcher = cv.StereoSGBM_create(start, span, 5, P1=8*25, P2=32*25, disp12MaxDiff=1,
                                  uniquenessRatio=10, speckleWindowSize=65, speckleRange=2,
                                  preFilterCap=31, mode=cv.STEREO_SGBM_MODE_SGBM_3WAY)

    def run(x, y):
        images = [cv.copyMakeBorder(t, 0, 0, span, 0, cv.BORDER_CONSTANT) for t in (x, y)]
        return matcher.compute(*images)[:, span:].astype(np.float32) / 16

    return run(a, b), run(b[:, ::-1], a[:, ::-1])[:, ::-1]


def _stereo(left, right, pair):
    axes, lower, focal, baseline, start, span, (a, va), (b, vb) = pair
    gray, other = (cv.cvtColor(im, cv.COLOR_BGR2GRAY) for im in (a, b))
    d, back = _match(gray, other, start, span)
    rows, cols = np.indices(d.shape, dtype=np.float32)
    partner = cols - d
    reverse = cv.remap(back, partner, rows, cv.INTER_LINEAR)
    valid = va & (cv.remap(vb.astype(np.uint8), partner, rows, cv.INTER_NEAREST) > 0)
    valid &= (d > start) & (reverse > start) & (np.abs(d - reverse) < 1.)
    color = cv.remap(b, partner, rows, cv.INTER_LINEAR)
    valid &= cv.absdiff(a, color).max(axis=2) < 35
    # Reject smooth areas in either view, and patches straddling a depth jump.
    def contrast(im):
        g = im.astype(np.float32)
        return cv.blur(g*g, (7, 7)) - cv.blur(g, (7, 7))**2
    valid &= (contrast(gray) > 8) & (cv.remap(contrast(other), partner, rows, cv.INTER_LINEAR) > 8)
    kernel = np.ones((5, 5), np.uint8)
    valid &= (cv.dilate(d, kernel) - cv.erode(d, kernel) < np.maximum(3.5, d*.06))
    valid &= cv.blur(valid.astype(np.float32), (5, 5)) > .66
    v, u = np.nonzero(valid[::STRIDE, ::STRIDE])
    v, u = v * STRIDE, u * STRIDE
    if not len(u):
        return EMPTY
    # Local inverse-depth gradients give each isolated footprint its own orientation.
    smooth = cv.blur(d, (3, 3))
    disp = smooth[v, u, None]
    rays = np.column_stack((u+lower[0], v+lower[1], np.full(len(u), focal)))
    local = rays * (baseline / disp)
    xyz = local @ axes + left.center
    front = ((xyz - left.center) @ left.pose[2, :3] > 0) & ((xyz - right.center) @ right.pose[2, :3] > 0)
    angle = np.arctan2(np.hypot(rays[:, 1], focal), rays[:, 0])
    angle2 = np.arctan2(np.hypot(rays[:, 1], focal), rays[:, 0] - disp[:, 0])
    keep = front & (angle2 - angle > np.radians(MIN_PARALLAX_DEG))

    def tangent(k):
        slope = cv.Sobel(smooth, cv.CV_32F, 1-k, k, scale=1/8)[v, u, None]
        dp = (np.eye(3)[k] * baseline - local * slope) / disp
        return dp @ axes * (.58 * STRIDE)

    return np.column_stack((xyz, tangent(0), tangent(1), a[v, u, ::-1]))[keep].astype(np.float32)


def _reference(view, candidates):
    """Prefer overlap and moderate triangulation angles, independently of source name."""
    if len(view.tracks) < 6:
        return None
    points = np.array(list(view.tracks.values()))
    best = None
    score = 0
    for old in candidates:
        if view.at_ms - old.at_ms > MEMORY_MS:
            continue
        uv, z = old.project(points)
        common = (z > 0) & (uv >= 0).all(axis=1) & (uv < [old.camera.width, old.camera.height]).all(axis=1)
        if common.sum() < 6:
            continue
        a, b = points[common] - view.center, points[common] - old.center
        angle = np.degrees(np.arctan2(np.linalg.norm(np.cross(a, b), axis=1), (a*b).sum(axis=1)))
        median = np.median(angle)
        if not MIN_PARALLAX_DEG < median < 30:
            continue
        shared = len(view.tracks.keys() & old.tracks.keys())
        quality = (common.sum() + shared) / (1 + abs(median - 8)/8)
        if quality > score:
            score, best = quality, old
    return best


def _screen(view, xyz):
    uv, z = view.project(xyz)
    inside = (z > 0) & (uv >= 0).all(axis=1) & (uv < [view.camera.width, view.camera.height]).all(axis=1)
    indices = np.flatnonzero(inside)
    x, y = uv[indices].astype(int).T
    return indices, y, x, z[indices]


class SurfaceMap:
    """Consume a single paired observation. No route, simulator or future image input."""

    def __init__(self):
        self.epoch = -1
        self.latest = -1
        self.clocks = {}
        self.cameras = {}
        self.origin = None
        self.seen = set()
        self.views = deque(maxlen=8)
        self.pending = {}
        self.confirmed = []
        self.patches = EMPTY
        self.ids = np.empty(0, np.int64)
        self.disputed = np.empty(0, bool)
        self.last_seen = np.empty(0, np.int64)
        self.support = np.empty(0, np.int32)
        self.sources = {}  # first patch ID in each batch -> two exposure keys
        self.serial = 0

    @property
    def stale(self):
        return self.latest - self.last_seen > STALE_MS

    @property
    def supported(self):
        return self.patches[~(self.disputed | self.stale)]

    def retained_bytes(self):
        """NumPy payloads retained between updates, excluding transient workspace."""
        arrays = [self.patches, self.ids, self.last_seen, self.disputed, self.support]
        views = list(self.views)
        issues = [issue for queue in self.pending.values() for issue in queue]
        for view, ids in issues + self.confirmed:
            views.append(view)
            arrays.append(ids)
        for view in views:
            arrays.extend((view.pose, view.image))
        return sum({id(a): a.nbytes for a in arrays}.values())

    def _region(self, view, changes, prior):
        if not len(self.patches) or not (changes or prior):
            return np.empty(0, np.int64)
        idx, y, x, z = _screen(view, self.patches[:, :3])
        mask = np.zeros(view.image.shape[:2], np.float32)
        if prior:
            # Stay near the disputed layer. Preserve unrelated background patches
            # even when they project onto the same part of the image.
            uv, depth = view.project(np.asarray(prior))
            for point, dist in zip(uv, depth):
                if dist > 0:
                    cv.circle(mask, tuple(np.rint(point).astype(int)), round(.08 * view.camera.width),
                              float(dist), -1)
            return self.ids[idx[np.abs(mask[y, x] - z) < .075*z]]
        # Include the old and new locations. Point row numbers are snapshot-local.
        lost = [xyz for k, xyz in self.views[-1].tracks.items() if k not in view.tracks]
        sites = np.asarray(changes, float)
        if lost:
            uv, z = view.project(np.asarray(lost))
            close = cv.batchDistance(uv.astype(np.float32), sites.astype(np.float32),
                                     cv.CV_32F, K=1)[0][:, 0] < .13 * view.camera.width
            sites = np.vstack((sites, uv[close & (z > 0)]))
        for point in sites:
            cv.circle(mask, tuple(np.rint(point).astype(int)), round(.05 * view.camera.width), 1, -1)
        return self.ids[idx[mask[y, x] > 0]]

    def _review(self, view, s):
        """Use the sparse owner's rulings. An open group never supplies stereo."""
        review = s.get("review")
        if review:
            for event in review["events"]:
                key = event["vehicle_id"], event["camera_id"]
                if event["event"] == "check_requested":
                    region = self._region(view, s["changes_px"], review["targets"])
                    self.pending.setdefault(key, deque()).append((view, region))
                if event["event"] in ("prior_confirmed", "change_confirmed") and self.pending.get(key):
                    issue = self.pending[key].popleft()
                    if event["event"] == "change_confirmed":
                        self.confirmed.append(issue)
                    if not self.pending[key]:
                        del self.pending[key]
        elif s["pending_change"] and not self.pending:
            region = self._region(view, s["changes_px"], [])
            self.pending[view.key[:2]] = deque([(view, region)])
        elif not s["pending_change"] and self.pending:
            # Legacy snapshots provide only an all-clear for the whole group.
            self.confirmed = [issues[0] for issues in self.pending.values()]
            self.pending.clear()
        if self.pending or self.confirmed or self.disputed.any():
            regions = [ids for issues in self.pending.values() for _, ids in issues]
            regions.extend(ids for _, ids in self.confirmed)
            self.disputed = np.isin(self.ids, np.concatenate(regions)) if regions else np.zeros(len(self.ids), bool)

    def _fuse(self, view, new, corrected):
        """Merge nearby observations. Only retire flagged patches after corroboration."""
        removed = np.empty(0, np.int64)
        if corrected:
            # The independently checked location supersedes the old support.
            # Where the replacement lacks texture leave a hole.
            removed = self.ids[self.disputed]
            keep = ~self.disputed
            for attr in ("ids", "patches", "last_seen", "support", "disputed"):
                setattr(self, attr, getattr(self, attr)[keep])
        if len(self.patches):
            # Project current two-view evidence into the image. Only overlapping
            # depths count as repeats. An occluder never erases a remembered surface.
            idx, y, x, z = _screen(view, new[:, :3])
            depth = np.zeros(view.image.shape[:2], np.float32)
            depth[y, x] = z
            close = cv.dilate(depth, np.ones((3, 3), np.uint8))
            old, v, u, prior = _screen(view, self.patches[:, :3])
            same = (np.abs(close[v, u] - prior) < .025 * prior) & ~self.disputed[old]
            self.last_seen[old[same]] = view.at_ms
            self.support[old[same]] += 1
            depth.fill(0)
            depth[v[same], u[same]] = prior[same]
            occupied = cv.dilate(depth, np.ones((3, 3), np.uint8))
            new = new[idx[np.abs(occupied[y, x] - z) >= .025 * z]]
        n = len(new)
        self.ids = np.r_[self.ids, np.arange(self.serial, self.serial+n)]
        self.serial += n
        self.patches = np.vstack((self.patches, new))
        self.last_seen = np.r_[self.last_seen, np.full(n, view.at_ms, np.int64)]
        self.support = np.r_[self.support, np.full(n, 2, np.int32)]
        self.disputed = np.r_[self.disputed, np.zeros(n, bool)]
        return new, removed

    def update(self, camera: Camera, snapshot: dict) -> Delta:
        s = observation(snapshot)
        if s["time_source"] != "synthetic":
            raise ValueError("Surface reconstruction accepts simulation only")
        key = camera.vehicle_id, camera.camera_id
        at, epoch = s["at_ms"], s["epoch"]
        if key != (s["vehicle_id"], s["camera_id"]) or camera.calibration != s["calibration"]:
            raise ValueError("Unpaired camera and observation")
        if (epoch < self.epoch or at < self.latest or at <= self.clocks.get(key, -1)):
            raise ValueError("Late or duplicate observation")
        if epoch > self.epoch:
            self.__init__()
            self.epoch = epoch
        if self.cameras.get(key, camera) != camera:
            raise ValueError("Calibration changed within a map epoch")
        self.cameras[key] = camera
        self.latest = self.clocks[key] = at

        def hold(reason, area="No new depth"):
            return Delta(EMPTY, np.empty(0, np.int64), self.ids[self.disputed], reason, area, ())

        if s["status"] not in ("mapped", "first_view"):
            return hold({"need_features": "Too little texture to match.",
                         "need_parallax": "Waiting for a translated view."}.get(
                             s["status"], "Tracking lost. Keeping the last supported surfaces."))
        view, digest = _read(camera, s)
        if s["status"] == "first_view":
            if s["origin"] != dict(vehicle_id=key[0], camera_id=key[1], at_ms=at) or self.origin:
                raise ValueError("Invalid first-camera reference")
            self.origin = s["origin"].copy()
            self.views.append(view)
            self.seen.add(digest)
            return hold("One image gives texture. Move to a second viewpoint for depth.")
        if not self.origin or s["origin"] != self.origin:
            raise ValueError("Missing or mismatched first-camera reference")
        review = s.get("review")
        self._review(view, s)
        blocked = set()
        if review:
            blocked = {(c["vehicle_id"], c["camera_id"]) for c in review["cameras"]
                       if c["status"] != "usable"}
            if review["status"] == "limited":
                return hold("Camera restricted. Keeping earlier surfaces.", "Camera under review")
        duplicate = digest in self.seen
        self.seen.add(digest)
        if s["pending_change"] or review and review["status"] != "usable":
            return hold("Conflicting matches. Waiting for another angle.", "Disputed region")
        if duplicate:
            return hold("Repeated image. No independent depth evidence.")
        corrected = bool(self.confirmed)
        candidates = [v for v, _ in self.confirmed] if corrected else reversed(self.views)
        ref = _reference(view, (v for v in candidates if v.key[:2] not in blocked))
        if ref is None:
            return hold("Insufficient tracked overlap or parallax.")
        pair = _rectify(view, ref)
        if pair is None:
            return hold("No stable overlap within the stereo projection and disparity limits.")
        new = _stereo(view, ref, pair)
        if not len(new):
            return hold("No reliable two-way matches.")
        if corrected:
            self.views.clear()
            self.views.append(ref)
            self.confirmed.clear()
        self.views.append(view)
        added, removed = self._fuse(view, new, corrected)
        sources = ref.key, view.key
        if len(added):
            self.sources[self.serial-len(added)] = sources
            uv, _ = view.project(added[:, :3])
            counts = np.histogram2d(*uv.T, bins=([0, camera.width/3, 2*camera.width/3, camera.width],
                                                  [0, camera.height/3, 2*camera.height/3, camera.height]))[0]
            i, j = np.unravel_index(np.argmax(counts), counts.shape)
            area = ("Upper", "Middle", "Lower")[j] + " " + ("left", "center", "right")[i]
        else:
            area = "Previous coverage"
        reason = f"{len(added):,} new patches from two views."
        if len(removed):
            reason += f" Retired {len(removed):,} disputed patches."
        return Delta(added, removed, self.ids[self.disputed], reason, area, sources)
