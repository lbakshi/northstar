"""Camera-only boundary. Image origin at top left, pixels right/down, time in ms."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Camera:
    vehicle_id: str
    camera_id: str
    calibration: str
    width: int
    height: int
    fx: float
    fy: float
    cx: float
    cy: float
    distortion: tuple = (0, 0, 0, 0, 0)

    def __post_init__(self):
        for name in (self.vehicle_id, self.camera_id, self.calibration):
            if type(name) is not str or not name.strip() or len(name) > 100:
                raise ValueError("Missing camera identity or calibration")
        if any(type(n) is not int or not 64 <= n <= 4096 for n in (self.width, self.height)):
            raise ValueError("Invalid image dimensions")
        if type(self.distortion) not in (list, tuple) or len(self.distortion) != 5:
            raise ValueError("Expected five distortion coefficients")
        values = (self.fx, self.fy, self.cx, self.cy, *self.distortion)
        if (any(type(n) not in (float, int) or not -100000 <= n <= 100000 for n in values)
                or min(self.fx, self.fy) <= 0 or not 0 <= self.cx < self.width
                or not 0 <= self.cy < self.height):
            raise ValueError("Invalid lens parameters")
        object.__setattr__(self, "distortion", tuple(self.distortion))


@dataclass(frozen=True)
class Exposure:
    camera: Camera
    at_ms: int
    time_source: str
    jpeg: bytes

    def __post_init__(self):
        if type(self.at_ms) is not int or not 0 <= self.at_ms < 2**53:
            raise ValueError("Invalid exposure timestamp")
        if self.time_source not in ("capture", "receipt", "synthetic"):
            raise ValueError("Unknown time source")
        if (type(self.jpeg) is not bytes or len(self.jpeg) > 8_000_000
                or not self.jpeg.startswith(b"\xff\xd8") or not self.jpeg.endswith(b"\xff\xd9")):
            raise ValueError("Expected a complete JPEG")
