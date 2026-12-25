"""Offline autonomous exploration. Only completed runs can be scored against geometry."""
import argparse
from copy import deepcopy
from dataclasses import asdict
import json
from math import hypot
from pathlib import Path
import secrets

import cv2 as cv
import numpy as np

from adapters.vision.observer import paired, TEMPLATE
from coordination.astra.camera_review import CameraReview
from coordination.astra.exploration import Explorer, STEPS, GOAL, GRID, CORE_GOAL, DEFAULT_BUDGET
from coordination.astra.visual_map import VisualMap
from interfaces.observations.camera import Exposure
from .exploration_scene import Scene, LENS, TRAVEL, STEP, PROFILE


REASONS = {
    "seek_parallax": "Keep the most textured available edge in view and seek depth.",
    "extend_coverage": "Look for more 3D detail in sparsely mapped regions.",
    "recheck_camera": "Check the wrist against independent landmarks from a new position.",
    "recheck_change": "Check inconsistent matches from another angle.",
    "recover_overlap": "Return to the previous viewpoint after losing overlap.",
    "no_visual_anchor": "There was too little image detail to start a map.",
    "coverage_reached": "The angular coverage target is met.",
    "budget_exhausted": "The observation budget ran out before the target was met.",
    "lost_tracking": "No usable return view remains.",
    "map_reset": "Tracking expired and the coordinate frame changed.",
    "insufficient_parallax": "No new viewpoint remains for a depth estimate.",
    "no_useful_step": "No useful neighboring viewpoint remains.",
}


def _optional_views(world, primary, arrivals):
    """Join fresh optional images to wrist depth. A missed view never commands a move."""
    wrist = primary.camera.vehicle_id, primary.camera.camera_id
    records = []
    for extra in sorted(arrivals, key=lambda f: f.at_ms):
        camera = extra.camera
        key = camera.vehicle_id, camera.camera_id
        record = dict(vehicle_id=key[0], camera_id=key[1], at_ms=extra.at_ms)
        records.append(record)
        if (key == wrist or extra.time_source != "synthetic"
                or not world.clocks[wrist] < extra.at_ms <= primary.at_ms
                or extra.at_ms <= world.clocks.get(key, -1)):
            record["status"] = "ignored"
            continue
        if world.cameras.get(key, camera) != camera:
            record["status"] = "calibration_changed"
            continue
        previous = world.serial
        try:
            view = paired(world, extra)
        except (ValueError, cv.error):
            record["status"] = "invalid_image"
            continue
        record.update(status=view["status"], new_points=world.serial - previous,
                      rejected=view["rejected"], pending_change=view["pending_change"],
                      matched=len(view["pixels"]), snapshot=view)
    return records


def explore(capture, budget=None, *, lens=LENS, optional=None):
    """One primary image per decision. Optional cameras only supply past or current JPEGs."""
    world = VisualMap(per_camera_history=optional is not None, review=CameraReview())
    explorer = Explorer(TRAVEL, budget)
    frames = []
    x, y = 0, 0
    while True:
        jpeg = capture(x*STEP, y*STEP)
        at_ms = len(frames)*PROFILE["interval_ms"]
        frame = Exposure(lens, at_ms, "synthetic", jpeg)
        # Use the first registered wrist pair for the origin and relative scale.
        arrivals = list(optional(len(frames)+1, at_ms)) if optional is not None and world.views else []
        trial = deepcopy(world) if arrivals else world
        extras = _optional_views(trial, frame, arrivals)
        state = paired(trial, frame)
        if extras and state["status"] != "mapped":
            # Do not commit the extra views without confirming wrist tracking.
            for record in extras:
                if record["status"] == "mapped":
                    record.update(status="rolled_back", new_points=0)
                record.pop("snapshot", None)
            state = paired(world, frame)
        else:
            world = trial
        choice = explorer.choose(frame, state)
        state["survey"] = dict(asdict(choice), slide_steps=[x, y], automatic=budget is None)
        if extras:
            state["extra_views"] = extras
        frames.append(state)
        if choice.direction is None:
            return frames
        dx, dy = STEPS[choice.direction]
        x, y = x+dx, y+dy


