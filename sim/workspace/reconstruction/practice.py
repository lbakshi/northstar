"""One offline Practice run per instance or stdin stream. No simulator dependency."""
import argparse
from base64 import b64decode
import json
from pathlib import Path
import sys

from adapters.vision.observer import paired
from coordination.astra.surface_map import SurfaceMap
from coordination.astra.wrist_tracking import WristTracking
from interfaces.observations.camera import Camera, Exposure
from . import _encode, reconstruct_views, replay


class PracticeSurfaces:
    """Map one calibrated synthetic camera. Replace the instance on scene reset."""

    def __init__(self):
        self._camera = None
        self._world = WristTracking()
        self._surfaces = SurfaceMap()

    def _register(self, frame):
        if not isinstance(frame, Exposure) or frame.time_source != "synthetic":
            raise ValueError("Practice requires a synthetic exposure")
        if not isinstance(frame.camera, Camera) or (
                self._camera is not None and frame.camera != self._camera):
            raise ValueError("Expected one calibrated camera per Practice run")
        state = paired(self._world, frame)
        state["recovery"] = self._world.recovery
        self._camera = frame.camera
        return state

    def update(self, frame: Exposure) -> dict:
        """Return a complete JSON-safe snapshot, including any withheld evidence counts."""
        state = self._register(frame)
        model = self._surfaces
        delta = model.update(frame.camera, state)
        supported = model.supported
        disputed = int(model.disputed.sum())
        stale = int(model.stale.sum())
        snapshot = {k: state[k] for k in (
            "vehicle_id", "camera_id", "calibration", "at_ms", "epoch", "origin",
            "frame", "units", "pose", "status", "pending_change")}
        reason = f"{state['recovery']} {delta.reason}".strip()
        return dict(snapshot, simulation=True, motion_permitted=False, reason=reason,
                    landmark_count=len(state["points"]), disputed=bool(disputed or state["pending_change"]),
                    disputed_count=disputed, stale=bool(stale), stale_count=stale,
                    patch_count=len(supported), patches_b64=_encode(supported))


def exposure(camera, at_ms, time_source, jpeg_base64):
    """Decode only the four exposure fields. Reject unrelated inputs at the boundary."""
    return Exposure(Camera(**camera), at_ms, time_source, b64decode(jpeg_base64, validate=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, help="Write an offline HTML replay instead of JSON lines")
    args = parser.parse_args()
    run = PracticeSurfaces()
    frames = (exposure(**json.loads(line)) for line in sys.stdin)
    if args.replay:
        def views():
            for frame in frames:
                state = run._register(frame)
                caption = {
                    "first_view": "Establishing the wrist reference",
                    "mapped": f"Tracking the wrist · {len(state['pixels'])} visible landmarks",
                }.get(state["status"], "Waiting for a reliable wrist pose")
                yield frame.camera, state, state["recovery"] or caption
        _, playback, _ = reconstruct_views(views())
        args.replay.write_text(replay(None, "SO-101 Practice", playback), encoding="utf-8")
        return
    for frame in frames:
        result = run.update(frame)
        print(json.dumps(result, allow_nan=False, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
