"""Local, advisory depth of one visually identified loose end. No pilot access.

A distance is for one feature at one instant, never the entire strand or sweep.
We work at native pixel resolution because a thread can vanish at 160 x 120.
"""
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
import math

import numpy as np
from PIL import Image

from sim.so101.twin.profile import PROFILE
from .wrist_geometry import FOCAL, PRINCIPAL, WIDTH, HEIGHT


SIZE = np.array([800, 600])
SCALE = SIZE[0] / WIDTH
assert SIZE[1] == HEIGHT * SCALE
# Of the original patch, persist only a 256-bit intensity-comparison
# signature. Pixels and encoder snapshots never enter the local tip file.
_OFFSETS = np.random.default_rng(172).integers(-10, 11, (2, 2, 256))


def _native(view, xyz):
    projected = view.project(xyz)
    if projected is not None:
        return (np.array(projected[:2]) + .5) * SCALE - .5


def _ray(view, xy):
    xy = (np.asarray(xy) + .5) / SCALE - .5
    vector = view.axes @ np.r_[(xy - PRINCIPAL) / FOCAL, 1.]
    return vector / np.linalg.norm(vector)


def _signature(gray, xy):
    x, y = np.rint(xy).astype(int)
    if np.any(np.minimum([x, y], SIZE-1-[x, y]) < 10):
        return None
    a, b = gray[y + _OFFSETS[:, 0], x + _OFFSETS[:, 1]]
    if np.std(a) < 12:
        return None
    return int.from_bytes(np.packbits(a > b).tobytes(), 'big')


def _match(gray, center, signature):
    """Search for a historical signature. Never use it to fit new depth."""
    if np.any(np.minimum(center, SIZE-1-center) < 23):
        return None
    x, y = np.rint(center).astype(int)
    dy, dx = np.mgrid[-12:13, -12:13].reshape(2, -1, 1)
    a, b = gray[y + dy + _OFFSETS[:, 0, None], x + dx + _OFFSETS[:, 1, None]]
    bits = np.unpackbits(np.frombuffer(signature.to_bytes(32, 'big'), dtype=np.uint8))
    cost = ((a > b) != bits).sum(axis=1)
    cost[a.std(axis=1) < 12] = 256
    i = int(cost.argmin())
    far = ((dx - dx[i])**2 + (dy - dy[i])**2).ravel() > 25
    if cost[i] > 52 or cost[far].min() < cost[i] + 12:
        return None
    return np.array([x + dx[i, 0], y + dy[i, 0]])


def _correlate(gray, center, patch):
    """Find one distinct peak of zero-mean normalized correlation at native scale."""
    x, y = np.rint(center).astype(int)
    if min(x, y, SIZE[0]-1-x, SIZE[1]-1-y) < 30:
        return None
    search = gray[y-30:y+31, x-30:x+31].astype(float)
    windows = np.lib.stride_tricks.sliding_window_view(search, (21, 21))
    centered = windows - windows.mean(axis=(2, 3), keepdims=True)
    lengths = np.linalg.norm(centered, axis=(2, 3))
    ref = patch - patch.mean()
    denom = lengths * np.linalg.norm(ref)
    scores = np.full(lengths.shape, -1.)
    np.divide(np.einsum("ijkl,kl->ij", centered, ref), denom, out=scores,
              where=(lengths >= 12 * 21) & (denom > 0))
    j, i = np.unravel_index(scores.argmax(), scores.shape)
    yy, xx = np.indices(scores.shape)
    rivals = (xx-i)**2 + (yy-j)**2 > 25
    if (scores[j, i] < .82 or scores[rivals].max() >= scores[j, i] - .10
            or (i-20)**2 + (j-20)**2 > 12**2):
        return None
    return np.array([x+i-20, y+j-20])


@dataclass
class _Sight:
    view: object
    xy: np.ndarray
    # Used only to reproject an old estimate. Never change a measured ray.
    registration: object = None