def score(scene, frames):
    """Use the hidden scale only after stopping. Never send scores back to Astra."""
    final = frames[-1]
    if final["survey"]["direction"] is not None:
        raise ValueError("Survey still in progress")
    result = dict(profile=frames[0]["calibration"], reason=final["survey"]["reason"],
                  observations=len(frames), pending_change=final["pending_change"],
                  image_limit=final["survey"]["image_limit"], automatic=final["survey"]["automatic"],
                  route=[s["survey"]["direction"] for s in frames[:-1]],
                  cells=final["survey"]["cells"], core=final["survey"]["core"],
                  cells_needed=max(0, GOAL-final["survey"]["cells"]),
                  core_needed=max(0, CORE_GOAL-final["survey"]["core"]),
                  recheck_steps=sum(s["survey"]["reason"] in ("recheck_change", "recheck_camera")
                                    and s["survey"]["direction"] is not None for s in frames),
                  points=len(final["points"]), median_surface_error=None, p90_surface_error=None)
    extra = [dict(tick=i, **{k:v for k,v in item.items() if k != "snapshot"})
             for i, state in enumerate(frames, 1) for item in state.get("extra_views", [])]
    result.update(images=len(frames)+len(extra), optional_views=extra,
                  registered=sum(item["status"] == "mapped" for item in extra))
    events = []
    for tick, state in enumerate(frames, 1):
        snapshots = [r["snapshot"] for r in state.get("extra_views", []) if "snapshot" in r]
        for view in [*snapshots, state]:
            for event in view["review"]["events"]:
                events.append(dict(event, tick=tick, at_ms=view["at_ms"],
                                   observer=[view["vehicle_id"], view["camera_id"]]))
    result.update(review_events=events, cameras=final["review"]["cameras"],
                  unresolved=final["review"]["unresolved"],
                  open_groups=[{k: group[k] for k in ("required", "best_prior", "best_shifted")}
                               for group in final["review"].get("groups", [])])
    if not final["points"] or final["epoch"] != 0:
        return result
    # The first registered pair defines the unit of the reconstructed cloud.
    first_pair = next(s for s in frames if s["status"] == "mapped")
    scale = STEP*hypot(*first_pair["survey"]["slide_steps"])
    errors = scene.distance(np.array(final["points"])[:, :3]*scale)
    result.update(median_surface_error=float(np.median(errors)),
                  p90_surface_error=float(np.percentile(errors, 90)))
    return result


def _review_note(state):
    review = state["review"]
    messages = {
        "check_requested": "reported a conflict. Hold this view and check those landmarks.",
        "prior_confirmed": "was contradicted. Keep the earlier positions.",
        "change_confirmed": "was corroborated. Update the verified positions.",
        "recovering": "agrees again. Check from another position before restoring it.",
        "restored": "passed both checks and can contribute new points again.",
        "held": "still disagrees. Keep its measurements out of the map.",
    }
    notes = [f"{e['vehicle_id']}/{e['camera_id']} {messages[e['event']]} "
             f"({e['support']} landmarks)" for e in review["events"]]
    if review["unresolved"]:
        notes.append("Disagreement still open.")
    limited = [c["vehicle_id"]+"/"+c["camera_id"] for c in review["cameras"] if c["status"] == "limited"]
    if limited:
        notes.append("Restricted cameras · " + ", ".join(limited) + ".")
    return " ".join(notes)


def _next_view_note(survey):
    """Explain predictions from Astra's current map, without claiming they will succeed."""
    if survey["direction"] is None:
        return ""
    if survey["reason"] == "recheck_change":
        groups = survey.get("predicted_groups")
        anchors = survey.get("stable_matches")
        if groups is None:
            return ""
        note = (f"The next angle could check {groups} open landmark "
                f"{'group' if groups == 1 else 'groups'}." if groups else
                "No open group is predicted to have enough overlap and parallax at the next position.")
        if anchors is not None:
            note += f" About {anchors} stable points may remain in view."
        return note
    if survey["reason"] == "recheck_camera" and survey.get("stable_matches") is not None:
        return (f"About {survey['stable_matches']} stable points may remain in view "
                "for a camera check.")
    if survey["reason"] == "extend_coverage" and survey.get("potential_cells") is not None:
        return (f"The next angle could cover about {survey['potential_cells']:.1f} "
                "regions that still need evidence.")
    return ""


