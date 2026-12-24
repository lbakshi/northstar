"""Optional live display of a verified SO-101 route, isolated from its physics."""

import copy
from io import BytesIO
import sys
import time

import mujoco as mj
import mujoco.viewer
import numpy as np
from PIL import Image


class LiveView:
    """Sample an actual rollout without giving the viewer its model or data."""

    def __init__(self, title: str):
        self.title = title
        self._viewer = None
        self._model = None
        self._data = None
        self._closed = False
        self._start_sim = 0.0
        self._start_wall = 0.0
        self._last_frame = float("-inf")
        self._image = None
        self._caption = ""

    def wrist(self, frame):
        """Keep the last actual decision frame in view, labeled with its capture time."""
        if self._closed:
            return
        try:
            with Image.open(BytesIO(frame.jpeg)) as image:
                self._image = np.asarray(image.convert("RGB").resize((240, 180)))
        except (OSError, ValueError):
            return
        self._caption = f"\nWrist observation at {frame.at_ms / 1000:.3f} s"
        if self._viewer is not None:
            self._last_frame = float("-inf")

    def __enter__(self):
        return self.sample

    def __exit__(self, exc_type, exc_value, traceback):
        viewer = self._viewer
        if viewer is not None:
            try:
                if viewer.is_running():
                    time.sleep(1.0)
            except Exception:
                pass
            try:
                viewer.close()
            except Exception:
                pass
        self._viewer = None
        self._closed = True

    def sample(self, model, data, phase):
        if self._closed:
            return
        try:
            if self._viewer is None:
                if phase != "start":
                    return
                self._model = copy.copy(model)
                self._data = mj.MjData(self._model)
                self._viewer = mj.viewer.launch_passive(
                    self._model, self._data, show_left_ui=False, show_right_ui=False)
                with self._viewer.lock():
                    camera = self._viewer.cam
                    camera.lookat[:] = (0.18, 0.0, 0.16)
                    camera.distance = 0.75
                    camera.azimuth = 125
                    camera.elevation = -28
                self._start_sim = data.time
                self._start_wall = time.monotonic()
            if not self._viewer.is_running():
                self._closed = True
                return
            if phase not in ("start", "endpoint") and data.time - self._last_frame < 1 / 30:
                return
            remaining = self._start_wall + data.time - self._start_sim - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)
            elif remaining < -.1:
                # Image processing can pause simulation time at a waypoint.
                self._start_wall -= remaining
            with self._viewer.lock():
                self._data.qpos[:] = data.qpos
                self._data.qvel[:] = data.qvel
                self._data.ctrl[:] = data.ctrl
                self._data.time = data.time
                mj.mj_forward(self._model, self._data)
            if self._image is not None:
                self._viewer.set_images((mj.MjrRect(12, 12, 240, 180), self._image))
                self._image = None
            self._viewer.set_texts((mj.mjtFont.mjFONT_NORMAL,
                                    mj.mjtGridPos.mjGRID_TOPLEFT,
                                    self.title + self._caption, f"{phase}  {data.time:.2f} s"))
            self._viewer.sync()
            self._last_frame = data.time
        except Exception as error:
            # The display is optional; a viewer failure cannot change the route result.
            print(f"MuJoCo viewer unavailable. {error}", file=sys.stderr)
            self._closed = True