def _solve(sights):
    """Least squares closest point to the measured camera rays in base mm."""
    if len(sights) < 3:
        return None
    eyes = np.array([s.view.eye for s in sights])
    rays = np.array([_ray(s.view, s.xy) for s in sights])
    baseline = np.linalg.norm(eyes - eyes[-1], axis=1)
    angles = np.arccos(np.clip(rays @ rays[-1], -1, 1))
    support = (baseline >= 12) & (baseline <= 250)
    if not support.any() or baseline.max() > 250:
        return None
    # Nearby refinements can improve the fit, but cannot supply the third
    # independent angle. Require an observation separated from both ends.
    other = np.linalg.norm(eyes - eyes[baseline.argmax()], axis=1)
    if not np.any((baseline >= 2) & (other >= 2)):
        return None
    angle = float(angles[support].max())
    if not .027 <= angle <= math.pi / 2:
        return None
    perp = np.eye(3) - rays[:, :, None] * rays[:, None, :]
    try:
        xyz = np.linalg.solve(perp.sum(axis=0), np.einsum('ijk,ik->j', perp, eyes))
    except np.linalg.LinAlgError:
        return None
    ranges = np.linalg.norm(xyz - eyes, axis=1)
    if not np.all((ranges >= 70) & (ranges <= 2000)):
        return None
    errors = []
    for s in sights:
        uv = _native(s.view, xyz)
        if uv is None:
            return None
        errors.append(float(np.linalg.norm(s.xy - uv)))
    if max(errors) > 2.5:
        return None
    # Two pixels of localization error per endpoint. This sensitivity estimate
    # omits mount, encoder and lens error. It is not a guaranteed bound.
    swing = 4 / (FOCAL * SCALE)
    sensitivity = math.ceil(float(ranges.max()) * swing / (angle - swing))
    return dict(xyz_mm=xyz.round(3).tolist(), capture_ms=sights[-1].view.capture,
                views=len(sights), sensitivity_mm=sensitivity,
                max_error_px=round(max(errors), 2))


def _gripper_distance(geometry, xyz):
    """Distance to the nearest nominal oriented collision box at this pose."""
    model, data = geometry.model, geometry.data
    distances = {}
    for i in range(model.ngeom):
        name = model.body(model.geom_bodyid[i]).name
        if (name not in ('gripper', 'moving_jaw_so101_v1') or
                not model.geom_contype[i] or model.geom(i).name == 'camera-housing'):
            continue
        box = model.geom_aabb[i] * 1000
        local = (xyz - data.geom_xpos[i] * 1000) @ data.geom_xmat[i].reshape(3, 3)
        distance = np.linalg.norm(np.maximum(0., np.abs(local - box[:3]) - box[3:]))
        distances[name] = min(distance, distances.get(name, math.inf))
    if len(distances) != 2:
        raise ValueError("Missing jaw geometry")
    return float(min(distances.values()))


def _support(view, xyz, rows, error):
    """Check nearby layers without attaching an unrelated point to the tip."""
    uv = _native(view, xyz)
    if uv is None:
        return "conflict"
    support = "no_nearby_point"
    for row in rows:
        other = _native(view, row[:3])
        if other is not None and np.linalg.norm(other - uv) <= 6:
            if np.linalg.norm(xyz - row[:3]) > error:
                return "conflict"
            support = "consistent_projection"
    return support


def _key(row):
    return sha256(json.dumps(row, allow_nan=False).encode()).hexdigest()[:32]


def _anchors(view, rows, stamp=None):
    """Bind a local record to visible landmarks from the same map observation."""
    from .task_scene import _appearance
    batches = {}
    for row in rows:
        if stamp is not None and row[6] != stamp:
            continue
        if 0 <= view.capture - row[6] <= 86_400_000 and _appearance(view, row) == "compatible":
            batches.setdefault(row[6], set()).add(_key(row))
    latest = max((s for s, keys in batches.items() if len(keys) >= 8), default=None)
    return latest, batches.get(latest, set())


def _features(gray, view, rows, anchors, tip):
    """Local comparisons at map projections, independent of the endpoint patch."""
    points = {_key(row): row[:3] for row in rows}
    features = []
    for key in anchors:
        pixel = _native(view, points[key]) if key in points else None
        value = None
        if pixel is not None and np.linalg.norm(pixel - tip) > 45:
            value = _signature(gray, pixel)
        features.append(None if value is None else f"{value:064x}")
    return features


