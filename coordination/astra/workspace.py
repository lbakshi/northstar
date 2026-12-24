"""Astra's observation-only 3D map. No simulator, control or device dependencies."""
from copy import deepcopy
from dataclasses import dataclass
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile

from interfaces.observations.workspace import (
    FRAME, Point, decode, dot, fields, identifier, number, point, timestamp,
)


STALE_MS = 2000
MIN_QUALITY = 0.6
EDGE_MARGIN_MM = 10
SLIP_MM = 6
LIFT_MM = 10


@dataclass(frozen=True)
class Sighting:
    xyz: Point
    ms: int
    quality: float
    vehicle_id: str


@dataclass(frozen=True)
class Track:
    kind: str
    radius: float
    a: Sighting | None
    b: Sighting | None

    def measure(self, key, now):
        if not self.a or not self.b:
            return None
        age = now - min(self.a.ms, self.b.ms)
        quality = min(end.quality * 2 ** (-(now-end.ms) / STALE_MS)
                      for end in (self.a, self.b))
        status = "stale" if age >= STALE_MS else "remembered" if age else "observed"
        return dict(id=key, kind=self.kind, radius_mm=self.radius, a_mm=self.a.xyz,
                    b_mm=self.b.xyz, age_ms=age, confidence=quality, status=status,
                    seen_ms=[self.a.ms, self.b.ms], sources=[self.a.vehicle_id, self.b.vehicle_id])


def _difference(a, b):
    return tuple(x-y for x, y in zip(a, b))


def _center(obj):
    return tuple((x+y)/2 for x, y in zip(obj["a_mm"], obj["b_mm"]))


def _distance_to_segment(p, a, b):
    line = _difference(b, a)
    length2 = dot(line, line)
    u = max(0, min(1, dot(_difference(p, a), line)/length2)) if length2 else 0
    return math.dist(p, [x+u*d for x, d in zip(a, line)])


def _grip(request, visible, anchor, now):
    """Require fresh paired visual evidence of a lift. No inference from jaw load."""
    if request is None:
        return "unknown", None
    if not request["closed"]:
        return "released", None
    pair = request["gripper_id"], request["target_id"]
    jaw, target = (visible.get(key) for key in pair)
    if (not jaw or not target or jaw["kind"] != "gripper" or target["kind"] == "gripper"
            or min(jaw["confidence"], target["confidence"]) < MIN_QUALITY):
        return "unknown", None
    center = _center(jaw)
    relative = tuple(_difference(target[k], center) for k in ("a_mm", "b_mm"))
    close = (_distance_to_segment(center, target["a_mm"], target["b_mm"])
             <= jaw["radius_mm"] + target["radius_mm"])
    if not anchor or anchor[0] != pair or now-anchor[1] >= STALE_MS:
        if not close:
            return "unknown", None
        return "candidate", (pair, now, relative, center[2])
    _, _, start, z = anchor
    if not close or any(math.dist(a, b) > SLIP_MM for a, b in zip(start, relative)):
        return "slip", None
    bottom = min(target["a_mm"][2], target["b_mm"][2]) - target["radius_mm"]
    rise = center[2] - z
    lifted = (rise >= LIFT_MM and bottom > 0
              and min(rise + b[2]-a[2] for a, b in zip(start, relative)) >= LIFT_MM)
    return ("held" if lifted else "candidate"), (pair, now, start, z)


def _box(points, radius, padding=0):
    return tuple((min(axis)-radius-pad, max(axis)+radius+pad)
                 for axis, pad in zip(zip(*points), (padding, padding, 0)))


def _margin(table, box):
    x, y, _ = box
    return min(x[0]-table[0], y[0]-table[1], table[2]-x[1], table[3]-y[1])


def _sweep(obj, delta, yaw, pivot):
    """Bound every chord plus its maximum arc deviation for a linear move with yaw."""
    ends = obj["a_mm"], obj["b_mm"]
    count = max(1, math.ceil(abs(yaw)/10))
    angle = math.radians(yaw)
    distance = max(math.dist(p[:2], pivot[:2]) for p in ends)
    pad = distance * (1 - math.cos(angle/(2*count)))
    previous = ends
    for i in range(1, count+1):
        t = i/count
        c, s = math.cos(angle*t), math.sin(angle*t)
        current = []
        for p in ends:
            x, y, _ = _difference(p, pivot)
            current.append((pivot[0]+c*x-s*y+t*delta[0], pivot[1]+s*x+c*y+t*delta[1],
                            p[2]+t*delta[2]))
        yield _box([*previous, *current], obj["radius_mm"], pad)
        previous = current


