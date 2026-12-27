"""Supervise only the resident JPEG producer, independent of the serial loop."""
import os
import select
import subprocess
import sys
import time


def relay(stream, shared, startup=25, silence=5):
    deadline = time.monotonic() + startup
    pending = bytearray()
    while True:
        left = deadline - time.monotonic()
        if left <= 0 or not select.select([stream], [], [], left)[0]:
            raise TimeoutError("wrist camera stopped producing frames")
        chunk = os.read(stream.fileno(), 65536)
        if not chunk:
            raise EOFError("wrist camera exited")
        pending.extend(chunk)
        if len(pending) > 2_000_000:
            raise ValueError("oversized camera output")
        while b"\n" in pending:
            line, _, pending = pending.partition(b"\n")
            stamp, jpeg = line.split()
            shared["frame"] = (int(stamp), jpeg.decode("ascii"))
            shared["new_frame"].set()
            deadline = time.monotonic() + silence


def camera_loop(shared):
    if os.getenv("ASTRA_PI_TIMING") == "1":
        try:
            os.sched_setaffinity(0, {0, 1, 2})
        except OSError as error:
            print(f"Camera affinity unavailable: {error}", file=sys.stderr)
    while True:
        try:
            with subprocess.Popen(
                [sys.executable, "-Bu", "-m", "adapters.hardware.so101_skydive", "--camera"],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            ) as worker:
                try:
                    relay(worker.stdout, shared)
                finally:
                    if worker.poll() is None:
                        worker.terminate()
                        try:
                            worker.wait(timeout=2)
                        except subprocess.TimeoutExpired:
                            worker.kill()
        except (OSError, EOFError, ValueError) as error:
            print("Restarting wrist camera:", error, file=sys.stderr, flush=True)
        time.sleep(1)
