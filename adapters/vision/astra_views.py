"""Summarize a short burst of paired decision frames for the goal model."""

from base64 import b64decode
import binascii
from copy import deepcopy
import json
from pathlib import Path
import sys

import cv2 as cv

from coordination.astra.visual_map import VisualMap
from interfaces.observations.camera import Camera, Exposure


EXTRA_MAX_SKEW_MS = 250


def _extra(frame, wrist, previous_ms):
    """Accept only an attested lens and a nearby exposure on the wrist clock."""
    value = frame.get("extra")
    if not isinstance(value, dict) or set(value) != {"camera", "capture", "jpeg", "source"}:
        return None
    profile = value["camera"]
    if not isinstance(profile, dict):
        return None
    try:
        camera = Camera(**profile)
        if ((camera.vehicle_id, camera.camera_id) ==
                (wrist.camera.vehicle_id, wrist.camera.camera_id)
                or not camera.calibration.startswith(("measured:", "synthetic:"))
                or (camera.calibration.startswith("synthetic:") !=
                    (wrist.time_source == "synthetic"))
                or value["source"] != wrist.time_source
                or value["source"] not in ("capture", "synthetic")
                or type(value["capture"]) is not int
                or not previous_ms < value["capture"] < wrist.at_ms
                or wrist.at_ms - value["capture"] > EXTRA_MAX_SKEW_MS):
            return None
        return Exposure(camera, value["capture"], value["source"],
                        b64decode(value["jpeg"], validate=True))
    except (ValueError, TypeError, KeyError, binascii.Error):
        return None


def summarize(frames):
    """Return the wrist view summary; a registered extra may improve its map.

    Each optional extra is one earlier frame from the same capture clock. Its
    camera profile is supplied by the local caller, with an attested calibration
    label. Registration, not the label, determines whether it joins the map.
    """
    lens = Camera(**json.loads(Path(__file__).with_name("wrist-v1.json").read_text()))
    mapper = VisualMap()
    if not 1 <= len(frames) <= 5:
        raise ValueError("Expected one to five wrist frames")
    previous_ms = -1
    for frame in frames:
        if frame["id"] != lens.vehicle_id:
            raise ValueError("Unexpected camera identity")
        wrist = Exposure(lens, frame["capture"], frame["source"],
                         b64decode(frame["jpeg"], validate=True))
        candidate = deepcopy(mapper) if mapper.views >= 2 and frame.get("extra") is not None else None
        view = mapper.observe(wrist)
        optional = _extra(frame, wrist, previous_ms)
        if candidate is not None and optional is not None and view["status"] == "mapped":
            try:
                added = candidate.observe(optional)
                if added["status"] == "mapped" and added["pixels"]:
                    revised = candidate.observe(wrist)
                    if (revised["status"] == "mapped"
                            and revised["epoch"] == view["epoch"]
                            and not revised["pending_change"]
                            and len(revised["points"]) >= len(view["points"])
                            and len(revised["pixels"]) >= len(view["pixels"])):
                        mapper, view = candidate, revised
            except (ValueError, TypeError, cv.error):
                # An optional source cannot erase the wrist-only evidence.
                pass
        previous_ms = wrist.at_ms
    summary = {k: view[k] for k in ("at_ms", "status", "frame", "units", "calibration",
                                   "pending_change", "error_px", "view_advice", "sector",
                                   "motion_permitted")}
    summary["tracked_features"] = len(view["pixels"])
    # A few well-spaced image/landmark correspondences, never absolute arm goals.
    pairs = sorted(view["pixels"])
    summary["pixel_uv_relative_xyz"] = [
        [round(u), round(v), *(round(x, 3) for x in view["points"][index][:3])]
        for u, v, index in pairs[::max(1, len(pairs)//16)][:16]
    ]
    return summary


if __name__ == "__main__":
    print(json.dumps(summarize(json.load(sys.stdin)), allow_nan=False))
