"""Offline slow-motion wrist POV from measured simulation poses."""
from io import BytesIO

import mujoco as mj
from PIL import Image

from .wrist import capture


class WristReplay:
    """Keep decision images intact and render intermediate poses only after execution."""

    def __init__(self):
        self.decisions = {}
        self.poses = {}
        self.model = None

    def observe(self, frame):
        self.decisions[frame.at_ms] = frame.jpeg

    def sample(self, model, data, phase):
        ms = round(data.time * 1000)
        if ms % 40 == 0 or phase == "endpoint":
            self.model = model
            self.poses[ms] = data.qpos.copy()

    def save(self, path):
        data = mj.MjData(self.model) if self.poses else None
        times = sorted(self.poses.keys() | self.decisions.keys())
        frames, durations = [], []
        for i, ms in enumerate(times):
            if ms in self.decisions:
                jpeg = self.decisions[ms]
            else:
                data.time = ms / 1000
                data.qpos[:] = self.poses[ms]
                mj.mj_forward(self.model, data)
                jpeg = capture(self.model, data).jpeg
            with Image.open(BytesIO(jpeg)) as image:
                frames.append(image.quantize(colors=128))
            # Half speed with a short hold on each observation and the final pose.
            delay = max(20, 2 * (times[i+1] - ms)) if i+1 < len(times) else 800
            durations.append(delay + (500 if ms in self.decisions else 0))
        frames[0].save(path, format="GIF", save_all=True, append_images=frames[1:],
                       duration=durations, loop=0, optimize=False)