def replay(seed, frames, summary):
    """Reuse the existing offline point-cloud viewer without touching the live interface."""
    snapshots = []
    for i, state in enumerate(frames):
        notes = []
        for record in state.get("extra_views", []):
            view = record.get("snapshot")
            if view is None:
                notes.append(f"{record['vehicle_id']}/{record['camera_id']} · "
                             f"{record['status'].replace('_', ' ')}.")
                continue
            detail = (f"{record['matched']} matched points and {record['new_points']} new landmarks."
                      if record["status"] == "mapped" else "No alignment. Keep the wrist map.")
            snapshots.append(dict(view, view_advice=f"Optional camera · {detail} {_review_note(view)}".strip()))
        survey = state["survey"]
        action = f"Move {survey['direction']}" if survey["direction"] else "Stop"
        change = survey["cells"] - frames[i-1]["survey"]["cells"] if i else 0
        delta = f" ({change:+d})" if i else ""
        message = (f"{action} · {REASONS[survey['reason']]} "
                   f"Coverage {survey['cells']}/{GRID*GRID}{delta}, including {survey['core']} central. "
                   f"Goal {GOAL} total and {CORE_GOAL} central.")
        prediction = _next_view_note(survey)
        if prediction:
            message += " " + prediction
        if survey["automatic"] and survey["image_limit"] > DEFAULT_BUDGET:
            if survey["continued_for_progress"]:
                message += " Coverage just reached a new high. Try one more unvisited angle."
            message += f" Wrist image {i+1} of up to {survey['image_limit']} after extra checks."
        if survey["direction"] is None and survey["reason"] != "coverage_reached":
            shortfall = max(0, GOAL-survey["cells"])
            central = max(0, CORE_GOAL-survey["core"])
            groups = state["review"]["unresolved"]
            message += (f" Still need {shortfall} covered and {central} central regions. "
                        f"{groups} landmark {'group remains' if groups == 1 else 'groups remain'} open.")
            for group in summary["open_groups"]:
                if max(group["best_prior"], group["best_shifted"]) < group["required"]:
                    message += (f" One group needs at least {group['required']} matches in one view. "
                                f"Best so far for earlier positions is {group['best_prior']}, "
                                f"and for changed positions {group['best_shifted']}.")
                    break
        if not survey["direction"] and summary["median_surface_error"] is not None:
            message += (f" After stopping, the simulator measured a median distance to the nearest "
                        f"surface of {summary['median_surface_error']:.3f} scene units. "
                        f"One camera step spans {STEP} units.")
        snapshot = dict(state, view_advice=" ".join([message, *notes, _review_note(state)]).strip())
        snapshot.pop("extra_views", None)
        snapshots.append(snapshot)
    data = json.dumps(snapshots, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    return (TEMPLATE.replace("Astra / synthetic camera rehearsal", f"Astra / virtual exploration · seed {seed}")
            .replace("Suggested next observation", "Astra’s decision")
            .replace("/*DEMO_JSON*/null", data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, help="repeat a synthetic layout; default is a fresh one")
    parser.add_argument("--budget", type=int, help="hard limit of 1–40 images, automatic by default")
    parser.add_argument("--save", type=Path, metavar="HTML", help="optional standalone replay")
    args = parser.parse_args()
    seed = secrets.randbits(32) if args.seed is None else args.seed
    if not 0 <= seed < 2**32 or (args.budget is not None and not 1 <= args.budget <= 40):
        parser.error("expected a 32-bit unsigned seed and 1–40 observations")
    scene = Scene(seed)
    frames = explore(scene.jpeg, args.budget)
    summary = score(scene, frames)
    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        args.save.write_text(replay(seed, frames, summary))
    print(json.dumps(dict(seed=seed, **summary), allow_nan=False))


if __name__ == "__main__":
    main()
