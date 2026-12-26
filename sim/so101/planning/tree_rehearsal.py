"""Closed-loop Practice with a fixed printed target and independent scoring."""

from copy import copy

import numpy as np

from .bench import Bench, PROFILE as BENCH, Stopped, at_start, execute, model_for
from .filming import Rehearsal
from .tree_target import TreeTarget
from ..twin.profile import COUNT_LIMITS, PROFILE, model_angles_deg


class TreeRehearsal(Rehearsal):
    """An isolated MuJoCo world. No stored plans, motion transport or live inputs."""

    def __init__(self):
        self.target = TreeTarget()
        self.checker = Bench([])
        self.arm = at_start(model_for([]), BENCH["scenes"]["direct"]["start_deg"])
        self.goals = self.counts()
        self.step = 0
        self.scores = []
        self._checked = set()
        self.latest = self._sample()

    def _sample(self):
        jpeg, score = self.target.render(self.arm.model, self.arm.data)
        # Never attach mask extent, pose of the target or score to an observation.
        self.scores.append(score)
        return dict(id=PROFILE["arm_id"], capture=round(self.arm.data.time * 1000),
                    generation=f"tree-{self.step}", jpeg=jpeg, state="Holding",
                    simulation=True, motion_permitted=False,
                    measured_deg=np.degrees(self.arm.data.qpos).tolist(),
                    row=[self.counts(), self.goals.copy()],
                    bounds=(COUNT_LIMITS - np.array(self.goals)[:, None]).tolist())

    def _current(self, sample, cancelled):
        if cancelled():
            raise InterruptedError("Practice cancelled")
        if (sample is not self.latest or sample["simulation"] is not True
                or sample["motion_permitted"] is not False
                or sample["capture"] != round(self.arm.data.time * 1000)
                or sample["row"] != [self.counts(), self.goals]
                or sample["measured_deg"] != np.degrees(self.arm.data.qpos).tolist()):
            raise ValueError("Stale or inconsistent Practice observation")

    def _trial(self, delta, cancelled):
        if (len(delta) != 6 or any(type(d) is not int or abs(d) > 24 for d in delta)
                or delta[-1] or not any(delta) or sum(map(abs, delta)) > 32):
            raise ValueError("Expected a bounded, fixed-jaw framing option")
        goals = [g + d for g, d in zip(self.goals, delta, strict=True)]
        # Copy velocities, control state and the running clock as well as pose.
        trial = copy(self.arm)
        trial.data = copy(self.arm.data)
        route = [np.degrees(trial.data.qpos), model_angles_deg(trial.model, goals)]

        def monitor(model, data, phase):
            if cancelled():
                raise InterruptedError("Practice cancelled during sweep")
            if not self.target.gap_mm(model, data) > BENCH["clearance_mm"]:
                raise Stopped("target_plane")

        result = execute(trial, route, checker=self.checker, sample=monitor)
        if result["reason"] != "reached" or result["contacts"] or not result["steps"]:
            return None
        return trial, goals, result["steps"]

    def practice_sweeps(self, before, options, cancelled):
        self._checked.clear()
        self._current(before, cancelled)
        passed = []
        for option in options:
            trial = self._trial(option["delta"], cancelled)
            if trial is not None:
                evidence = dict(passed=True, capture_ms=before["capture"], steps=trial[2])
                passed.append(dict(option, practice_sweep=evidence))
        self._current(before, cancelled)
        self._checked = {tuple(opt["delta"]) for opt in passed}
        return passed

    def move(self, before, delta, cancelled):
        checked, self._checked = self._checked, set()
        self._current(before, cancelled)
        if tuple(delta) not in checked:
            raise ValueError("No matching simulated sweep for this observation")
        # Re-run the selected trajectory. A preflight must never become feedback.
        result = self._trial(delta, cancelled)
        if result is None:
            raise ValueError("Simulated path no longer clear")
        self._current(before, cancelled)
        self.arm, self.goals, _ = result
        self.step += 1
        self.latest = self._sample()
        return self.latest
