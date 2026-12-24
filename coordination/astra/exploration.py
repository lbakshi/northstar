"""Choose one simulated observation at a time from camera and visual-map evidence."""
from collections import Counter
from dataclasses import dataclass
from math import hypot

import cv2 as cv
import numpy as np

from interfaces.observations.camera import Exposure
from .camera_review import separated


# The central 4x4 cells subtend the initial image. Include a one-cell rim on each side.
GRID = 6
SUPPORT = 3
GOAL = 24
CORE_GOAL = 12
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


class Explorer:
    """The body accepts single steps on a bounded XY slide. No environment model is supplied."""
    def __init__(self, travel, budget):
        if type(budget) is not int or not 1 <= budget <= 40:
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

        x, y = position
        choices = {}
        for name, (dx, dy) in STEPS.items():
            dest = (x+dx, y+dy)
            if max(map(abs, dest)) <= self.travel and (position, dest) not in self.misses:
                choices[name] = dest

        def decide(direction, reason):
            self.done = direction is None
            self.previous = position
            if direction is not None:
                self.position = choices[direction]
            return Choice(direction, reason, cells, core)

        mapped = state["status"] == "mapped"
        if state["epoch"] != 0:
            return decide(None, "map_reset")
        review = state.get("review", {})
        limited = review.get("status") == "limited"
        if mapped and not limited and not state["pending_change"] and cells >= GOAL and core >= CORE_GOAL:
            return decide(None, "coverage_reached")
        if self.visits.total() >= self.budget:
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

        def gain(direction):
            # Fraction of each under-observed cell expected in the next view.
            shift = (center[:2] + np.asarray(STEPS[direction])/self.baseline_steps)*scale
            left, top = shift+1
            width = np.clip(np.minimum(grid+1, left+4)-np.maximum(grid, left), 0, 1)
            height = np.clip(np.minimum(grid+1, top+4)-np.maximum(grid, top), 0, 1)
            return float((deficit*np.outer(height, width)).sum())

        focus = (state["sector"] or "").replace("upper", "up").replace("lower", "down").split()

        def rank(name):
            return (gain(name) + detail[name] + (1.5 if name in focus else 0)
                    - 1.2*self.visits[choices[name]])

        if state["pending_change"] and review.get("targets"):
            targets = np.asarray(review["targets"])
            origin = np.asarray(review["center"])

            def recheck(name):
                # Prefer a new baseline that keeps the questioned features in view.
                next_center = center + np.array([*STEPS[name], 0])/self.baseline_steps
                local = (targets-next_center) @ pose[:, :3].T
                uv = local[:, :2]/np.maximum(local[:, 2:], 1e-6)
                uv = (uv*(lens.fx, lens.fy) + (lens.cx, lens.cy))/(lens.width, lens.height)
                margin = np.minimum(uv, 1-uv).min(axis=1)
                useful = (local[:, 2] > 0) & (margin > .03) & separated(origin, next_center, targets)
                return (float(useful.mean()) - .2*self.visits[choices[name]],
                        float(np.median(margin)), rank(name))

            return decide(max(choices, key=recheck), "recheck_change")
        best = max(choices, key=rank)
        if limited:
            return decide(best, "recheck_camera")
        return decide(best, "recheck_change" if state["pending_change"] else "extend_coverage")
