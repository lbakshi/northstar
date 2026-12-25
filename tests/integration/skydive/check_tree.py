"""Opt-in signed-in Practice check. Only synthetic wrist images reach Astra."""

import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from adapters.skydive.astra_guard import Guard
from adapters.skydive.astra_model import decide
from adapters.skydive.astra_session import run_goal
from sim.so101.planning.paired_depth import triangulate
from sim.so101.planning.tree_rehearsal import TreeRehearsal


GOAL = ("Frame the entire miniature Christmas tree cutout in the wrist camera, including "
        "the top, both sides and trunk, or as much as possible. Keep the jaws fixed "
        "and avoid contact.")


def check_tree():
    arm = TreeRehearsal()
    start = arm.observe()
    poses = []
    fresh = []

    def log(text):
        print(text, file=sys.stderr, flush=True)

    def model(prompt, image, cancelled):
        state = json.loads(prompt.splitlines()[-1])
        sample = arm.observe()
        assert state["simulation"] and sample["motion_permitted"] is False
        assert sample["jpeg"] == image and sample["capture"] == state["observation"]["capture_ms"]
        if sample is not start:
            assert sample["row"][1][-1] == start["row"][1][-1]
            poses.append(dict(target=sample["row"][1], measured=sample["measured_deg"]))
        spatial = state["observation"]["relative_spatial_summary"]
        assert spatial["task_scene"]["clearance"] == "unknown"
        for option in spatial["framing"]["options"]:
            sweep = option["practice_sweep"]
            assert sweep["passed"] and sweep["capture_ms"] == sample["capture"]
        fresh.append(spatial["task_scene"]["matched_now"])
        return decide(prompt, image, cancelled)

    with Guard() as guard:
        result = run_goal(arm, GOAL, 6, guard, physical=False, model=model, announce=log)
    # Only now compare with the fixture. No reference outline or move script.
    scores = arm.scores
    log(f"Visibility (%) {[round(s['inside'] * 100, 3) for s in scores]}")
    assert abs(scores[0]["inside"] - .770022) < .00001
    assert result.outcome == "done" and 0 < result.moves == len(poses) <= 6, result
    assert scores[-1]["inside"] == 1 and scores[-1]["hidden"] == 0
    assert fresh[0] == 0 and fresh[-1] >= 8, fresh
    points = triangulate(start, arm.observe())
    error = np.abs(arm.target.distance_mm(points))
    assert len(error) >= 8 and np.mean(error <= 10) >= .8
    log(f"Final pair · {len(points)} points · {np.median(error):.2f} mm median absolute plane error")
    return poses


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    print(json.dumps(check_tree(), allow_nan=False))
