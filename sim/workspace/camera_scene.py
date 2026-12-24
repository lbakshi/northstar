"""Deterministic tabletop still life rendered through a moving virtual camera.

Only JPEG pixels leave this module. Geometry supplies the renderer, never the
camera map. Camera X is right, Y is down, Z is forward in relative scene units.
"""
import math

import cv2
import numpy as np


WIDTH, HEIGHT, FOCAL = 800, 600, 650
CENTER = (WIDTH / 2, HEIGHT / 2)


def _panel(width, height, colour, seed, title):
    image = np.full((height, width, 3), colour, np.uint8)
    rng = np.random.default_rng(seed)
    # Textile crosshatching, tiny stars and stitched marks give matching
    # points at several scales while still looking like handmade decoration.
    for yy in range(13, height, 22):
        cv2.line(image, (0, yy), (width, yy), (218, 212, 187), 1, cv2.LINE_AA)
    for xx in range(13, width, 22):
        cv2.line(image, (xx, 0), (xx, height), (218, 212, 187), 1, cv2.LINE_AA)
    for i in range(max(90, width * height // 550)):
        px = int(rng.integers(8, width - 8))
        py = int(rng.integers(8, height - 8))
        colour = tuple(int(v) for v in rng.integers(65, 160, 3))
        cv2.circle(image, (px, py), int(rng.integers(2, 5)), colour, 1, cv2.LINE_AA)
        if i % 7 == 0:
            cv2.line(image, (px - 5, py), (px + 5, py), colour, 1, cv2.LINE_AA)
            cv2.line(image, (px, py - 5), (px, py + 5), colour, 1, cv2.LINE_AA)
    cv2.rectangle(image, (6, 6), (width - 7, height - 7), (58, 72, 75), 3, cv2.LINE_AA)
    cv2.putText(image, title, (24, height - 25), cv2.FONT_HERSHEY_SIMPLEX,
                .85, (42, 56, 56), 2, cv2.LINE_AA)
    return image


def _texture(kind, seed):
    texture = _panel(520, 420, (216, 226, 226), seed, kind.upper())
    if kind == "tree":
        cv2.fillConvexPoly(texture, np.array([[250, 48], [98, 306], [418, 306]]), (66, 115, 62), cv2.LINE_AA)
        cv2.rectangle(texture, (230, 300), (272, 357), (90, 135, 174), -1)
        cv2.fillConvexPoly(texture, np.array([[250, 26], [263, 50], [288, 52], [268, 67], [276, 93], [250, 76], [224, 93], [232, 67], [212, 52], [238, 50]]), (65, 206, 245), cv2.LINE_AA)
        for x, y in [(223, 118), (277, 149), (169, 240), (324, 225), (248, 272), (380, 284)]:
            cv2.circle(texture, (x, y), 15, (65, 82, 193), -1, cv2.LINE_AA)
            cv2.circle(texture, (x - 5, y - 5), 5, (215, 233, 250), -1, cv2.LINE_AA)
    elif kind == "plate":
        cv2.ellipse(texture, (260, 210), (196, 134), 0, 0, 360, (217, 241, 249), -1, cv2.LINE_AA)
        cv2.ellipse(texture, (260, 210), (161, 103), 0, 0, 360, (118, 158, 187), 5, cv2.LINE_AA)
        for cx, cy in [(177, 190), (285, 160), (339, 238), (233, 265)]:
            cv2.circle(texture, (cx, cy), 41, (91, 157, 216), -1, cv2.LINE_AA)
            for dx, dy in [(-12, -10), (14, -2), (-4, 13)]:
                cv2.circle(texture, (cx + dx, cy + dy), 5, (65, 87, 111), -1, cv2.LINE_AA)
    elif kind == "gift":
        cv2.rectangle(texture, (108, 89), (413, 335), (118, 78, 173), -1, cv2.LINE_AA)
        cv2.rectangle(texture, (245, 89), (282, 335), (78, 191, 230), -1, cv2.LINE_AA)
        cv2.rectangle(texture, (108, 192), (413, 224), (78, 191, 230), -1, cv2.LINE_AA)
        cv2.ellipse(texture, (211, 96), (51, 27), 24, 0, 360, (78, 191, 230), 10, cv2.LINE_AA)
        cv2.ellipse(texture, (315, 96), (51, 27), -24, 0, 360, (78, 191, 230), 10, cv2.LINE_AA)
    elif kind == "bauble":
        cv2.circle(texture, (260, 195), 141, (86, 85, 193), -1, cv2.LINE_AA)
        cv2.circle(texture, (216, 149), 41, (191, 201, 245), -1, cv2.LINE_AA)
        cv2.rectangle(texture, (230, 39), (290, 67), (70, 172, 195), -1)
        cv2.circle(texture, (260, 28), 18, (70, 172, 195), 4, cv2.LINE_AA)
    return texture


# Near objects are deliberately distributed across the view. The backcloth
# remains visible between them, and each pictured surface has its own depth.
SURFACES = (
    (7.0, 0.0, 0.0, 10.0, 7.6, "cloth", 1),
    (5.8, -1.75, -0.9, 2.2, 2.0, "gift", 2),
    (4.75, 1.45, -1.15, 1.8, 1.7, "bauble", 3),
    (3.85, -1.25, .82, 1.8, 1.8, "tree", 4),
    (3.1, 1.25, .75, 1.45, 1.25, "plate", 5),
)
TEXTURES = {name: _texture(name, seed) for _, _, _, _, _, name, seed in SURFACES}


def _project(point, x, yaw_deg, focal):
    px, py, pz = point
    yaw = math.radians(yaw_deg)
    dx = px - x
    right = math.cos(yaw) * dx - math.sin(yaw) * pz
    forward = math.sin(yaw) * dx + math.cos(yaw) * pz
    if forward <= 0:
        raise ValueError("Surface behind virtual camera")
    return [CENTER[0] + focal * right / forward, CENTER[1] + focal * py / forward]


def jpeg(x, *, yaw_deg=0, focal=FOCAL, plate_shift=0):
    """Return an image of the same world from a visual-only virtual camera."""
    if not (math.isfinite(x) and math.isfinite(yaw_deg) and math.isfinite(focal) and focal > 0):
        raise ValueError("Finite camera position, angle and positive focal length required")
    image = np.full((HEIGHT, WIDTH, 3), (26, 38, 43), np.uint8)
    for depth, cx, cy, ww, hh, name, _ in SURFACES:
        if name == "plate":
            cx += plate_shift
        texture = TEXTURES[name]
        corners = [[cx - ww/2, cy - hh/2, depth], [cx + ww/2, cy - hh/2, depth],
                   [cx + ww/2, cy + hh/2, depth], [cx - ww/2, cy + hh/2, depth]]
        destination = np.float32([_project(p, x, yaw_deg, focal) for p in corners])
        th, tw = texture.shape[:2]
        source = np.float32([[0, 0], [tw - 1, 0], [tw - 1, th - 1], [0, th - 1]])
        transform = cv2.getPerspectiveTransform(source, destination)
        warped = cv2.warpPerspective(texture, transform, (WIDTH, HEIGHT), flags=cv2.INTER_LINEAR)
        mask = cv2.warpPerspective(np.full((th, tw), 255, np.uint8), transform,
                                   (WIDTH, HEIGHT), flags=cv2.INTER_NEAREST)
        image[mask > 0] = warped[mask > 0]
    encoded, buffer = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not encoded:
        raise RuntimeError("Synthetic camera encoding failed")
    return buffer.tobytes()
