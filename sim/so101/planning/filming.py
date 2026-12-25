"""Closed-loop wrist rehearsal. Astra receives pixels and feedback, never the fixture."""

import numpy as np

from .bench import Bench, Post, at_start, execute, model_for
from .wrist import WRIST, capture
from ..twin.profile import CENTER, COUNT_LIMITS, DIRECTION, PROFILE, TICKS, ZERO_DEG, model_angles_deg


class Rehearsal:
    def __init__(self, scene="wrist"):
        post = Post(*WRIST["layouts_xy_mm"][scene], WRIST["post_radius_mm"], WRIST["post_height_mm"])
        self.checker = Bench([post])
        self.arm = at_start(model_for([post]), WRIST["start_deg"])
        self.step = 0
        self.goals = self.counts()
        self.latest = self._sample()

    def counts(self):
        angles = np.degrees(self.arm.data.qpos)
        return np.rint(CENTER + (angles - ZERO_DEG) * DIRECTION * TICKS / 360).astype(int).tolist()

    def _sample(self):
        view = capture(self.arm.model, self.arm.data)
        return dict(id=PROFILE["arm_id"], capture=view.at_ms, generation=f"practice-{self.step}",
                    jpeg=view.jpeg, state="Holding", simulation=True, motion_permitted=False,
                    row=[self.counts(), self.goals], bounds=(COUNT_LIMITS - np.array(self.goals)[:,None]).tolist())

    def observe(self):
        return self.latest

    def move(self, before, delta, cancelled):
        if before is not self.latest or cancelled():
            raise InterruptedError("Stale or cancelled rehearsal")
        target = [x + d for x,d in zip(self.goals, delta, strict=True)]
        route = [np.degrees(self.arm.data.qpos), model_angles_deg(self.arm.model, target)]
        def check_cancel(*_):
            if cancelled():
                raise InterruptedError("Cancelled during rehearsal")

        result = execute(self.arm, route, checker=self.checker, sample=check_cancel)
        if result["reason"] != "reached" or result["contacts"]:
            raise ValueError("Rehearsal stopped: " + result["reason"])
        self.step += 1
        self.goals = target
        self.latest = self._sample()
        return self.latest
