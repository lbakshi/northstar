"""Restore a stopped pilot on every local startup, without any goal writes."""
import os
import sys

sys.path.insert(0, os.getcwd())
from adapters.hardware import so101_skydive as driver


class HeldPilot(driver.Pilot):
    initial = True

    def tick(self, row, limits, now, request, permit):
        if self.initial:
            self.initial = False
            try:
                self.check(row, limits, now)
            finally:
                self.stop("Needs operator · stopped through controller handoff")
            return
        return super().tick(row, limits, now, request, permit)


if __name__ == "__main__":
    driver.Pilot = HeldPilot
    driver.main()
