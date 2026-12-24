"""Re-observe a hidden handle. Only the virtual sensor and viewer see the full scene."""
import json
import math
from pathlib import Path

from coordination.astra.perception import View, next_view
from coordination.astra.workspace import EDGE_MARGIN_MM, Workspace
from .scenario import PROFILE, observe


VIEWS = json.loads(Path(__file__).with_name("views-v1.json").read_text())
CASES = ("Rotated", "Still", "Removed")
TARGET = "Fork A"
PREVIEW = [-8, 0, 0]


def _change(objects, case):
    if case == "Removed":
        del objects[TARGET]
    elif case == "Rotated":
        fork = objects[TARGET]
        x, y, z = fork["b_mm"]
        dx, dy = fork["a_mm"][0]-x, fork["a_mm"][1]-y
        angle = math.radians(-20)
        c, s = math.cos(angle), math.sin(angle)
        fork["a_mm"] = [x+c*dx-s*dy, y+s*dx+c*dy, z]


def run_case(case):
    """Two initial views, then one observation per decision until resolved or out of views."""
    if case not in CASES:
        raise ValueError("Unknown simulation case")
    world = Workspace(PROFILE["workspace_id"], PROFILE["table_mm"])
    objects = {o["id"]: o.copy() for o in PROFILE["objects"]}
    candidates = [View(name, **pose, **PROFILE["camera"])
                  for name, pose in VIEWS["candidates"].items()]
    steps = []

    def take(view):
        now = 500 * len(steps)
        frame = observe(objects.values(), "sim-wrist-01", now, view.camera_mm, view.yaw_deg)
        world.observe(frame)
        step = world.snapshot(now)
        report = world.preview(TARGET, now, PREVIEW)
        decision = next_view(world, TARGET, now, candidates)
        # The comparison includes an evaluator-only reference, never stored in Workspace.
        steps.append(dict(step, camera=frame, optics=PROFILE["camera"], view=view.name,
                          footprint_mm=view.footprint(), reference=[o.copy() for o in objects.values()],
                          target=TARGET, preview_mm=PREVIEW, edge_margin_mm=EDGE_MARGIN_MM,
                          checks=report["checks"], projected_edge_mm=report["edge_mm"],
                          reason=decision.reason, request=decision.view.name if decision.view else None))
        return decision.view

    take(View("Survey", **VIEWS["survey"], **PROFILE["camera"]))
    _change(objects, case)
    requested = take(View("Close", **VIEWS["close"], **PROFILE["camera"]))
    while requested is not None:
        candidates.remove(requested)
        requested = take(requested)
    return world, steps


def comparison_html():
    data = {case: run_case(case)[1] for case in CASES}
    template = Path(__file__).with_name("replay.html").read_text()
    return (template.replace("Astra | Workspace replay", "Astra | Active perception")
            .replace("__WORKSPACE_JSON__", json.dumps(data, allow_nan=False).replace("<", "\\u003c")))
