"""Only request a new observation or end the local observer."""


def validate(request, previous):
    if request == {"stop": True} and request["stop"] is True:
        return "stop"
    expected = {"vehicle_id": previous["vehicle_id"],
                "observation_id": previous["observation_id"], "action": "observe"}
    if request != expected:
        raise ValueError("wrong scout, stale observation or unsupported action")
    return "observe"
