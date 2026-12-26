"""Compare ways to reframe the wrist view. No actuator or network access."""

import re

from adapters.hardware.so101_pulse import LEAD
from coordination.astra.camera_recovery import CameraRecovery
from coordination.astra.framing import framing_options
from .astra_peer import same_scene


def framing_goal(goal):
    # Task text can narrow the action space, never confirm bench conditions.
    return bool(re.search(r"\b(?:camera|wrist view|field of view)\b", goal, re.I) and
                re.search(r"\b(?:aim|frame|center|fit|position|reposition|point|reframe)\b",
                          goal, re.I))


class CameraPlan:
    def __init__(self, *, attended, watch_strand=False):
        self.attended = attended
        self.visited = set()
        self.rejected = set()
        self.jaw = None
        self.discouraged = []
        self.tracking_limits = (2,) * 6
        self.recovery = CameraRecovery(watch_strand=watch_strand)
        self.geometry = None
        self.reset_comparison()

    def reset_comparison(self):
        from .framing_coverage import FramingHistory
        self.history = FramingHistory()
        self.after_move = False
        self.change = self.pending_crop = None
        self.previous = None
        self.discouraged.clear()

    def directional_check(self, sample, delta, report):
        evidence = self.recovery.evidence
        if report["blocked"] or not evidence or not evidence["box"]:
            return report
        if self.geometry is None:
            from .retreat_geometry import RetreatGeometry
            self.geometry = RetreatGeometry()
        projection = self.geometry.assess(sample, delta, evidence["box"],
                                          tracking_limits=self.tracking_limits)
        return self.recovery.screen(report, projection)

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

    def options(self, sample, assess, cancelled, *, remaining, physical, practice_sweeps=None):
        goals = tuple(sample["row"][1])
        if self.jaw is None:
            self.jaw = goals[5]
        if goals[5] != self.jaw:
            raise ValueError("Jaw target changed during framing")
        self.visited.add(goals)
        evidence = self.recovery.evidence
        coverage = self.history.observe(sample, evidence, moved=self.after_move,
                                        cancelled=cancelled) if evidence else None
        self.after_move = False
        if self.pending_crop is not None and evidence:
            before, self.pending_crop = self.pending_crop, None
            after = set(evidence["cropped"])
            self.change = dict(previously_cropped=sorted(before),
                               now_cropped=sorted(after), target=evidence["target"])
            # Several individually small losses can add up. Compare directly
            # to the best view, but don't penalize an improving recovery.
            slipping = (coverage["vs_best"] == "worse" and coverage["trend"] == "similar"
                        and coverage["relative_change_pct"] < 0)
            if (evidence["target"] == "unknown" or coverage["trend"] == "worse" or slipping
                    or (after - before and len(after) >= len(before))):
                self.discouraged.append(self.previous["delta"])
            elif after < before:
                self.discouraged.clear()
        if evidence and evidence["target"] == "full":
            remaining = 0
        options = framing_options(sample, assess=assess, cancelled=cancelled,
                                  tracking_limits=self.tracking_limits,
                                  cropped=evidence["cropped"] if evidence else (),
                                  retreat=self.recovery.phase == "retreat",
                                  alternate=self.recovery.phase == "alternate",
                                  discouraged=self.discouraged,
                                  coordinated=not physical and practice_sweeps is not None,
                                  visited=list(self.visited | self.rejected)) if remaining else []
        if not physical and practice_sweeps is not None:
            options = practice_sweeps(sample, options, cancelled)
        return dict(options=options, previous_prediction=self.previous,
                    edge_change=self.change, discouraged_directions=self.discouraged.copy(),
                    inspection=evidence, coverage=coverage, phase=self.recovery.phase,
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
        evidence = self.recovery.evidence
        if evidence and evidence["target"] == "partial" and self.recovery.phase != "retreat":
            self.pending_crop = set(evidence["cropped"])
        self.previous = option
        self.after_move = True
        self.recovery.moved(option)
        self.rejected.clear()


PRACTICE = (
    "Disconnected Practice simulation. Your move action previews a simulated pose only. "
    "motion_permitted=false, bench_sweep_confirmed=false and unknown physical clearance "
    "exclude hardware operation. These are expected in Practice. For this simulated world "
    "use the separate practice_sweep on each option. It checks that exact path from this "
    "observation through settling with the entire simulated arm, both jaws, camera housing, "
    "table and target plane. No other objects or cables exist in this scene. "
    "Only propose a simulated move with a passed practice_sweep for this capture. "
    "Stop if blocked, evidence conflicts or no useful checked option remains. "
    "A first image cannot give depth. For a partial view, prefer coordinated gains on "
    "the cropped edges with useful camera translation. The image-only tracker can lack "
    "parallax even when task_scene has matched_now points from measured-pose stereo. "
    "Neither is proof of clearance. Inspect the next image before "
    "choosing again. Keep jaws fixed and avoid contact. "
)

BENCH = (
    "Camera framing only. Keep jaws fixed and avoid all contact. Compare all framing.options "
    "before choosing. A complete environment map is unnecessary. Check the specific small "
    "sweep of the whole arm, gripper, camera and cables. The bench_sweep_confirmed flag "
    "means a human confirmed the empty arm's sweep for this session, not that the model "
    "measured clearance. Stop on possible contact, entanglement, conflicting evidence "
    "or uncertain safety. Never infer clearance from gaps in a map. "
    "Candidates passed a nominal self/table and mapped-obstacle screen only. "
)

FRAMING = (
    "image_shift_px "
    "predicts how a stationary feature near image center at 200 mm would shift on a "
    "160x120 image, positive right/down. Depth, calibration and direction are approximate. "
    "edge_gain_px is predicted inward motion at each image edge, using the least "
    "favorable of three assumed depths. Prefer positive gains on all cropped edges. "
    "When comparable, favor useful translation for depth over turning in place. "
    "Use edge_change to compare actual crops. Try a different direction after losing "
    "a side. An unchanged edge list alone cannot tell how much more is in view. "
    "framing.coverage.trend compares matched visible subject regions after a move. "
    "relative_change_pct is net gain or loss relative to the earlier visible region, "
    "never the fraction of the whole subject visible. vs_best compares this view to "
    "the best reference in this task. Unknown means no reliable comparison. "
    "If worse, prefer a different offered direction. A reference is historical. "
    "Do not return to an old pose, infer clearance or declare completion from coverage. "
    "If full framing seems out of reach, maximize visible coverage within the budget "
    "and avoid trading a good partial view for a worse one. "
    "Check framing.inspection against this image. In retreat phase, the visible strand "
    "has an apparent gap. First consider backing away, even if framing briefly worsens. "
    "framing.tip_depth estimates one endpoint only, never the whole strand. "
    "A historical_projection reuses old depth after a visual match. It cannot confirm "
    "current range. Pixel sensitivity omits calibration and pose errors. Use these "
    "estimates to compare perspectives only. They never establish a gap, clear "
    "a path, disprove a snag or override a visual hold. "
    "Only consider a move when the gap is visible and the whole path is clear. "
    "away_mm estimates withdrawal along the viewing rays, never the strand's distance. "
    "In alternate phase compare another direction that still avoids the strand and brings "
    "the missing edges into view. Do not follow a lost strand or pull on it. "
    "For regular framing prefer a small turn that brings the cropped part into view. "
    "For framing progress use move with one exact offered delta, never view. Compare actual "
    "framing against previous_prediction and earlier views. If a direction fails, try a "
    "different useful option. If the first shortlist lacks a useful angle and "
    "replan_available is true, request replan without motion for a fresh image and other "
    "angles. Never replan past a safety stop. Report done only when both this image and "
    "the inspection show the complete subject. Verify top, base and both sides. "
    "If still cropped, compare remaining options before stopping. If none is safe or useful, "
    "stop and say what is cropped.\n"
)

INSTRUCTIONS = BENCH + FRAMING
PRACTICE_INSTRUCTIONS = PRACTICE + FRAMING
