"""Check an Unreal -FlightTest log including the stationary pickup transient."""
import argparse
from pathlib import Path
import re

parser = argparse.ArgumentParser()
parser.add_argument("log", type=Path)
args = parser.parse_args()
log = args.log.read_text(errors="replace")


def require(ok, message):
    if not ok:
        raise SystemExit(message)


hover = re.search(r"Static hover peak=([\d.]+)", log)
require(hover and float(hover[1]) < .05, "Static hover missing or unstable")
rows = [list(map(float, line.split("BalanceTrace ")[1].split()))
        for line in log.splitlines() if "BalanceTrace " in line]
require(rows and rows[-1][0] > 2.25, "Incomplete reach trace")
extension = [row for row in rows if row[0] < .4]
hold = [row for row in rows if .8 < row[0] < 1.05]
returning = [row for row in rows if 1.06 < row[0] < 1.5]
require(extension and hold and returning, "Missing reach phase")
# Broad regression bounds for the starting pose, not flight tolerances.
require(min(row[2] for row in extension) < -.5, "Missing nose dip")
require(max(row[2] for row in returning) > .5, "Missing retraction rebound")
require(all(row[1] > 5 and row[6] > row[7] and row[4] < 1 for row in hold),
        "Forward mass offset should require sustained thrust trim")
require(rows[-1][4] < .25 and rows[-1][8] < 2, "Poor hover recovery")
require("Test score=1 attempts=2 impacts=0" in log, "Near/far grasp check failed")
require("Route complete score=7 attempts=8 hits=0 " in log, "Course incomplete or extra misses or impacts")
print("Hover, reach, trim, recovery, miss and full route passed")
