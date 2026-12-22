"""One Astra request in the calibrated encoder frame. No device or authority fields."""

from dataclasses import dataclass
from math import isfinite


END_JOINTS = {"gripper": 6, "wrist_roll": 5}


@dataclass(frozen=True)
class Request:
    joint: str
    action: str
    delta_deg: float

    def __post_init__(self):
        if (self.joint not in END_JOINTS or self.action not in ("stop-test", "step", "return")
                or type(self.delta_deg) not in (int, float)
                or not 1 <= abs(self.delta_deg) <= 2 or not isfinite(self.delta_deg)):
            raise ValueError("Expected one unloaded end joint and a signed 1–2 degree offset")

    def offset_counts(self, counts_per_turn):
        # Truncate toward zero so rounding never enlarges the approved extent.
        return int(self.delta_deg * counts_per_turn / 360)

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict) or type(data.get("joint")) is not str:
            raise ValueError("Expected one JSON request with a joint")
        if data.get("op") == "stop_test" and set(data) == {"op", "joint", "delta_deg"}:
            return cls(data["joint"], "stop-test", data["delta_deg"])
        if data.get("op") == "request_step" and set(data) == {"op", "joint", "delta_deg"}:
            return cls(data["joint"], "step", data["delta_deg"])
        if (data.get("op") == "request_position"
                and set(data) == {"op", "joint", "offset_deg", "return_to_start"}
                and type(data["return_to_start"]) is bool):
            action = "return" if data["return_to_start"] else "step"
            return cls(data["joint"], action, data["offset_deg"])
        raise ValueError("Expected stop_test, request_step or a session-relative request_position")
