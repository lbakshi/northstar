"""Compare ways to reframe the wrist view. No actuator or network access."""

import re

from adapters.hardware.so101_pulse import LEAD
from coordination.astra.framing import framing_options
from .astra_peer import same_scene


def framing_goal(goal):
    # Task text can narrow the action space, never confirm bench conditions.
    return bool(re.search(r"\b(?:camera|wrist view|field of view)\b", goal, re.I) and
                re.search(r"\b(?:aim|frame|center|fit|position|reposition|point|reframe)\b",
                          goal, re.I))


class CameraPlan:
    def __init__(self, *, attended):
        self.attended = attended
        self.visited = set()
        self.rejected = set()
        self.jaw = None
        self.previous = None
        self.tracking_limits = (2,) * 6

    def measured_start(self, arm, first):
        # Stable servo tracking error and drift between two measurements are
        # different. Never infer stationarity from a single off-target pose.
        self.tracking_limits = (2,) * 6
        if not self.attended or all(abs(m-g) <= 2 for m, g in zip(*first["row"][:2], strict=True)):
            return first
        arm.frame(after=first["capture"] + 100, timeout=.35)
        next_pair = arm.observe()
        same_scene(first, next_pair)
        if not 100 <= next_pair["capture"] - first["capture"] <= 350:
            raise ValueError("Missing stable paired observations")
        limits = tuple(LEAD.values())
        if any(abs(m-g) > limit for pair in (first, next_pair)
               for m, g, limit in zip(*pair["row"][:2], limits, strict=True)):
            raise ValueError("Framing start exceeds controller tracking limits")
        self.tracking_limits = limits
        return next_pair

    def options(self, sample, assess, cancelled, *, remaining, physical):
        goals = tuple(sample["row"][1])
        if self.jaw is None:
            self.jaw = goals[5]
        if goals[5] != self.jaw:
            raise ValueError("Jaw target changed during framing")
        self.visited.add(goals)
        options = framing_options(sample, assess=assess, cancelled=cancelled,
                                  tracking_limits=self.tracking_limits,
                                  visited=list(self.visited | self.rejected)) if remaining else []
        return dict(options=options, previous_prediction=self.previous,
                    replan_available=bool(physical and options and not self.rejected),
                    bench_sweep_confirmed=self.attended, clearance="unknown")

    def reconsider(self, sample, options):
        # Drop the whole first shortlist. Only a fresh exposure may be used
        # for a second pass. No failed hardware command can enter this path.
        if self.rejected or not options:
            raise ValueError("No further framing review available")
        self.rejected = {tuple(g + d for g, d in zip(sample["row"][1], opt["delta"], strict=True))
                         for opt in options}

    def moved(self, option):
        self.previous = option
        self.rejected.clear()


INSTRUCTIONS = (
    "Camera framing only. Keep jaws fixed and avoid all contact. Compare all framing.options "
    "before choosing. A complete environment map is unnecessary. Check the specific small "
    "sweep of the whole arm, gripper, camera and cables. The bench_sweep_confirmed flag "
    "means a human confirmed the empty arm's sweep for this session, not that the model "
    "measured clearance. Stop if fresh evidence conflicts, there is a hazard, or safety "
    "is uncertain. Never infer clearance from gaps in a map. "
    "Candidates passed a nominal self/table and mapped-obstacle screen only. image_shift_px "
    "predicts how a stationary feature near image center at 200 mm would shift on a "
    "160x120 image, positive right/down. Depth, calibration and direction are approximate. "
    "Prefer a small turn with little translation that brings the cropped part into view. "
    "For framing progress use move with one exact offered delta, never view. Compare actual "
    "framing against previous_prediction and earlier views. If a direction fails, try a "
    "different useful option. If the first shortlist lacks a useful angle and "
    "replan_available is true, request replan without motion for a fresh image and other "
    "angles. Never replan past a safety stop. Once framed, report done with visible evidence. "
    "If only partially visible, say what is cropped. Stop if no safe useful option remains.\n"
)
