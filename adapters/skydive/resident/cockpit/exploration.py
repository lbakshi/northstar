"""Supervise a bounded cockpit row. Raw effort thresholds are diagnostic only."""


def signed_duty(raw):
    """STS register 60 uses bit 10 for direction, not magnitude."""
    magnitude = raw & 1023
    return -magnitude if raw & 1024 else magnitude


class Guard:
    def __init__(self, s, delta):
        self.pose, goals, self.load, _, self.current = map(list, s["row"])
        self.target = [g + d for g, d in zip(goals, delta)]
        self.delta = delta
        self.stamp = s["ms"]
        self.best = [abs(t - p) for t, p in zip(self.target, self.pose)]
        self.progress = [None] * 6
        self.peak = 0

    def check(self, s, age):
        stamp = s["ms"]
        if not 0 <= stamp - self.stamp <= 180 or not 0 <= age <= 180:
            return f"feedback gap: interval {stamp - self.stamp:.0f} ms, age {age:.0f} ms"
        self.stamp = stamp
        pose, goals, loads, _, currents = s["row"]
        for i, d in enumerate(self.delta):
            p = pose[i]
            if any(
                type(v) is not int or not 0 <= v <= 2047 or (v & 1023) > 1000
                for v in (loads[i], self.load[i])
            ):
                return f"J{i + 1} invalid load"
            rise = abs(signed_duty(loads[i]) - signed_duty(self.load[i]))
            self.peak = max(self.peak, rise)
            axis = f"J{i + 1} "
            if rise >= 96 or abs(currents[i] - self.current[i]) >= 6:
                return (
                    f"{axis}effort excursion at {stamp} ms "
                    f"load {signed_duty(self.load[i])}->{signed_duty(loads[i])} "
                    f"current {self.current[i]}->{currents[i]} "
                    f"position {p} goal {goals[i]}"
                )
            travel = p - self.pose[i]
            if not d:
                if abs(travel) > 4:
                    return axis + "unexpected displacement"
                continue
            sign = 1 if d > 0 else -1
            error = (self.target[i] - p) * sign
            if travel * sign < -2 or error < -4:
                return axis + "reverse or overshoot"
            # An old support offset is not a stalled new command. Start the
            # timer at the first feedback confirming this axis received its goal.
            if goals[i] != self.target[i]:
                continue
            if self.progress[i] is None or abs(error) < self.best[i]:
                self.best[i] = abs(error)
                self.progress[i] = stamp
            # Track each joint separately, including quiet stalls under low load.
            if (goals[i] - p) * sign > 2 and error > 2:
                if stamp - self.progress[i] >= (120 if rise >= 40 else 240):
                    return axis + "tracking stalled"
            else:
                self.progress[i] = stamp
