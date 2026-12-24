"""Measure interruption feedback on the controller clock. Never authorizes motion."""
from . import so101
from .so101_control import CUTOFF, FRESH_S, QUIET_S, TOL


class StopWindow:
    def __init__(self, requested_ns, last, *, pending_goal=None):
        self.start = requested_ns
        self.previous = last["received_ns"]
        self.goal = last["goal_counts"]
        self.origin = last["position_counts"]
        self.excursion = 0
        self.quiet = self.confirmed = self.reference = None
        self.issue = None
        if (not 0 <= requested_ns-self.previous <= FRESH_S*1e9 or
                not self._valid(last)):
            self.issue = "invalid pre-stop feedback"
        # A stop may arrive between a one-count update and its first readback.
        if pending_goal is not None:
            if abs(self.goal-pending_goal) > 1:
                self.issue = "unverified target jump"
            self.goal = pending_goal

    def _valid(self, row):
        return (row["torque"] == 1 and row["goal_counts"] == self.goal
                and row["range_min"] <= self.goal <= row["range_max"]
                and row["range_min"] <= row["position_counts"] <= row["range_max"]
                and not row["pending_write"] and not row["fault"]
                and row["moving"] in (0, 1) and abs(row["speed_raw"]) < CUTOFF
                and 105 <= row["voltage_decivolts"] <= 130
                and so101.temperature_ok(row["temperature_c"]) and row["current_raw"] < 100)

    def observe(self, row):
        if self.issue:
            return
        now = row["received_ns"]
        pos = row["position_counts"]
        if now <= self.start or not 0 < now-self.previous <= FRESH_S*1e9:
            self.issue = "discontinuous feedback"
            return
        self.previous = now
        self.excursion = max(self.excursion, abs(pos-self.origin))
        if not self._valid(row) or self.excursion > TOL:
            self.issue = "unexpected drive state or travel"
        elif row["moving"] or row["speed_raw"] or abs(self.goal-pos) > TOL:
            if self.confirmed is not None:
                self.issue = "motion resumed"
            self.quiet = None
        elif self.quiet is None:
            self.quiet, self.reference = now, pos
        elif abs(pos-self.reference) > 1:
            self.issue = "drift during settle"
        elif self.confirmed is None and now-self.quiet >= QUIET_S*1e9:
            self.confirmed = now

    def report(self):
        def ms(stamp):
            return None if stamp is None else (stamp-self.start)/1e6
        return dict(quiet_at_ms=ms(self.quiet), confirmed_at_ms=ms(self.confirmed),
                    peak_counts=self.excursion, issue=self.issue,
                    sustained_rest=self.confirmed is not None and not self.issue,
                    motion_permitted=False)


def measure_trace(record):
    """Measure one recorded stop window only, never infer a successful trial from rest."""
    start = round(record["stop_requested_s"]*1e9)
    last = None
    window = None
    for event in record["trace"]:
        if event.get("joint") != record["joint"] or "reading" not in event:
            continue
        row = dict(event["reading"], received_ns=round(event["elapsed_s"]*1e9))
        if row["received_ns"] <= start and window is None:
            last = row
        elif event["phase"] == "stop" and last is not None:
            if window is None:
                window = StopWindow(start, last)
            window.observe(row)
        elif window is not None:
            break
    if window is None:
        raise ValueError("No stop window")
    return window.report()
