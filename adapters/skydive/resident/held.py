"""Restore a stopped pilot on every local startup, without any goal writes."""
import os
from pathlib import Path
import subprocess
import sys
from camera_watch import camera_loop

sys.path.insert(0, os.getcwd())
from adapters.hardware import so101_skydive as driver


def prioritize_serial():
    """Apply only after startup threads exist and the pilot is stopped."""
    if os.getenv("ASTRA_PI_TIMING") != "1":
        return
    sysctl = Path("/proc/sys/kernel")
    runtime = int((sysctl / "sched_rt_runtime_us").read_text())
    period = int((sysctl / "sched_rt_period_us").read_text())
    if not 0 < runtime < period:
        raise ValueError("kernel RT throttling required")
    os.sched_setaffinity(0, {3})
    # Include Python threads sharing the GIL. Reset on fork for camera retries.
    subprocess.run(["/usr/bin/sudo", "-n", "/usr/bin/chrt", "-aRr", "-p",
                    "1", str(os.getpid())], check=True, timeout=3)


class HeldPilot(driver.Pilot):
    initial = True

    def tick(self, row, limits, now, request, permit):
        if self.initial:
            self.initial = False
            try:
                self.check(row, limits, now)
            finally:
                self.stop("Needs operator · stopped through controller handoff")
            try:
                prioritize_serial()
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                print(f"Serial priority unavailable: {error}", file=sys.stderr)
                self.stop("Needs operator · check serial scheduling")
            return
        return super().tick(row, limits, now, request, permit)


if __name__ == "__main__":
    driver.Pilot = HeldPilot
    driver.camera_loop = camera_loop
    driver.main()
