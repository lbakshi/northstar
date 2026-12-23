"""One model decision per observation. Stop always takes precedence."""
import math


def validate(request, observation, profile):
    if not isinstance(request, dict):
        raise ValueError("expected an object")
    if request == {"stop": True} and request["stop"] is True:
        return "stop", 0
    for key in ("vehicle_id", "observation_id"):
        if request.get(key) != observation[key]:
            raise ValueError("wrong vehicle or stale observation")
    for action in ("drive_mm", "turn_deg"):
        if set(request) == {"vehicle_id", "observation_id", action}:
            value = request[action]
            if (type(value) in (int, float) and
                    0 < abs(value) <= profile["max_" + action] and math.isfinite(value)):
                return action, value
    raise ValueError("expected one bounded drive or turn")
