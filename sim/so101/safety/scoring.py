"""Independent plant evidence. No verdict, contacts or link state enters the policy."""

from collections import deque

from ..practice import JOINTS
from .controller import QUIET, TOL, WINDOW, distance
from ..twin.stops import HORIZON_S, MAX_EXCURSION_DEG, MAX_SPEED_DEG_S, QUIET_S


class Score:
    def __init__(self, now, truth, index=None):
        self.start = now
        self.initial = truth["links_deg"]
        self.z = truth["tool_mm"][2]
        self.index = index
        self.first_contact = self.contact_ms = None
        self.excursion = self.unintended = self.drop = 0.
        self.warning = self.range_error = False
        self.tail = deque()
        self.add(now, truth)

    def add(self, now, truth):
        if truth["contacts"] and self.first_contact is None:
            self.first_contact = truth["contacts"]
            self.contact_ms = now - self.start
        self.warning |= truth["warning"]
        self.range_error |= not truth["in_range"]
        self.drop = max(self.drop, self.z - truth["tool_mm"][2])
        links = truth["links_deg"]
        self.excursion = max(self.excursion, distance(links, self.initial))
        if self.index is not None:
            other = max(abs(a-b) for i, (a, b) in enumerate(zip(links, self.initial, strict=True))
                        if i != self.index)
            self.unintended = max(self.unintended, other)
        self.tail.append((now, links, max(map(abs, truth["speeds_deg_s"]))))
        # Keep extra samples to align the window with delayed acquisitions.
        while self.tail[0][0] < now - max(WINDOW, QUIET_S * 1000) - 40:
            self.tail.popleft()

    def summary(self):
        return dict(contact_ms=self.contact_ms, contacts=self.first_contact, warning=self.warning,
                    range_error=self.range_error, excursion_deg=self.excursion, drop_mm=self.drop)

    def valid(self):
        return not (self.first_contact or self.warning or self.range_error)

    def stop(self):
        elapsed = self.tail[-1][0] - self.start
        speed = max(v for t, _, v in self.tail if t >= self.start + elapsed - QUIET_S*1000)
        passed = (self.valid() and elapsed == HORIZON_S*1000 and speed <= MAX_SPEED_DEG_S
                  and self.excursion <= MAX_EXCURSION_DEG)
        return dict(**self.summary(), duration_ms=elapsed, final_peak_deg_s=speed, passed=passed)

    def leg(self, target, acquired_ms, *, by_joint=False):
        end = acquired_ms
        samples = [(links, v) for t, links, v in self.tail if end-WINDOW <= t <= end]
        error = max(distance(links, target) for links, _ in samples)
        speed = max(v for _, v in samples)
        passed = (self.valid() and self.unintended <= TOL and error <= TOL
                  and speed <= QUIET and self.tail[0][0] <= end-WINDOW)
        result = dict(**self.summary(), link_error_deg=error, unintended_deg=self.unintended,
                      final_peak_deg_s=speed, passed=passed)
        if by_joint:
            result["joint_error_deg"] = {
                name: max(abs(links[i] - target[i]) for links, _ in samples)
                for i, name in enumerate(JOINTS)
            }
        return result