class Workspace:
    """One tabletop and one strictly ordered simulation timeline shared by all views."""

    def __init__(self, workspace_id, table_mm):
        self.workspace_id = identifier(workspace_id)
        if type(table_mm) not in (list, tuple) or len(table_mm) != 4:
            raise ValueError("Expected table bounds in mm")
        self.table_mm = tuple(number(x) for x in table_mm)
        x, y, right, far = self.table_mm
        if x >= right or y >= far:
            raise ValueError("Invalid table bounds")
        self._tracks = {}
        self._frames = []
        self._anchor = None
        self._grip = "unknown"
        self._last = -1

    def observe(self, frame):
        """Reject an entire invalid frame without advancing the clock or partially updating."""
        observations = decode(frame, self.workspace_id)
        now = frame["captured_ms"]
        if now <= self._last:
            raise ValueError("Out-of-order simulation timestamp")
        tracks = self._tracks.copy()
        visible = {}
        for key, obj in observations.items():
            old = tracks.get(key, Track(obj.kind, obj.radius_mm, None, None))
            if (obj.kind, obj.radius_mm) != (old.kind, old.radius):
                raise ValueError("Object identity changed geometry")

            def update(xyz, prior):
                return prior if xyz is None else Sighting(xyz, now, obj.confidence, frame["vehicle_id"])

            tracks[key] = Track(old.kind, old.radius, update(obj.a_mm, old.a), update(obj.b_mm, old.b))
            if obj.a_mm is not None and obj.b_mm is not None:
                visible[key] = tracks[key].measure(key, now)
        grip, anchor = _grip(frame["grasp"], visible, self._anchor, now)
        self._frames.append(deepcopy(frame))
        self._tracks, self._last = tracks, now
        self._grip, self._anchor = grip, anchor

    def snapshot(self, at_ms):
        now = timestamp(at_ms)
        if now < self._last:
            raise ValueError("Cannot query before the latest observation")
        objects, incomplete = [], []
        for key, track in sorted(self._tracks.items()):
            obj = track.measure(key, now)
            if obj is None:
                incomplete.append(key)
                continue
            bounds = _box([obj["a_mm"], obj["b_mm"]], track.radius)
            obj["edge_mm"] = _margin(self.table_mm, bounds)
            objects.append(obj)
        return dict(simulation=True, motion_permitted=False, workspace_id=self.workspace_id,
                    frame=FRAME, at_ms=now, table_mm=self.table_mm, objects=objects,
                    incomplete=incomplete, grip=self._grip if now == self._last else "unknown")

    def preview(self, key, at_ms, delta_mm, *, yaw_deg=0, pivot_mm=None):
        """Advisory geometric warnings only. A blank list cannot establish clearance."""
        delta = point(delta_mm)
        yaw = number(yaw_deg, 360)
        scene = self.snapshot(at_ms)
        objects = {obj["id"]: obj for obj in scene["objects"]}
        issues = [f"Missing endpoint · {name}" for name in scene["incomplete"]]
        result = dict(simulation=True, motion_permitted=False, checks=issues, edge_mm=None)
        obj = objects.get(key)
        if not obj:
            issues.append(f"Reobserve · {key}")
            return result
        if obj["status"] != "observed" or obj["confidence"] < MIN_QUALITY:
            issues.append(f"Reobserve · {key}")
        pivot = _center(obj) if pivot_mm is None else point(pivot_mm)
        sweep = list(_sweep(obj, delta, yaw, pivot))
        margin = min(_margin(self.table_mm, box) for box in sweep)
        result["edge_mm"] = margin
        if margin <= EDGE_MARGIN_MM:
            issues.append(f"Table edge · {margin:.1f} mm")
        if min(box[2][0] for box in sweep) < 0:
            issues.append("Below tabletop")
        for name, other in objects.items():
            if key == name:
                continue
            bounds = _box([other["a_mm"], other["b_mm"]], other["radius_mm"])
            if any(all(lo <= b and a <= hi for (lo, hi), (a, b) in zip(box, bounds))
                   for box in sweep):
                issues.append(f"Possible overlap · {name}")
        return result

    def save(self, path):
        """Atomically replace a local, replayable evidence file for short simulations."""
        path = Path(path)
        data = dict(version=1, workspace_id=self.workspace_id, table_mm=self.table_mm,
                    simulation=True, frames=self._frames)
        with NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            try:
                json.dump(data, stream, allow_nan=False)
                stream.close()
                temp.replace(path)
            finally:
                temp.unlink(missing_ok=True)

    @classmethod
    def load(cls, path, workspace_id):
        data = json.loads(Path(path).read_text())
        fields(data, "version", "workspace_id", "table_mm", "simulation", "frames")
        if (data["simulation"] is not True or type(data["version"]) is not int
                or data["version"] != 1 or data["workspace_id"] != workspace_id
                or type(data["frames"]) is not list):
            raise ValueError("Wrong workspace or unsupported simulation snapshot")
        scene = cls(workspace_id, data["table_mm"])
        for frame in data["frames"]:
            scene.observe(frame)
        return scene
