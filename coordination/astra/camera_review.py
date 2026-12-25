"""Per-survey checks for contradictory landmark measurements. No simulator inputs."""
from dataclasses import dataclass, field

import cv2 as cv
import numpy as np

from .visual_map import MAX_ERROR_PX, MIN_MATCHES, MIN_PARALLAX_DEG, Keyframe, _error, _matches, _triangulate


MIN_SUPPORT = 6
ALTERNATE_MS = 1500


def disagreement(view, landmarks, rejected):
    """Also catch a small patch moving coherently amid many good background matches."""
    if len(rejected) < MIN_SUPPORT:
        return False
    if len(rejected) >= .1*len(view.tracks):
        return True
    xyz = np.array([landmarks[key][0] for key, j in rejected])
    local = xyz @ view.pose[:, :3].T + view.pose[:, 3]
    valid = local[:, 2] > 0
    predicted = local[valid, :2]/local[valid, 2:]
    rays = view.rays[[j for key, j in rejected]][valid]
    residual = (rays-predicted)*view.focal
    # A small minority needs a shift well outside the pose-fit tolerance.
    # Near-threshold errors often share a direction when a pose drifts.
    large = residual[np.linalg.norm(residual, axis=1) > 4*MAX_ERROR_PX]
    for delta in large:
        close = np.linalg.norm(large-delta, axis=1) <= MAX_ERROR_PX
        if close.sum() >= MIN_SUPPORT:
            return True
    return False


def center(view):
    return -view.pose[:, :3].T @ view.pose[:, 3]


def separated(first, second, points):
    """A different ID or a camera rotation alone cannot confirm depth."""
    a = points - first
    b = points - second
    sine = np.linalg.norm(np.cross(a, b), axis=1)
    lengths = np.linalg.norm(a, axis=1)*np.linalg.norm(b, axis=1)
    return sine > lengths*np.sin(np.radians(MIN_PARALLAX_DEG))


@dataclass
class Conflict:
    anchor: Keyframe
    # Keypoint in the conflicting image -> (original landmark ID, original XYZ).
    disputed: dict
    # A provisional second sighting never enters the map by itself.
    witnesses: dict = field(default_factory=dict)
    best_prior: int = 0
    best_shifted: int = 0

    @property
    def required(self):
        return max(MIN_SUPPORT, int(np.ceil(.25*len(self.disputed))))

    def third_view(self, view, shifted):
        """Verify the new triangulation against a separate, earlier sighting."""
        checked = []
        for item in shifted:
            key, j, xyz, _ = item
            witness = self.witnesses.get(key)
            if witness is None:
                self.witnesses[key] = (view.at_ms, view.pose, view.rays[j].copy(), view.focal, xyz)
                continue
            at_ms, pose, ray, focal, _ = witness
            point = xyz[None, :]
            if (view.at_ms > at_ms
                    and separated(-pose[:, :3].T @ pose[:, 3], center(view), point)[0]
                    and _error(pose, point, ray[None, :], focal)[0] <= MAX_ERROR_PX):
                checked.append(item)
        return checked

    def prediction(self):
        """Keep tentative positions separate from the accepted map."""
        return dict(center=center(self.anchor).tolist(), target_ids=[k for k, _ in self.disputed.values()],
                    required=self.required, best_prior=self.best_prior, best_shifted=self.best_shifted,
                    provisional=[dict(center=(-pose[:, :3].T @ pose[:, 3]).tolist(), point=xyz.tolist())
                                 for _, pose, _, _, xyz in self.witnesses.values()])

    def check(self, view):
        """Measure support for the old position and for a new triangulation separately."""
        old, shifted = {}, []
        pairs = [(i, j) for i, j in _matches(self.anchor, view) if i in self.disputed]
        # A positive observation of the original landmark is also evidence if the
        # suspect image itself was a poor descriptor match.
        tracked = {key:j for j, key in view.tracks.items()}
        original = [(tracked[k], k, xyz) for k, xyz in self.disputed.values() if k in tracked]
        if original:
            valid = separated(center(self.anchor), center(view), np.array([p for _, _, p in original]))
            old.update({j:k for (j, k, _), ok in zip(original, valid) if ok})
        if not pairs:
            return old, shifted
        xyz = np.array([self.disputed[i][1] for i, j in pairs])
        valid = separated(center(self.anchor), center(view), xyz)
        errors = _error(view.pose, xyz, view.rays[[j for i, j in pairs]], view.focal)
        candidates = []
        for (i, j), ok, error in zip(pairs, valid, errors):
            key = self.disputed[i][0]
            if not ok or key in tracked or j in view.tracks:
                continue
            if error <= MAX_ERROR_PX:
                old[j] = key
            elif error > 2*MAX_ERROR_PX:
                candidates.append((i, j))
        # A mismatch is not evidence of a new position until both views project
        # the same feature consistently, in front of both cameras, with parallax.
        for (i, j), point, error in _triangulate(self.anchor, view, candidates):
            shifted.append((self.disputed[i][0], j, point, error))
        return old, shifted


