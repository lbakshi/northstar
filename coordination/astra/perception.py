"""Choose a synthetic observation, never a motion. No access to the simulated scene."""
from dataclasses import dataclass
import math

from interfaces.observations.workspace import identifier, number, point
from .workspace import MIN_QUALITY, Workspace


@dataclass(frozen=True)
class View:
    """Downward pinhole camera in the workspace frame. Image axes right and down."""
    name: str
    camera_mm: tuple
    yaw_deg: float
    size_px: tuple
    focal_px: float

    def __post_init__(self):
        identifier(self.name)
        point(self.camera_mm)
        number(self.yaw_deg, 360)
        if (self.camera_mm[2] <= 0 or number(self.focal_px) <= 0 or len(self.size_px) != 2
                or any(number(n) <= 0 for n in self.size_px)):
            raise ValueError("Invalid virtual camera")

    def sample(self, xyz):
        """Predict a camera-space sample from a table point, or None outside the image."""
        dx, dy, dz = (p-c for p, c in zip(xyz, self.camera_mm, strict=True))
        angle = math.radians(self.yaw_deg)
        c, s = math.cos(angle), math.sin(angle)
        u, v, depth = c*dx+s*dy, s*dx-c*dy, -dz
        w, h = self.size_px
        if depth <= 0 or abs(u)*self.focal_px >= w*depth/2 or abs(v)*self.focal_px >= h*depth/2:
            return None
        return [u, v, depth]

    def footprint(self):
        x, y, z = self.camera_mm
        angle = math.radians(self.yaw_deg)
        c, s = math.cos(angle), math.sin(angle)
        k = z / (2*self.focal_px)
        w, h = self.size_px
        return [(x+k*(u*c+v*s), y+k*(u*s-v*c))
                for u, v in [(-w, -h), (w, -h), (w, h), (-w, h)]]


@dataclass(frozen=True)
class Decision:
    reason: str
    view: View | None


def next_view(world: Workspace, target, at_ms, candidates):
    """Rank unused views by predicted evidence. A fresh pair ends this observation task."""
    scene = world.snapshot(at_ms)
    obj = next((o for o in scene["objects"] if o["id"] == target), None)
    choices = []
    if obj is None:
        # An incomplete track has no inferred second end. Survey the known table instead.
        reason = "incomplete"
        left, near, right, far = scene["table_mm"]
        points = [(x, y, 0) for x in (left, (left+right)/2, right)
                  for y in (near, (near+far)/2, far)]
        for view in candidates:
            coverage = sum(view.sample(p) is not None for p in points)
            if coverage:
                choices.append(((coverage,), view))
    else:
        if obj["status"] == "observed" and obj["confidence"] >= MIN_QUALITY:
            return Decision("observed", None)
        reason = "weak" if obj["status"] == "observed" else obj["status"]
        missing = [i for i, t in enumerate(obj["seen_ms"]) if t != at_ms] or [0, 1]
        for view in candidates:
            samples = [view.sample(obj[k]) for k in ("a_mm", "b_mm")]
            gain = sum(samples[i] is not None for i in missing)
            if gain:
                # Prefer reacquiring both ends together, then finer predicted detail.
                visible = [s for s in samples if s is not None]
                pixels_per_mm = view.focal_px / max(s[2] for s in visible)
                choices.append(((gain, len(visible), pixels_per_mm), view))
    best = max(choices, key=lambda pair: pair[0])[1] if choices else None
    return Decision(reason, best)
