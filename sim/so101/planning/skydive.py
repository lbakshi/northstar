"""One offline SO-101 Practice preview for Skydive, with no command path."""

import base64
import json
import sys

import numpy as np

from ..practice import JOINTS
from ..twin.profile import model_angles_deg
from . import PROFILE, plan, run_scene
from .bench import Post, model_for, rollout


def preview(request):
    """Return a simulated route and sampled measured poses for one fixture."""
    if type(request) is not dict or not {"scene"} <= request.keys() <= {"scene", "goal_counts"}:
        raise ValueError("Expected a scene and optional goal_counts")
    scene = request["scene"]
    if type(scene) is not str or scene not in (*PROFILE["scenes"], *PROFILE["wrist"]["layouts_xy_mm"]):
        raise ValueError("Unknown Practice scene")
    has_counts = "goal_counts" in request
    counts = request.get("goal_counts")
    if has_counts:
        if scene not in PROFILE["scenes"]:
            raise ValueError("Wrist scenes have a fixed goal")
        if type(counts) is not list or len(counts) != 6 or any(type(n) is not int for n in counts):
            raise ValueError("Expected six integer goal counts")

    measurements = {}
    images = []

    def sample(model, data, phase):
        at_ms = round(data.time * 1000)
        if at_ms % 40 and phase not in ("start", "endpoint", "recheck"):
            return
        measurements[at_ms] = dict(
            at_ms=at_ms,
            measured_deg=np.degrees(data.qpos).round(5).tolist(),
            tool_mm=(data.site("gripperframe").xpos * 1000).round(3).tolist(),
            phase=phase,
        )

    def on_frame(frame):
        images.append(dict(at_ms=frame.at_ms, image="data:image/jpeg;base64," +
                           base64.b64encode(frame.jpeg).decode("ascii")))

    if scene in PROFILE["wrist"]["layouts_xy_mm"]:
        start = PROFILE["wrist"]["start_deg"]
        goal = PROFILE["wrist"]["goal_deg"]
        report = run_scene(scene, sample=sample, on_frame=on_frame)
    elif not has_counts:
        fixture = PROFILE["scenes"][scene]
        start, goal = fixture["start_deg"], fixture["goal_deg"]
        report = run_scene(scene, sample=sample)
    else:
        fixture = PROFILE["scenes"][scene]
        posts = [Post(**entry) for entry in fixture["posts"]]
        start = fixture["start_deg"]
        goal = model_angles_deg(model_for(posts), counts).tolist()
        report = plan(start, goal, posts)
        if report["reason"] == "planned":
            result = rollout(model_for(posts), report["route_deg"], sample=sample)
            report.update(reason=result["reason"], execution=result)
        report["scene"] = scene

    # The planning report's numeric sample count describes search work.
    search_samples = report.pop("samples", None)
    report.setdefault("posts", [])
    report.setdefault("direct_obstruction", None)
    report.setdefault("joints", JOINTS)
    report.setdefault("clearance_mm", PROFILE["clearance_mm"])
    report.update(start_deg=start, goal_deg=goal,
                  search_samples=search_samples,
                  samples=[measurements[ms] for ms in sorted(measurements)], images=images)
    return report


def main():
    try:
        payload = sys.stdin.read(4097)
        if len(payload) > 4096:
            raise ValueError("Practice request too large")
        request = json.loads(payload, parse_constant=lambda _: (_ for _ in ()).throw(
            ValueError("Invalid JSON number")))
        result = preview(request)
        print(json.dumps(result, allow_nan=False))
        return 0
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
        print(json.dumps({"error": str(error)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
