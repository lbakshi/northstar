"""Compare how much of a subject is visible, without guessing its hidden extent.

Use only within one framing task. The projection is in image pixels. It is
neither a depth measurement nor a pose to which the controller can return.
"""

from dataclasses import dataclass
from io import BytesIO

import numpy as np
from PIL import Image, ImageDraw

from .framing_match import register


WIDTH, HEIGHT = 320, 240


@dataclass(eq=False)
class _View:
    capture: int
    pose: tuple
    cropped: tuple
    gray: np.ndarray
    mask: np.ndarray


def _view(sample, evidence):
    outline = evidence["outline"]
    if not outline or evidence["target"] == "unknown":
        return None
    polygon = np.asarray(outline).reshape(-1, 2)
    # A contour disconnected from a reported crop cannot explain a gain there.
    margins = [*polygon.min(0), *(1000 - polygon.max(0))]
    for edge, margin in zip(("left", "top", "right", "bottom"), margins):
        if edge in evidence["cropped"] and margin > 25:
            return None
    pixels = np.rint(polygon * [WIDTH-1, HEIGHT-1] / 1000).astype(int)
    region = Image.new("L", (WIDTH, HEIGHT))
    ImageDraw.Draw(region).polygon(pixels.flatten().tolist(), fill=1)
    mask = np.asarray(region, dtype=bool)
    if mask.sum() < 800:
        return None
    with Image.open(BytesIO(sample["jpeg"])) as image:
        if image.format != "JPEG" or image.width * image.height > 2_000_000:
            return None
        gray = np.asarray(image.convert("L").resize((WIDTH, HEIGHT)))
    return _View(sample["capture"], tuple(sample["row"][0]), tuple(evidence["cropped"]),
                 gray, mask)


def _crossing(source, destination, linear, offset):
    """Count subject pixels cut off by the other frame, in source units."""
    y, x = np.nonzero(source.mask)
    u, v = np.rint(linear @ np.array([x, y]) + offset[:, None]).astype(int)
    inside = (u >= 0) & (u < WIDTH) & (v >= 0) & (v < HEIGHT)
    # Reject little overlap or incompatible silhouettes. Missing interior
    # pixels can be occlusion or segmentation noise, never a framing gain.
    if inside.mean() < .5 or destination.mask[v[inside], u[inside]].mean() < .82:
        return None
    for side, outside in (("left", u < 0), ("right", u >= WIDTH),
                          ("top", v < 0), ("bottom", v >= HEIGHT)):
        if side not in destination.cropped and outside.mean() > .02:
            return None
    return int((~inside).sum())


def _compare(before, after, cancelled):
    if (before is None or after is None or not 0 < after.capture - before.capture <= 300_000
            or before.pose == after.pose):
        return None
    match = register(before.gray, after.gray, before.mask, after.mask, cancelled)
    if match is None:
        return None
    matrix, count = match
    linear, offset = matrix[:, :2], matrix[:, 2]
    inverse = np.linalg.inv(linear)
    lost = _crossing(before, after, linear, offset)
    gained = _crossing(after, before, inverse, -inverse @ offset)
    if lost is None or gained is None:
        return None
    # Compare both strips at the earlier image scale. Enlarging an object
    # inside the common field of view contributes nothing by itself.
    net = (gained / np.linalg.det(linear) - lost) / before.mask.sum()
    change = "better" if net >= .04 else "worse" if net <= -.04 else "similar"
    return dict(trend=change, matches=count, relative_change_pct=round(float(net * 100), 1))


class FramingHistory:
    """Keep two observations in RAM. Never chain transforms or save targets."""

    def __init__(self):
        self.last = self.best = None

    def observe(self, sample, evidence, *, moved, cancelled):
        if cancelled():
            raise InterruptedError("Framing comparison cancelled")
        current = _view(sample, evidence)
        previous = self.last
        change = against_best = None
        if (moved and current and previous and current.pose != previous.pose
                and current.capture > previous.capture and evidence["target"] == "partial"):
            change = _compare(previous, current, cancelled)
            # A rebound from a poor view need not beat the best earlier view.
            against_best = (change if self.best is previous
                            else _compare(self.best, current, cancelled))
        if cancelled():
            raise InterruptedError("Framing comparison cancelled")
        if current is not None and (self.best is None or evidence["target"] == "full"
                                    or (against_best and against_best["trend"] == "better")):
            self.best = current
        self.last = current
        return dict(change or {"trend": "unknown"},
                    best_capture_ms=self.best.capture if self.best else None,
                    best_cropped=list(self.best.cropped) if self.best else [],
                    vs_best=("reference" if self.best is current and current is not None
                             else against_best["trend"] if against_best else "unknown"))
