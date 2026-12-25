"""Causal replay of a completed survey. The estimator also accepts single updates."""
from base64 import b64encode
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from coordination.astra.surface_map import SurfaceMap, observation
from interfaces.observations.camera import Camera
from ..explore import REASONS, _review_note


def observations(profile, frames):
    lenses = [Camera(**profile["wrist"])]
    lenses.extend(Camera(**s["camera"]) for s in profile["sources"].values())
    by_key = {(c.vehicle_id, c.camera_id): c for c in lenses}
    for wrist in frames:
        for extra in wrist.get("extra_views", []):
            if extra["status"] in ("ignored", "rolled_back") or "snapshot" not in extra:
                continue
            view = extra["snapshot"]
            yield by_key[view["vehicle_id"], view["camera_id"]], view, "Additional camera · awaiting wrist decision"
        action = wrist["survey"]
        move = f"Move {action['direction']}" if action["direction"] else "Stop"
        yield lenses[0], wrist, f"{move} · {REASONS[action['reason']]}"


def _encode(patches):
    raw = np.empty((len(patches), 10), "<f4")
    raw[:, :9] = patches[:, :9]
    color = raw.view(np.uint8)[:, 36:]
    color[:, :3] = patches[:, 9:]
    color[:, 3] = 255
    return b64encode(raw.tobytes()).decode("ascii")


def _behind_first_pair(patches, lens, first):
    """Count new estimates behind previously supported rays, for replay cues only."""
    p = patches[patches[:, 2] > 0, :3]
    uv = p[:, :2]/p[:, 2:] * (lens.fx, lens.fy) + (lens.cx, lens.cy)
    inside = (uv >= 0).all(axis=1) & (uv < (lens.width, lens.height)).all(axis=1)
    x, y = (uv[inside]/4).astype(int).T
    z = p[inside, 2]
    if first is None:
        first = np.full(((lens.height+3)//4, (lens.width+3)//4), np.inf)
        np.minimum.at(first, (y, x), z)
        return first, 0
    return first, int((z > 1.15 * first[y, x]).sum())


def reconstruct(profile, frames):
    return reconstruct_views(observations(profile, frames))


def reconstruct_views(views):
    """Build a causal replay from ordered (lens, paired observation, caption) triples."""
    model = SurfaceMap()
    playback, times = [], []
    first = None
    around_edge = False
    for lens, frame, decision in views:
        snapshot = observation(frame)
        if frame["epoch"] != model.epoch:
            first, around_edge = None, False
        if frame["status"] == "first_view":
            origin = lens
        start = perf_counter()
        delta = model.update(lens, snapshot)
        times.append((perf_counter()-start)*1000)
        item = {k: frame[k] for k in ("image", "vehicle_id", "camera_id", "at_ms", "epoch",
                                      "pose", "pixels", "changes_px", "points")}
        review = _review_note(frame) if "review" in frame else ""
        cue = "First image" if frame["status"] == "first_view" else ""
        if len(delta.add):
            if first is None:
                cue = "First depth"
            first, behind = _behind_first_pair(delta.add, origin, first)
            if not around_edge and behind >= 100:
                cue = "Around an edge"
                around_edge = True
            if behind >= 100:
                review += f" {behind:,} patches lie behind earlier surfaces in the first view."
        if len(delta.remove):
            cue = "Revised surface"
        if frame.get("recovery"):
            cue = "Tracking recovered"
        playback.append(dict(item, decision=decision, reason=f"{delta.reason} {review}".strip(),
                             area=delta.area, cue=cue, stale=model.ids[model.stale].tolist(),
                             retained_bytes=model.retained_bytes(),
                             lens=[lens.width, lens.height, lens.fx, lens.fy, lens.cx, lens.cy],
                             add=_encode(delta.add), remove=delta.remove.tolist(),
                             disputed=delta.disputed.tolist(), sources=delta.sources))
    return model, playback, times


def replay(seed, setup, playback):
    data = json.dumps(dict(seed=seed, setup=setup, frames=playback),
                      allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    return Path(__file__).with_name("viewer.html").read_text().replace("__REPLAY_DATA__", data)
