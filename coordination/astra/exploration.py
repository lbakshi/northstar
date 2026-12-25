"""Choose one simulated observation at a time from camera and visual-map evidence."""
from collections import Counter
from dataclasses import dataclass
from math import hypot

import cv2 as cv
import numpy as np

from interfaces.observations.camera import Exposure
from .camera_review import MIN_SUPPORT, separated
from .visual_map import MIN_TRACKS


# The central 4x4 cells subtend the initial image. Include a one-cell rim on each side.
GRID = 6
SUPPORT = 3
GOAL = 24
CORE_GOAL = 12
DEFAULT_BUDGET = 14
MAX_IMAGES = 40
STEPS = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}


def coverage(points, lens):
    """Count distinct image locations in the first camera's extended field of view."""
    counts = np.zeros((GRID, GRID), dtype=int)
    if points:
        xyz = np.asarray(points)[:, :3]
        xyz = xyz[xyz[:, 2] > 0]
        uv = xyz[:, :2]/xyz[:, 2:] * (lens.fx, lens.fy) + (lens.cx, lens.cy)
        # Repeated estimates of one corner cannot fill a cell on their own.
        _, keep = np.unique(np.floor(uv/8), axis=0, return_index=True)
        cells = np.floor(uv[keep] * 4 / (lens.width, lens.height)).astype(int) + 1
        inside = cells[((cells >= 0) & (cells < GRID)).all(axis=1)]
        np.add.at(counts, (inside[:, 1], inside[:, 0]), 1)
    return counts


def _detail(frame):
    """Measure textured borders in just this exposure, without sampling future views."""
    gray = cv.imdecode(np.frombuffer(frame.jpeg, np.uint8),
                       cv.IMREAD_GRAYSCALE | cv.IMREAD_IGNORE_ORIENTATION)
    corners = cv.goodFeaturesToTrack(gray, 500, .025, 9)
    if corners is None:
        return dict.fromkeys(STEPS, 0.)
    uv = corners.reshape(-1, 2)/(frame.camera.width, frame.camera.height) - .5
    return {name: float(np.mean((uv @ delta) > .2)) for name, delta in STEPS.items()}


@dataclass(frozen=True)
class Choice:
    direction: str | None
    reason: str
    cells: int
    core: int
    image_limit: int
    predicted_groups: int | None = None
    stable_matches: int | None = None
    potential_cells: float | None = None
    continued_for_progress: bool = False


def _check_angles(state, review, lens, pose, candidates):
    """Predict overlap using the current map, without seeing any candidate images."""
    xyz = np.asarray(state["points"])[:, :3]
    ids = state["landmark_ids"]
    lookup = dict(zip(ids, xyz))
    groups = []
    disputed = set()
    for group in review.get("groups", ()):
        keys = group["target_ids"]
        disputed.update(keys)
        known = [lookup[k] for k in keys if k in lookup]
        if known:
            groups.append((np.asarray(group["center"]), np.asarray(known), group["required"],
                           group.get("provisional", [])))
    if not groups:
        groups.append((np.asarray(review["center"]), np.asarray(review["targets"]), MIN_SUPPORT, []))
    stable = [i for u, v, i in state["pixels"] if ids[i] not in disputed]

    for name, predicted in candidates.items():
        def margins(points):
            local = (points-predicted) @ pose[:, :3].T
            rays = local[:, :2]/np.maximum(local[:, 2:], 1e-6)
            uv = (rays*(lens.fx, lens.fy) + (lens.cx, lens.cy))/(lens.width, lens.height)
            return np.where(local[:, 2] > 0, np.minimum(uv, 1-uv).min(axis=1), -1)

        anchors = int((margins(xyz[stable]) > .03).sum())
        reachable = 0
        support = 0.
        for origin, targets, required, provisional in groups:
            margin = margins(targets)
            useful = (margin > .03) & separated(origin, predicted, targets)
            count = int(useful.sum())
            reachable += int(count >= required)
            # Each group has equal weight. Keep some margin for pose error.
            support += float(useful.mean()) + .25*float(np.median(margin))
            if len(provisional) >= required:
                # A third view should see the candidate new locations from
                # a baseline distinct from both previous observations.
                shifted = np.asarray([p["point"] for p in provisional])
                other = np.asarray([p["center"] for p in provisional])
                testable = ((margins(shifted) > .03) & separated(origin, predicted, shifted)
                            & separated(other, predicted, shifted))
                support += float(testable.mean())
        yield name, anchors, reachable, support/len(groups)


