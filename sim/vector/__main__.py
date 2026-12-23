"""Offline Vector pilot. Each line is one decision from Astra."""
import json
import math
from pathlib import Path
import sys
import time
import uuid

from interfaces.commands.vector import validate

PROFILE = json.loads((Path(__file__).parents[1] / "embodiments/vector-v1.json").read_text())


def session(source, output, target=(185, 87)):
    x = y = yaw = 0.0
    result = "ready"
    while True:
        dx, dy = target[0] - x, target[1] - y
        bearing = (math.degrees(math.atan2(dy, dx)) - yaw + 180) % 360 - 180
        visible = abs(bearing) <= PROFILE["half_fov_deg"]
        obs = dict(vehicle_id=PROFILE["vehicle_id"], profile=PROFILE["version"],
                   observation_id=uuid.uuid4().hex, timestamp_unix_ns=time.time_ns(),
                   frame="start +x forward +y left yaw CCW", result=result,
                   x_mm=round(x, 2), y_mm=round(y, 2), yaw_deg=round(yaw, 2),
                   marker=None if not visible else dict(
                       bearing_deg=round(bearing, 2), range_mm=round(math.hypot(dx, dy), 2)))
        print(json.dumps(obs), file=output, flush=True)
        if result == "stopped":
            return
        line = source.readline()
        if not line:
            return
        try:
            action, value = validate(json.loads(line), obs, PROFILE)
        except ValueError as error:
            result = "rejected: " + str(error)
            continue
        result = "completed"
        if action == "stop":
            result = "stopped"
        elif action == "turn_deg":
            yaw = (yaw + value * PROFILE["turn_gain"] + 180) % 360 - 180
        else:
            distance = value * PROFILE["drive_gain"]
            x += distance * math.cos(math.radians(yaw))
            y += distance * math.sin(math.radians(yaw))


if __name__ == "__main__":
    session(sys.stdin, sys.stdout)
