"""Seeded virtual surfaces for visual exploration. Geometry stays in the simulator."""
from dataclasses import dataclass
import json
import math
from pathlib import Path

import cv2 as cv
import numpy as np

from interfaces.observations.camera import Camera


PROFILE = json.loads(Path(__file__).with_name("survey-v1.json").read_text())
LENS = Camera(**PROFILE["camera"])
TRAVEL = PROFILE["travel_steps_each_way"]
STEP = PROFILE["step_scene_units"]
LIMIT = TRAVEL * STEP
WIDTH, HEIGHT = LENS.width, LENS.height
_BACKGROUND = (7.0, 0.0, 0.0, 13.0, 10.0)
# Depth, center X/Y, width/height. Seed jitter changes each fresh scene.
_LAYOUT = (
    (3.35, -0.70, -0.35, 1.80, 1.55),
    (4.15, 1.30, 0.95, 1.85, 1.65),
    (4.85, -2.05, 1.20, 1.55, 1.50),
    (4.40, 2.65, -1.15, 1.55, 1.55),
    (5.45, 0.70, -2.30, 2.00, 1.40),
    (5.05, -3.10, -1.60, 1.50, 1.55),
)


@dataclass(frozen=True)
class _Surface:
    z: float
    x: float
    y: float
    width: float
    height: float
    image: np.ndarray


def _texture(width, height, rng, base):
    """Draw fixed, distinctive detail that remains attached to one surface."""
    image = np.full((height, width, 3), base, np.uint8)
    ink = (48, 67, 74)
    cv.rectangle(image, (4, 4), (width - 5, height - 5), ink, 3, cv.LINE_AA)
    # Uneven curves and short strokes have more unique corners than a grid.
    for _ in range(width * height // 1200):
        x = int(rng.integers(8, width - 8))
        y = int(rng.integers(8, height - 8))
        radius = int(rng.integers(3, 12))
        colour = tuple(int(v) for v in rng.integers(55, 220, 3))
        cv.circle(image, (x, y), radius, colour, int(rng.integers(1, 3)), cv.LINE_AA)
        if rng.random() < .55:
            dx, dy = (int(v) for v in rng.integers(-14, 15, 2))
            cv.line(image, (x, y), (x + dx, y + dy), ink, 1, cv.LINE_AA)
    for _ in range(12):
        vertices = rng.integers([12, 12], [width - 12, height - 12], (4, 2)).astype(np.int32)
        colour = tuple(int(v) for v in rng.integers(60, 185, 3))
        cv.polylines(image, [vertices], False, colour, 2, cv.LINE_AA)
    return image


class Scene:
    """A fresh still life observed through JPEGs at camera translation (x, y, 0)."""

    def __init__(self, seed: int):
        if type(seed) is not int or not 0 <= seed < 2**32:
            raise ValueError("Expected a nonnegative 32-bit scene seed")
        rng = np.random.default_rng(seed)
        surfaces = []
        # Reassign depths between positions for each seed. The observer sees
        # pixels alone and receives neither this ordering nor these coordinates.
        depths = np.array([item[0] for item in _LAYOUT])[rng.permutation(len(_LAYOUT))]
        for index, base in enumerate((_BACKGROUND, *_LAYOUT)):
            depth, x, y, width, height = base
            if index:
                depth = float(depths[index - 1])
                x += float(rng.uniform(-.22, .22))
                y += float(rng.uniform(-.20, .20))
                depth += float(rng.uniform(-.12, .12))
                width *= float(rng.uniform(.92, 1.08))
                height *= float(rng.uniform(.92, 1.08))
            texture_width, texture_height = (1100, 850) if index == 0 else (360, 310)
            base_colour = tuple(int(v) for v in rng.integers(145, 225, 3))
            image = _texture(texture_width, texture_height, rng, base_colour)
            surfaces.append(_Surface(depth, x, y, width, height, image))
        self._surfaces = tuple(sorted(surfaces, key=lambda item: -item.z))

    def jpeg(self, x: float, y: float) -> bytes:
        if (type(x) not in (int, float) or type(y) not in (int, float)
                or not math.isfinite(x) or not math.isfinite(y)
                or not -LIMIT <= x <= LIMIT or not -LIMIT <= y <= LIMIT):
            raise ValueError("Camera translation outside the virtual survey")
        frame = np.full((HEIGHT, WIDTH, 3), (24, 32, 39), np.uint8)
        for surface in self._surfaces:
            z, cx, cy, width, height = (surface.z, surface.x, surface.y,
                                         surface.width, surface.height)
            corners = np.float32([
                [cx - width / 2, cy - height / 2],
                [cx + width / 2, cy - height / 2],
                [cx + width / 2, cy + height / 2],
                [cx - width / 2, cy + height / 2],
            ])
            target = np.empty((4, 2), np.float32)
            target[:, 0] = LENS.cx + LENS.fx * (corners[:, 0] - x) / z
            target[:, 1] = LENS.cy + LENS.fy * (corners[:, 1] - y) / z
            source_height, source_width = surface.image.shape[:2]
            origin = np.float32([[0, 0], [source_width - 1, 0],
                                 [source_width - 1, source_height - 1], [0, source_height - 1]])
            matrix = cv.getPerspectiveTransform(origin, target)
            tile = cv.warpPerspective(surface.image, matrix, (WIDTH, HEIGHT))
            mask = cv.warpPerspective(np.full((source_height, source_width), 255, np.uint8),
                                      matrix, (WIDTH, HEIGHT), flags=cv.INTER_NEAREST)
            frame[mask > 0] = tile[mask > 0]
        encoded, data = cv.imencode(".jpg", frame, [cv.IMWRITE_JPEG_QUALITY, 92])
        if not encoded:
            raise RuntimeError("Could not encode synthetic camera frame")
        return data.tobytes()

    def distance(self, points):
        """Evaluator only. Distance to the nearest finite rectangle in scene units."""
        xyz = np.asarray(points, dtype=float)
        if xyz.ndim != 2 or xyz.shape[1] != 3 or not np.isfinite(xyz).all():
            raise ValueError("Expected finite Nx3 points")
        if len(xyz) == 0:
            return np.empty(0, float)
        distances = []
        for surface in self._surfaces:
            dx = np.maximum(np.abs(xyz[:, 0] - surface.x) - surface.width / 2, 0)
            dy = np.maximum(np.abs(xyz[:, 1] - surface.y) - surface.height / 2, 0)
            dz = xyz[:, 2] - surface.z
            distances.append(np.sqrt(dx * dx + dy * dy + dz * dz))
        return np.min(distances, axis=0)
