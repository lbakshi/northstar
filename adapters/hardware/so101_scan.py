"""One wrist-camera baseline. Monotonic pacing and feedback live on the Pi."""

LIMIT = 64  # encoder counts from the measured pan start
RATE = 16  # counts/s and register 46 in the verified fine-unit profile
INTERVAL_NS = 1_000_000_000 // RATE
LEAD = 4
TOLERANCE = 2
QUANTUM = 50  # STS speed feedback can have 0.732 rpm physical resolution


def supported(pan):
    # STS phase bit 2 selects 0.0146 rpm units. Never send 16 in coarse
    # units. The ordinary bench profile also checks the entire EEPROM hash.
    return pan["phase_raw"] & 12 == 12 and pan["acceleration"] == 1


class Scan:
    def __init__(self, request, start, goals, bounds, pan, now):
        delta = request["delta"]
        if (
            not supported(pan)
            or not isinstance(delta, list)
            or len(delta) != 6
            or any(type(v) is not int for v in delta)
            or any(delta[1:])
            or not 0 < abs(delta[0]) <= LIMIT
            or abs(start[0] - goals[0]) > LEAD
        ):
            raise ValueError("Expected a bounded pan-only scan from a verified hold")
        self.start = start
        self.pending = None
        self.hold_unconfirmed = False
        self.end = start[0] + delta[0]
        lo, hi = bounds[0]
        if not all(lo <= d <= hi for d in (delta[0], start[0] - goals[0], self.end - goals[0])):
            raise ValueError("Scan outside available joint travel")
        self.direction = 1 if delta[0] > 0 else -1
        self.written = self.progress = now
        self.best = self.distance(start)
        self.last = start[0]
        self.last_ns = pan["received_ns"]
        self.credit = TOLERANCE * 1_000_000_000

    def distance(self, pos):
        return abs(self.end - pos[0])

    def advance(self, pan, pos, goal, now):
        """Return at most one new target. Lost time never earns a burst."""
        if not supported(pan) or pan["speed_setting_raw"] != RATE:
            raise ValueError("Scan speed setting not confirmed")
        if abs(pan["speed_raw"]) > QUANTUM:
            raise ValueError("Scan speed feedback exceeded one STS increment")
        # Limit measured travel over every interval, allowing two counts
        # of encoder quantization. Charge reversals too, even near the goal.
        stamp = pan["received_ns"]
        self.credit = min(TOLERANCE * 1_000_000_000, self.credit + RATE * (stamp - self.last_ns))
        self.credit -= abs(pos[0] - self.last) * 1_000_000_000
        self.last, self.last_ns = pos[0], stamp
        if self.credit < 0:
            raise ValueError("Scan encoder rate exceeded")
        if (abs(pos[0] - self.start[0]) > LIMIT
                or not -TOLERANCE <= (goal - pos[0]) * self.direction <= LEAD
                or any(abs(p - s) > TOLERANCE for p, s in zip(pos[1:], self.start[1:]))):
            raise ValueError("Unexpected displacement during scan")
        gap = self.distance(pos)
        if gap < self.best:
            self.best, self.progress = gap, now
        if goal == self.end and gap <= TOLERANCE and not pan["moving"] and not pan["speed_raw"]:
            return None
        if now - self.progress > 400_000_000:
            raise ValueError("Scan tracking stalled")
        if (goal != self.end and now - self.written >= INTERVAL_NS
                and abs(goal + self.direction - pos[0]) <= LEAD):
            return goal + self.direction
        return goal
