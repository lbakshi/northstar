"""Recompute view proposals in the MuJoCo environment using the browser evidence."""

from base64 import b64decode
import json
from math import hypot
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from interfaces.observations.camera import Exposure
from sim.so101.planning.bench import Post, at_start, execute, model_for
from sim.so101.planning.viewpoints import WristViewpoints
from sim.so101.planning.wrist import LENS, WRIST, capture, locate


def verify(run):
    scene = run["scene"]
    policy = WristViewpoints()
    for i, record in enumerate(run["frames"], start=1):
        ms, angles = record["at_ms"], record["measured_deg"]
        jpeg = b64decode(record["image"].split(",", 1)[1], validate=True)
        frame = Exposure(LENS, ms, "synthetic", jpeg)
        proposal = policy.observe(frame, angles, ms, surface=record["surface"])
        assert proposal == record["viewpoint"], (scene, ms, "proposal mismatch")
        assert proposal["simulation"] is True and proposal["motion_permitted"] is False
        assert proposal["observations"] == i and proposal["at_ms"] == ms
        assert proposal["measured_deg"] == angles
        route = proposal["route_deg"]
        if scene == "wrist-hidden":
            assert not route and proposal["reason"] == "need_observation"
        if not route:
            assert proposal["viewpoint_deg"] is None
            continue
        assert route == [angles, proposal["viewpoint_deg"]]

        # Score in a fresh simulator. Never supply the real post position to the selector.
        post = Post(*WRIST["layouts_xy_mm"][scene], WRIST["post_radius_mm"], WRIST["post_height_mm"])
        arm = at_start(model_for([post]), angles)
        arm.data.time = ms / 1000
        result = execute(arm, route)
        assert result["reason"] == "reached" and not result["contacts"], scene
        if scene == "wrist-occluded" and i == 2:
            # Only the observation is simulated. The interrupted task stays stopped.
            observation = capture(arm.model, arm.data)
            end = result["legs"][-1]
            estimate = locate(observation, end["measured_deg"], end["at_ms"])
            error = hypot(estimate.x_mm - post.x_mm, estimate.y_mm - post.y_mm)
            assert error <= WRIST["uncertainty_mm"], error
            print("Occluded marker visible from the proposed view at", end["at_ms"],
                  f"ms. Simulated position error {error:.2f} mm.")
            if os.environ.get("SKYDIVE_PRACTICE_SHOTS") == "1":
                output = ROOT / "adapters/skydive/Saved/integration"
                output.mkdir(parents=True, exist_ok=True)
                (output / "wrist-recovered.jpg").write_bytes(observation.jpeg)
    if scene == "wrist-occluded":
        assert route and proposal["reason"] == "reveal_marker"


if __name__ == "__main__":
    for run in json.load(sys.stdin):
        verify(run)