def _registration(gray, view, rows, ids, prior, predicted):
    """Estimate shared image drift from independent map patches around the tip.

    Never fit to the tip itself, extrapolate outside support, or move a map
    point. The adjustment applies to a historical image hint only.
    """
    if "features" not in prior:
        return None
    points = {_key(row): row[:3] for row in rows if row[6] == prior["map_ms"]}
    positions, offsets = [], []
    for key, feature in zip(prior["anchors"], prior["features"], strict=True):
        if not feature or key not in ids or key not in points:
            continue
        uv = _native(view, points[key])
        if uv is None or np.linalg.norm(uv - predicted) <= 45:
            continue
        found = _match(gray, uv, int(feature, 16))
        if found is None or any(np.linalg.norm(uv - p) < 30 for p in positions):
            continue
        positions.append(uv)
        offsets.append(found - uv)
    if len(positions) < 6:
        return None
    offsets = np.asarray(offsets)
    median = np.median(offsets, axis=0)
    agrees = np.linalg.norm(offsets - median, axis=1) <= 2.5
    count = int(agrees.sum())
    if count < 6 or 3 * count < 2 * len(offsets):
        return None
    bearings = np.asarray(positions)[agrees] - predicted
    angles = np.sort(np.arctan2(bearings[:, 1], bearings[:, 0]))
    # A gap of a half circle means the anchors can all lie on one side.
    if np.diff(np.r_[angles, angles[0] + 2*math.pi]).max() >= math.pi:
        return None
    shift = np.median(offsets[agrees], axis=0)
    if np.linalg.norm(shift) > 10:
        return None
    return shift, count


def _unknown(status="unknown"):
    return dict(status=status, clearance="unknown", motion_permitted=False,
                calibration="nominal_unverified", scope="one_tip_only")


