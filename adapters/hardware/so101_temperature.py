"""SO-101 bench temperature gate and event replay. Emit alarm transitions as JSON lines."""
from collections import deque
import ast
import json
import sys

SECOND = 1_000_000_000
WINDOW = 10 * SECOND


def readings(event):
    stamp, kind, *args = event
    if kind in ("step", "photo", "hold", "thermal"):
        values = args[-1][3]
        if len(values) != 6:
            raise ValueError("Expected six joint temperatures")
        for motor, value in enumerate(values, 1):
            yield stamp, motor, value
    elif kind == "stop":
        # The bench serializes the offending joint as a Python tuple.
        try:
            _, row = ast.literal_eval(args[0])
        except (ValueError, SyntaxError, TypeError):
            return
        if isinstance(row, dict) and "temperature_c" in row:
            yield stamp, row["id"], row["temperature_c"]


class TemperatureGate:
    """One instance per session. Live timestamps are monotonic receipt times."""

    def __init__(self):
        self.active = {}
        self.samples = {}
        self.area = {}
        self.average = {}

    def update(self, now, motor, value):
        """Weight each reading by time until its successor, clipping the oldest interval."""
        q = self.samples.setdefault(motor, deque())
        episode = self.active.get(motor)
        if q and not 0 < now - q[-1][0] <= SECOND:
            last = q[-1][0]
            q.clear()
            self.average.pop(motor, None)
            if episode:
                self.active.pop(motor)
                yield last, motor, "coverage_lost", last - episode[0]
                episode = None
        area = self.area[motor] + (now - q[-1][0]) * q[-1][1] if q else 0
        q.append((now, value))
        cutoff = now - WINDOW
        while len(q) > 1 and q[1][0] <= cutoff:
            t, v = q.popleft()
            area -= (q[0][0] - t) * v
        self.area[motor] = area
        if q[0][0] <= cutoff:
            self.average[motor] = (area - (cutoff - q[0][0]) * q[0][1]) / WINDOW
        hot = self.average.get(motor, 0) > 70
        if episode is None and (value >= 60 or hot):
            episode = (now, now, False)
            yield now, motor, "pending", 0
        if episode:
            start, last, alarm = episode
            if hot and not alarm:
                yield now, motor, "alarm", now - start
            if not hot and value < 60:
                self.active.pop(motor, None)
                yield now, motor, "cleared" if alarm else "transient", last - start
            else:
                self.active[motor] = start, now, alarm or hot

    def pending(self, row, record):
        """Freeze target progression while high. Never mask an independent fault."""
        if self.active or any(v["temperature_c"] >= 60 for v in row.values()):
            record(row)
        for v in row.values():
            if v["fault"] or v["temperature_c"] < 5:
                raise ValueError(("servo fault or low temperature", v))
            for event in self.update(v["received_ns"], v["id"], v["temperature_c"]):
                if event[2] == "coverage_lost":
                    raise RuntimeError(("temperature coverage lost", event))
        for motor, (_, _, alarm) in self.active.items():
            if alarm:
                raise RuntimeError(("sustained high temperature", motor))
        return bool(self.active)


def transitions(events):
    gate = TemperatureGate()
    for event in events:
        for sample in readings(event):
            yield from gate.update(*sample)


if __name__ == "__main__":
    for t, joint, state, duration in transitions(map(json.loads, sys.stdin)):
        print(json.dumps(dict(utc_ns=t, motor_id=joint, state=state,
                              observed_high_ns=duration)), flush=True)
