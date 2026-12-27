"""Measure actual Observe socket round trips, service CPU and proportional resident memory."""

import json
import socket
import statistics
import subprocess
import sys
import time
from pathlib import Path


def group(name):
    path = subprocess.check_output(
        ["systemctl", "--user", "show", name, "-p", "ControlGroup", "--value"],
        text=True,
    ).strip()
    assert path and path != "/"
    return Path("/sys/fs/cgroup" + path)


def cpu(path):
    return int((path / "cpu.stat").read_text().split()[1]) / 1e6


def pss(path):
    kb = 0
    for pid in (path / "cgroup.procs").read_text().split():
        try:
            for line in Path("/proc", pid, "smaps_rollup").read_text().splitlines():
                if line.startswith("Pss:"):
                    kb += int(line.split()[1])
        except FileNotFoundError:
            pass
    return round(kb / 1024, 1)


def observe(name):
    start = time.monotonic()
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(12)
        s.connect(name + ".sock")
        s.sendall(b'{"action":"observe"}')
        result = json.load(s.makefile("rb"))
        assert result["image"].startswith("/9j/") and "shoulder pan" in result["text"]
        return round(1000 * (time.monotonic() - start))


def run(names, n):
    groups = {name: group("astra-" + name) for name in names}
    timings = {name: [] for name in names}
    start = time.monotonic()
    base = {name: cpu(path) for name, path in groups.items()}
    for i in range(n):
        for name in names[:: 1 if i % 2 == 0 else -1]:
            timings[name].append(observe(name))
        time.sleep(max(0, start + 3 * (i + 1) - time.monotonic()))
    duration = time.monotonic() - start
    for name, path in groups.items():
        t = timings[name]
        print(
            name,
            dict(
                seconds=round(duration, 1),
                cpu_pct=round((cpu(path) - base[name]) * 100 / duration, 1),
                pss_MiB=pss(path),
                median_ms=statistics.median(t),
                maximum_ms=max(t),
                samples_ms=t,
            ),
        )


if __name__ == "__main__":
    run(sys.argv[2:], int(sys.argv[1]))
