"""Astra's simulation-only upright arm planner."""
from dataclasses import asdict

from coordination.astra.joint_route import find_route
from ..practice import JOINTS
from .bench import Bench, Post, PROFILE, model_for, rollout


def plan(start_deg, goal_deg, posts, *, max_nodes=160):
    """Search only the supplied estimate. No access to an independent test scene."""
    posts = tuple(posts)
    bench = Bench(posts)
    report = dict(simulation=True, motion_permitted=False, profile=PROFILE["id"],
                  arm_id=PROFILE["arm_id"], frame=PROFILE["frame"], joints=JOINTS,
                  clearance_mm=PROFILE["clearance_mm"], posts=[asdict(p) for p in posts],
                  route_deg=(), direct_obstruction=None, preflight=None, execution=None)
    for name, q in (("start", start_deg), ("goal", goal_deg)):
        if (not isinstance(q, (tuple, list)) or len(q) != 6 or
                any(type(n) not in (int, float) for n in q)):
            raise ValueError("Expected six numeric joint angles in degrees")
        collision = bench.obstruction(q, q)
        if collision:
            return dict(report, reason=f"blocked_{name}", obstruction=collision)
    report["direct_obstruction"] = bench.obstruction(start_deg, goal_deg)
    route = find_route(start_deg, goal_deg, bench.bounds, bench.clear, max_nodes=max_nodes)
    report["samples"] = bench.samples
    if not route:
        return dict(report, reason="search_exhausted")
    # The static path does not prove that the actuators will track it.
    check = rollout(bench.model, route, checker=bench)
    report["preflight"] = check
    if check["reason"] != "reached":
        return dict(report, reason="preflight_failed")
    return dict(report, reason="planned", route_deg=route)


def run_scene(name, *, max_nodes=160, sample=None, on_frame=None):
    if name in PROFILE["wrist"]["layouts_xy_mm"]:
        from .wrist import run_wrist
        return run_wrist(name, max_nodes=max_nodes, sample=sample, on_frame=on_frame)
    scene = PROFILE["scenes"][name]
    posts = [Post(**p) for p in scene["posts"]]
    report = plan(scene["start_deg"], scene["goal_deg"], posts, max_nodes=max_nodes)
    if report["reason"] == "planned":
        result = rollout(model_for(posts), report["route_deg"], sample=sample)
        report.update(reason=result["reason"], execution=result)
    return dict(report, scene=name)