class StrandDepth:
    """Follow one endpoint across distinct views. No actuator or task authority."""

    def __init__(self, store=None):
        self.store = store
        self.sights = []
        self.patch = None
        self.gray = self.match = self.last = self.view = None
        self.registration = None
        self.prior = store.load_tip() if store else None

    def _forget(self, status="unknown"):
        self.sights.clear()
        self.patch = self.prior = self.match = self.view = None
        return _unknown(status)

    def prepare(self, sample, view, rows):
        """Recheck historical identity against this measured capture before inspection."""
        self.gray = self.match = self.view = None
        self.registration = None
        if (sample.get("id") != PROFILE["arm_id"] or type(sample.get("capture")) is not int
                or view.capture != sample["capture"] or type(sample.get("ms")) is not int
                or abs(sample["ms"] - view.capture) > 25 or sample.get("state") != "Holding"
                or sample.get("busy") or any(sample.get("faults", []))
                or self.last is not None and view.capture <= self.last
                or sample.get("simulation") and self.store is not None
                or any(row[6] > view.capture for row in rows)):
            self._forget()
            return None
        if self.sights and view.capture - self.sights[0].view.capture > 300_000:
            self._forget()
        self.last = view.capture
        with Image.open(BytesIO(sample["jpeg"])) as source:
            if source.format != "JPEG" or source.size != tuple(SIZE):
                self._forget()
                return None
            self.gray = np.asarray(source.convert("L"))
        self.counts = tuple(sample["row"][0])
        self.view = view
        prior = self.prior
        if not prior:
            return None
        age = view.capture - prior["capture_ms"]
        _, ids = _anchors(view, rows, prior["map_ms"])
        if not 0 < age <= 86_400_000 or len(ids.intersection(prior["anchors"])) < 8:
            self.prior = None
            return None
        point = np.array(prior["xyz_mm"])
        predicted = _native(view, point)
        if predicted is not None:
            self.match = _match(self.gray, predicted, int(prior["signature"], 16))
        if self.match is not None:
            self.registration = _registration(self.gray, view, rows, ids, prior, predicted)
        offset = self.registration[0] if self.registration else 0
        if (self.match is None or np.linalg.norm(predicted + offset - self.match) > 2.5
                or _support(view, point, rows, prior["sensitivity_mm"]) == "conflict"):
            self.prior = self.match = None
            self.registration = None
            return None
        return np.rint((self.match + .5) * 1000 / SIZE).astype(int).tolist()

    def _remember(self, fresh, view, xy, rows):
        if not self.store:
            return
        stamp, anchors = _anchors(view, rows)
        signature = _signature(self.gray, xy)
        if stamp is not None and signature is not None:
            record = dict(fresh, signature=f"{signature:064x}",
                          map_ms=stamp, anchors=sorted(anchors)[:32])
            record["features"] = _features(self.gray, view, rows, record["anchors"], xy)
            self.store.save_tip(record)
            self.prior = record

    def measure(self, evidence, geometry, view, rows):
        """Use image evidence for exactly the exposure passed to prepare()."""
        tip = evidence.get("tip")
        if (self.view is not view or self.gray is None or not tip
                or evidence["capture_ms"] != view.capture or evidence["hazard"] == "contact"):
            return self._forget()
        self.view = None
        # Viewpoint search also uses WristGeometry.eye, which changes MuJoCo's
        # working pose. Always restore the paired measurement before distance.
        eye = geometry.eye(self.counts)
        if (not np.allclose(eye, view.eye)
                or not np.allclose(geometry.data.camera("wrist").xmat.reshape(3, 3)
                                   * [1, -1, -1], view.axes)
                or not np.allclose(np.degrees(geometry.data.qpos), view.measured_deg)):
            return self._forget()
        xy = np.rint(np.array(tip) * SIZE / 1000 - .5).astype(int)
        if self.match is not None:
            if np.linalg.norm(xy - self.match) > 12:
                return self._forget("conflict")
            xy = self.match
        if self.patch is None:
            x, y = xy
            if min(x, y, SIZE[0]-1-x, SIZE[1]-1-y) < 30:
                return self._forget()
            patch = self.gray[y-10:y+11, x-10:x+11].astype(float)
            if _correlate(self.gray, xy, patch) is None:
                return self._forget()
            self.patch = patch
        else:
            xy = _correlate(self.gray, xy, self.patch)
            if xy is None:
                return self._forget()
        # Repeated stationary frames and a shadow copy cannot vote twice.
        self.sights = [s for s in self.sights if np.linalg.norm(s.view.eye - view.eye) >= .5]
        self.sights = self.sights[-7:] + [_Sight(view, xy, self.registration)]
        fresh = _solve(self.sights)
        p = fresh or self.prior
        if p is None:
            return _unknown()
        xyz = np.array(p["xyz_mm"])
        if not fresh:
            # A single historical reprojection cannot override contradictory
            # parallax in more recent sightings, even with similar texture.
            for sight in self.sights:
                projected = _native(sight.view, xyz)
                shift = sight.registration[0] if sight.registration else 0
                if projected is None or np.linalg.norm(projected+shift-sight.xy) > 2.5:
                    return self._forget("conflict")
        support = _support(view, xyz, rows, p["sensitivity_mm"])
        if (support == "conflict" or
                fresh and self.prior and np.linalg.norm(xyz - self.prior["xyz_mm"])
                > p["sensitivity_mm"] + self.prior["sensitivity_mm"]):
            return self._forget("conflict")
        if fresh:
            self._remember(fresh, view, xy, rows)
        report = dict(_unknown(), status="multi_view" if fresh else "historical_projection",
                    views=p["views"], source_ms=p["capture_ms"], capture_ms=view.capture,
                    camera_range_mm=round(float(np.linalg.norm(xyz - view.eye))),
                    gripper_box_distance_mm=round(_gripper_distance(geometry, xyz)),
                    pixel_sensitivity_mm=p["sensitivity_mm"], residual_px=p["max_error_px"],
                    map_support=support)
        if not fresh and self.registration:
            shift, count = self.registration
            error = _native(view, xyz) - xy
            report.update(registration_anchors=count,
                          unadjusted_error_px=round(float(np.linalg.norm(error)), 2),
                          registered_error_px=round(float(np.linalg.norm(error + shift)), 2))
        return report