class CameraReview:
    """Temporary, reversible trust per (vehicle, camera) inside one map epoch."""
    def __init__(self):
        self.pending = []
        self.limited = {}  # source -> first clean recovery center or None
        self.last_seen = {}
        self.events = []

    def disputed_ids(self):
        return {key for issue in self.pending for key, _ in issue.disputed.values()}

    def blocked(self, source):
        return source in self.limited or any(c.anchor.source == source for c in self.pending)

    def _event(self, name, source, count):
        self.events.append(dict(event=name, vehicle_id=source[0], camera_id=source[1], support=count))

    def _recover(self, ref, view, landmarks, rejected):
        # Check against a different, usable camera. Repeating a good frame at the
        # same position is still only one check.
        source = view.source
        if (len(rejected) > .05*len(view.tracks) or ref.source == source
                or self.blocked(ref.source) or len(view.tracks) < MIN_MATCHES):
            return
        previous = self.limited[source]
        if previous is None:
            self.limited[source] = center(view)
            self._event("recovering", source, len(view.tracks))
            return
        xyz = np.array([landmarks[k][0] for k in view.tracks.values()])
        support = int(separated(previous, center(view), xyz).sum())
        if support >= MIN_MATCHES:
            del self.limited[source]
            self._event("restored", source, support)

    def inspect(self, ref, view, landmarks, rejected):
        """Return whether to hold this view and any independently checked replacements."""
        source = view.source
        self.last_seen[source] = view.at_ms
        changed = disagreement(view, landmarks, rejected)
        if source in self.limited:
            if changed:
                self.limited[source] = None
                self._event("held", source, len(rejected))
            else:
                self._recover(ref, view, landmarks, rejected)
            return source in self.limited or bool(self.pending), []

        replacements = []
        covered = set()
        remaining = []
        alternate = any(k != source and view.at_ms-t <= ALTERNATE_MS
                        for k, t in self.last_seen.items() if k not in self.limited)
        for conflict in self.pending:
            reporter = conflict.anchor.source
            covered.update(key for key, _ in conflict.disputed.values())
            # Give another active camera first chance. Unhelpful arrivals must
            # not restart that wait. A new angle from the reporter can resolve
            # geometry, but never penalizes or restores the camera itself.
            age = view.at_ms - conflict.anchor.at_ms
            if age <= 0:
                remaining.append(conflict)
                continue
            old, shifted = conflict.check(view)
            # Diagnostic only. Votes from separate images cannot be added together.
            conflict.best_prior = max(conflict.best_prior, len(old))
            conflict.best_shifted = max(conflict.best_shifted, len(shifted))
            required = conflict.required
            if source == reporter and alternate and age <= ALTERNATE_MS:
                # While waiting for an independent camera, require a third
                # separated observation per point. Never rate the source.
                shifted = conflict.third_view(view, shifted)
                if len(shifted) < max(required, 2*len(old)):
                    remaining.append(conflict)
                    continue
            if len(old) >= max(required, 2*len(shifted)):
                # A camera under review cannot disqualify another one.
                if source != reporter and (changed or self.blocked(source)):
                    remaining.append(conflict)
                    continue
                self._event("prior_confirmed", reporter, len(old))
                if source != reporter:
                    self.limited[reporter] = None
            elif len(shifted) >= max(required, 2*len(old)):
                self._event("change_confirmed", reporter, len(shifted))
                replacements.extend(shifted)
            else:
                remaining.append(conflict)
        self.pending = remaining

        fresh = [(key, j) for key, j in rejected if key not in covered]
        if changed and (not covered or disagreement(view, landmarks, fresh)):
            disputed = {j: (key, landmarks[key][0]) for key, j in fresh}
            self.pending.append(Conflict(view, disputed))
            self._event("check_requested", source, len(fresh))
        return bool(self.pending) or changed, replacements

    def report(self, source, camera, view):
        def status(key):
            if key in self.limited:
                return "limited"
            return "checking" if self.blocked(key) else "usable"

        report = dict(status=status(source) if source in self.last_seen else "unassessed",
                      events=list(self.events), unresolved=len(self.pending),
                      cameras=[dict(vehicle_id=k[0], camera_id=k[1], status=status(k))
                               for k in self.last_seen])
        if self.pending:
            report["groups"] = [c.prediction() for c in self.pending]
            issue = self.pending[0]
            ids, xyz = zip(*issue.disputed.values())
            report.update(center=center(issue.anchor).tolist(), target_ids=list(ids),
                          targets=np.asarray(xyz).tolist(), target_pixels=[])
            if view is not None:
                # Where the disputed *prior* would project in this observation.
                local = np.asarray(xyz) @ view.pose[:, :3].T + view.pose[:, 3]
                front = local[local[:, 2] > 0]
                if len(front):
                    K = np.array([[camera.fx, 0, camera.cx], [0, camera.fy, camera.cy], [0, 0, 1.]])
                    pixels, _ = cv.projectPoints(front, np.zeros(3), np.zeros(3), K,
                                                 np.array(camera.distortion, float))
                    report["target_pixels"] = [[u, v] for u, v in pixels[:, 0]
                                               if 0 <= u < camera.width and 0 <= v < camera.height]
        return report
