"""Bounded, advisory observations retained for one Astra goal.

This keeps descriptions across decision pauses. Relative point coordinates are
deliberately excluded: a rolling vision summary may choose a new origin.
"""


class ObservationMemory:
    def __init__(self):
        self._history = []

    def context(self, capture_ms):
        return {
            "status": "historical_model_interpretations_only",
            "unknown_space": "unobserved space and occluded surfaces remain unknown",
            "clearance": "none of these observations certifies collision clearance",
            "earlier_views": [
                {**entry, "age_ms": capture_ms - entry["capture_ms"]}
                for entry in self._history
            ],
        }

    def remember(self, capture_ms, reason, spatial):
        # The model's reason can describe a visible object, but is not a
        # verified classification. Never retain coordinates from spatial.
        self._history.append({
            "capture_ms": capture_ms,
            "model_reason": reason,
            "spatial_status": spatial.get("status") if isinstance(spatial, dict) else None,
            "spatial_frame": spatial.get("frame") if isinstance(spatial, dict) else None,
            "spatial_calibration": spatial.get("calibration") if isinstance(spatial, dict) else None,
            "pending_change": spatial.get("pending_change") if isinstance(spatial, dict) else None,
        })
        self._history = self._history[-4:]