class Explorer:
    """The body accepts single steps on a bounded XY slide. No environment model is supplied."""
    def __init__(self, travel, budget):
        self.automatic = budget is None
        if self.automatic:
            budget = DEFAULT_BUDGET
        if type(budget) is not int or not 1 <= budget <= MAX_IMAGES:
            raise ValueError("Expected an observation budget from 1 to 40")
        if type(travel) is not int or travel < 1:
            raise ValueError("Expected positive simulated travel in steps")
        self.travel, self.budget = travel, budget
        self.visits = Counter()
        self.misses = set()
        self.position = (0, 0)
        self.previous = None
        self.last_ms = -1
        self.first_lens = None
        self.baseline_steps = None
        self.had_conflict = False
        self.check_positions = set()
        self.best_cells = 0
        self.expect_check = False
        self.done = False

    def choose(self, frame: Exposure, state):
        """Track requested steps internally. No measured pose or preview enters the policy."""
        if (self.done or frame.time_source != "synthetic" or state["time_source"] != "synthetic"
                or state["motion_permitted"] is not False or state["at_ms"] != frame.at_ms
                or state["vehicle_id"] != frame.camera.vehicle_id
                or state["camera_id"] != frame.camera.camera_id or frame.at_ms <= self.last_ms
                or self.first_lens is not None and frame.camera != self.first_lens):
            raise ValueError("Expected a fresh paired virtual view on the same camera")
        self.first_lens = frame.camera
        self.last_ms = frame.at_ms
        position = self.position
        self.visits[position] += 1
        counts = coverage(state["points"], frame.camera)
        supported = counts >= SUPPORT
        cells, core = int(supported.sum()), int(supported[1:-1, 1:-1].sum())
        mapped = state["status"] == "mapped"
        # Preserve survey time spent on a distinct, registered recheck. Failed
        # registration and revisiting a position cannot keep a scan alive.
        if (self.automatic and self.expect_check and mapped and not state["epoch"]
                and position not in self.check_positions):
            self.check_positions.add(position)
            self.budget = min(MAX_IMAGES, self.budget+1)

        x, y = position
        choices = {}
        for name, (dx, dy) in STEPS.items():
            dest = (x+dx, y+dy)
            if max(map(abs, dest)) <= self.travel and (position, dest) not in self.misses:
                choices[name] = dest

        def decide(direction, reason, **prediction):
            self.done = direction is None
            self.previous = position
            self.expect_check = (prediction.get("predicted_groups", 0) > 0 and
                                 prediction.get("stable_matches", 0) >= MIN_TRACKS)
            if direction is not None:
                self.position = choices[direction]
            return Choice(direction, reason, cells, core, self.budget, **prediction)

        if state["epoch"] != 0:
            return decide(None, "map_reset")
        review = state.get("review", {})
        limited = review.get("status") == "limited"
        if mapped and not limited and not state["pending_change"] and cells >= GOAL and core >= CORE_GOAL:
            return decide(None, "coverage_reached")
        # A late correction can invalidate old points. Continue rebuilding only
        # while each extra image beats the entire survey's previous coverage.
        at_limit = self.visits.total() >= self.budget
        improving = (self.automatic and bool(self.check_positions) and self.budget < MAX_IMAGES
                     and mapped and not limited and not state["pending_change"] and cells > self.best_cells)
        self.best_cells = max(self.best_cells, cells)
        if at_limit and not improving:
            return decide(None, "budget_exhausted")

        if state["status"] in ("unregistered", "need_features"):
            # Avoid repeating the same failed crossing. Return for overlap when possible.
            if self.previous is None:
                return decide(None, "no_visual_anchor")
            self.misses.add((self.previous, position))
            for name, dest in choices.items():
                if dest == self.previous:
                    return decide(name, "recover_overlap")
            return decide(None, "lost_tracking")
        if not choices:
            return decide(None, "no_useful_step")

        detail = _detail(frame)
        if not mapped:
            # Choose an image-rich edge for parallax. Do not return to the first pose.
            fresh = [name for name, p in choices.items() if not self.visits[p]]
            if not fresh:
                return decide(None, "insufficient_parallax")
            return decide(max(fresh, key=detail.get), "seek_parallax")

        # Predict where a translated view overlaps the angular grid. Only the
        # estimated pose and visible depths enter this projection. The first
        # accepted baseline defines the map unit, never a physical length.
        if self.baseline_steps is None:
            self.baseline_steps = max(1., hypot(x, y))
        pose = np.asarray(state["pose"])
        center = -pose[:, :3].T @ pose[:, 3]
        points = np.asarray(state["points"])
        depth = np.median(points[[p[2] for p in state["pixels"]], 2])
        lens = frame.camera
        scale = np.array([4*lens.fx/lens.width, 4*lens.fy/lens.height])/depth
        deficit = np.maximum(0, 1-counts/SUPPORT)
        grid = np.arange(GRID)

        def footprint(position):
            shift = position[:2]*scale
            left, top = shift+1
            width = np.clip(np.minimum(grid+1, left+4)-np.maximum(grid, left), 0, 1)
            height = np.clip(np.minimum(grid+1, top+4)-np.maximum(grid, top), 0, 1)
            return np.outer(height, width)

        candidates = {name: center + np.array([*STEPS[name], 0])/self.baseline_steps
                      for name in choices}
        gains = {name: float((deficit*footprint(p)).sum()) for name, p in candidates.items()}

        focus = (state["sector"] or "").replace("upper", "up").replace("lower", "down").split()

        def rank(name):
            return (gains[name] + detail[name] + (1.5 if name in focus else 0)
                    - 1.2*self.visits[choices[name]])

        if state["pending_change"] and review.get("targets"):
            self.had_conflict = True

            def recheck(option):
                name, anchors, reachable, support = option
                # Protect pose tracking. Prefer a baseline useful to several
                # groups. A new position breaks ties before unexplored area.
                return (anchors >= MIN_TRACKS, reachable,
                        support - .2*self.visits[choices[name]], rank(name))

            options = _check_angles(state, review, lens, pose, candidates)
            best, anchors, groups, _ = max(options, key=recheck)
            return decide(best, "recheck_change", predicted_groups=groups,
                          stable_matches=anchors, potential_cells=round(gains[best], 2))
        if limited:
            return decide(max(choices, key=rank), "recheck_camera")

        def pair_gain(name):
            # Once the hold lifts, missing regions need two overlapping views.
            # Predict a second step without committing to it or sampling an image.
            p = candidates[name]
            candidate = footprint(p)
            shared = np.minimum(footprint(center), candidate)
            now = float((deficit*shared).sum())
            later = 0.
            if self.visits.total()+1 < self.budget:
                u, v = choices[name]
                for dx, dy in STEPS.values():
                    dest = u+dx, v+dy
                    if max(map(abs, dest)) > self.travel or (choices[name], dest) in self.misses:
                        continue
                    following = footprint(p + np.array([dx, dy, 0])/self.baseline_steps)
                    pair = np.minimum(candidate, following)
                    later = max(later, float((deficit*np.maximum(pair-shared, 0)).sum()))
            return now + .8*later + .18*rank(name)

        if at_limit:
            fresh = [name for name, dest in choices.items() if not self.visits[dest] and gains[name] >= 1]
            if not fresh:
                return decide(None, "budget_exhausted")
            best = max(fresh, key=pair_gain)
            self.budget += 1
        else:
            best = max(choices, key=pair_gain if self.had_conflict else rank)
        return decide(best, "recheck_change" if state["pending_change"] else "extend_coverage",
                      potential_cells=round(gains[best], 2), continued_for_progress=at_limit)
