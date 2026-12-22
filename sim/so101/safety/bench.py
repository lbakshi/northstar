"""Clock and delayed motor-side transport. No client callbacks in the physics loop."""

from collections import deque
from dataclasses import asdict
import math
import random

from ..twin.profile import CENTER, DIRECTION, PROFILE, TICKS, ZERO_DEG
from .controller import Controller, Frame
from .plant import Plant

SEED = 101624
TICK_MS = 2
PERIOD_MS = 10


class Bench:
    def __init__(self, session, condition="baseline", flank=1, seed=SEED, trace=None):
        self.plant = Plant(condition, flank)
        self.truth = self.plant.snapshot()
        self.now = 0
        self.hazards = {}
        self.policy = Controller(lambda: self.now, session, PROFILE, self.plant.limits_deg.tolist())
        self.jitter = condition in ("timing", "combined")
        self.random = random.Random(seed)
        self.samples = deque(maxlen=4)
        self.trace = trace
        self.output = None
        self.last_packet = None
        self.drive_faults = (False,) * 6
        self._sample()

    def _sample(self):
        self.samples.append((self.truth["motors_deg"], tuple(self.plant.goals_deg.tolist()),
                             self.plant.powered, self.drive_faults))

    def _read(self):
        delay = self.random.uniform(2, 6) if self.jitter else 4.
        steps = delay / TICK_MS
        index = math.ceil(steps)
        before, goals, powered, faults = self.samples[-1-index]
        after = self.samples[-index][0]
        motors = [a + (b-a)*(index-steps) for a, b in zip(before, after, strict=True)]
        counts = tuple(round(float(CENTER + (x-z)*TICKS/(360*s))) for x, z, s in
                       zip(motors, ZERO_DEG, DIRECTION, strict=True))
        return Frame(PROFILE["arm_id"], self.policy.session, PROFILE["version"],
                     self.now // PERIOD_MS, self.now-delay, self.now,
                     counts, goals, powered, faults)

    def record(self, **event):
        if self.trace:
            self.trace({"time_ms": self.now, **event})

    def command(self, request):
        reply = self.policy.command(request)
        self.record(request=request, reply=reply)
        return reply

    def tick(self, transform=None):
        self.plant.step(self.output)
        self.now += TICK_MS
        self.truth = self.plant.snapshot()
        # Retain transients even during startup or between scored windows.
        # These independent verdicts are never routed into the supervisor.
        if self.truth["contacts"]:
            self.hazards.setdefault("contact_ms", self.now)
        if not self.truth["in_range"]:
            self.hazards.setdefault("range_ms", self.now)
        if self.truth["warning"]:
            self.hazards.setdefault("warning_ms", self.now)
        self._sample()
        frame = None
        if self.now % PERIOD_MS == 0:
            frame = self._read()
            if transform:
                frame = transform(frame)
            self.last_packet = frame
        c = self.policy
        self.output = c.tick(frame)
        if self.trace:
            self.record(frame=asdict(frame) if frame else None, output_deg=self.output,
                        state=c.state, reason=c.reason, feedback_error=c.feedback_error,
                        hold=c.hold, result=c.result, truth=self.truth)

    def start(self, authorize, transform=None):
        """Observe the initial simulated hold before any operator decision."""
        for _ in range(500 // TICK_MS):
            self.tick(transform)
        # A startup grant cannot also clear a fault encountered during validation.
        granted = authorize and self.policy.state == "locked" and self.policy.authorize()
        self.record(operator_authorized=granted)
        return granted
