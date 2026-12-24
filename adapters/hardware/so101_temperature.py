"""SO-101 bench temperature gate and event replay. Emit alarm transitions as JSON lines."""
import ast
import json
import sys

SECOND = 1_000_000_000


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

    def update(self, now, motor, value):
        active = self.active
        if motor in active:
            start, last, alarm = active[motor]
            if not 0 < now - last <= SECOND:
                yield last, motor, "coverage_lost", last - start
                del active[motor]
            elif value < 60:
                yield now, motor, "cleared" if alarm else "transient", last - start
                del active[motor]
            else:
                if not alarm and now - start > 10 * SECOND:
                    alarm = True
                    yield now, motor, "alarm", now - start
                active[motor] = start, now, alarm
        if value >= 60 and motor not in active:
            active[motor] = now, now, False
            yield now, motor, "pending", 0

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
