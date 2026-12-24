"""Offline autonomous exploration. Only completed runs can be scored against geometry."""
import argparse
from dataclasses import asdict
import json
from math import hypot
from pathlib import Path
import secrets

import numpy as np

from adapters.vision.observer import paired, TEMPLATE
from coordination.astra.exploration import Explorer, STEPS, GOAL, GRID, CORE_GOAL
from coordination.astra.visual_map import VisualMap
from interfaces.observations.camera import Exposure
from .exploration_scene import Scene, LENS, TRAVEL, STEP, PROFILE


DEFAULT_BUDGET = 14
REASONS = {
    "seek_parallax": "Keep the most textured available edge in view and seek depth.",
    "extend_coverage": "Look for more 3D detail in sparsely mapped regions.",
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


def explore(capture, budget=DEFAULT_BUDGET):
    """Request exactly one JPEG per step. No seed, truth, labels or lookahead renders."""
    world = VisualMap()
    explorer = Explorer(TRAVEL, budget)
    frames = []
    x, y = 0, 0
    while True:
        jpeg = capture(x*STEP, y*STEP)
        frame = Exposure(LENS, len(frames)*PROFILE["interval_ms"], "synthetic", jpeg)
        state = paired(world, frame)
        choice = explorer.choose(frame, state)
        state["survey"] = dict(asdict(choice), slide_steps=[x, y])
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
    result = dict(profile=LENS.calibration, reason=final["survey"]["reason"], observations=len(frames),
                  route=[s["survey"]["direction"] for s in frames[:-1]],
                  cells=final["survey"]["cells"], core=final["survey"]["core"],
                  points=len(final["points"]), median_surface_error=None, p90_surface_error=None)
    if not final["points"] or final["epoch"] != 0:
        return result
    # The first registered pair defines the unit of the reconstructed cloud.
    first_pair = next(s for s in frames if s["status"] == "mapped")
    scale = STEP*hypot(*first_pair["survey"]["slide_steps"])
    errors = scene.distance(np.array(final["points"])[:, :3]*scale)
    result.update(median_surface_error=float(np.median(errors)),
                  p90_surface_error=float(np.percentile(errors, 90)))
    return result


def replay(seed, frames, summary):
    """Reuse the existing offline point-cloud viewer without touching the live interface."""
    snapshots = []
    for i, state in enumerate(frames):
        survey = state["survey"]
        action = f"Move {survey['direction']}" if survey["direction"] else "Stop"
        change = survey["cells"] - frames[i-1]["survey"]["cells"] if i else 0
        delta = f" ({change:+d})" if i else ""
        message = (f"{action} · {REASONS[survey['reason']]} "
                   f"Coverage {survey['cells']}/{GRID*GRID}{delta}, including {survey['core']} central. "
                   f"Goal {GOAL} total and {CORE_GOAL} central.")
        if not survey["direction"] and summary["median_surface_error"] is not None:
            message += (f" After stopping, the simulator measured a median distance to the nearest "
                        f"surface of {summary['median_surface_error']:.3f} scene units. "
                        f"One camera step spans {STEP} units.")
        snapshots.append(dict(state, view_advice=message))
    data = json.dumps(snapshots, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    return (TEMPLATE.replace("Astra / synthetic camera rehearsal", f"Astra / virtual exploration · seed {seed}")
            .replace("Suggested next observation", "Astra’s decision")
            .replace("/*DEMO_JSON*/null", data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, help="repeat a synthetic layout; default is a fresh one")
    parser.add_argument("--budget", type=int, default=DEFAULT_BUDGET, help="maximum observations, 1–40")
    parser.add_argument("--save", type=Path, metavar="HTML", help="optional standalone replay")
    args = parser.parse_args()
    seed = secrets.randbits(32) if args.seed is None else args.seed
    if not 0 <= seed < 2**32 or not 1 <= args.budget <= 40:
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
