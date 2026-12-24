"""Read-only SO-101 bench event stream. Emit alarm transitions as JSON lines."""
import ast
import json
import sys

SECOND = 1_000_000_000


def readings(event):
    stamp, kind, *args = event
    if kind in ("step", "photo", "hold"):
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


def transitions(events):
    active = {}
    for event in events:
        for now, motor, value in readings(event):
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


if __name__ == "__main__":
    for t, joint, state, duration in transitions(map(json.loads, sys.stdin)):
        print(json.dumps(dict(utc_ns=t, motor_id=joint, state=state,
                              observed_high_ns=duration)), flush=True)
