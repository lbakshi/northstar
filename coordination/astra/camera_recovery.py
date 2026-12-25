"""Per-task visual evidence for a retreat followed by a different framing angle."""

import math


def _different(first, second):
    # The predicted feature must change direction, not merely repeat a shorter
    # version of the last move. A near-pure pullback has no reliable bearing.
    a, b = first["image_shift_px"], second["image_shift_px"]
    scale = math.hypot(*a) * math.hypot(*b)
    return scale < .1 or sum(x*y for x, y in zip(a, b)) < .94 * scale


class CameraRecovery:
    """A visible gap is a change cue only. It never establishes clearance."""

    def __init__(self, *, watch_strand):
        self.tracking = watch_strand
        self.evidence = None
        self.phase = "frame"
        self.retreat = None
        self.before_move = None
        self.reviewed = False

    def inspect(self, evidence, *, physical, attended):
        """Return a hold reason, or update the current non-authorizing advice."""
        hazard = evidence["hazard"]
        if hazard == "contact":
            return "A strand may be caught at the gripper. Holding for a bench check."
        if hazard == "uncertain" or (self.tracking and hazard != "separate"):
            return "I cannot confirm a visible gap between the strand and the jaws."
        if hazard == "separate":
            if physical and not attended:
                return "A nearby obstruction needs an attended sweep check before a retreat."
            if self.evidence is not None and self.evidence["box"]:
                # Do not transfer a gap from a different segment after an
                # occlusion or an abrupt jump in the reported image location.
                a, b = self.evidence["box"], evidence["box"]
                if any(max(a[i], b[i]) > min(a[i+2], b[i+2]) + 60 for i in (0, 1)):
                    return "The possible obstruction changed location unexpectedly."
                if evidence["gap"] < self.evidence["gap"]:
                    return "The visible gap to the strand became smaller."
            self.tracking = True
            if self.before_move is not None:
                gain = evidence["gap"] - self.before_move["gap"]
                if self.phase == "retreat" and gain < 5:
                    return "The new wrist view did not confirm separation after the movement."
            self.phase = "retreat" if self.retreat is None else "alternate"
        self.evidence = evidence
        self.before_move = None
        self.reviewed = False
        return None

    def may_recheck(self, evidence):
        # One stationary reinspection for a missing or ambiguous image cue.
        # Never retry a stop, suspected contact or a failed physical response.
        if (self.reviewed or self.before_move is not None or
                evidence["hazard"] not in ("uncertain", "none")):
            return False
        self.tracking = True
        self.reviewed = True
        return True

    def screen(self, report, projection):
        """A geometric direction may reject a path, never replace other checks."""
        away = projection.get("away_mm")
        if (projection.get("approaches") is not False or projection.get("clearance") != "unknown"
                or type(away) not in (int, float) or not math.isfinite(away)
                or away < (.25 if self.phase == "retreat" else .05)
                or (self.retreat is not None and not _different(self.retreat, report))):
            return dict(report, blocked=True, reason="Insufficient withdrawal or repeated angle")
        return dict(report, away_mm=away)

    def moved(self, option):
        if self.tracking:
            self.before_move = self.evidence
            if self.phase == "retreat":
                self.retreat = option
