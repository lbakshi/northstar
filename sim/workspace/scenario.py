"""Deterministic, synthetic tabletop views. No window, image files or motor interface."""
import json
import math
from pathlib import Path

from coordination.astra.workspace import EDGE_MARGIN_MM, Workspace
from interfaces.observations.workspace import FRAME


PROFILE = json.loads(Path(__file__).with_name("table-v1.json").read_text())


def observe(objects, vehicle_id, at_ms, camera_mm, yaw_deg, grasp=None):
    """Generate labelled pinhole depth samples. Clip each endpoint independently."""
    camera = PROFILE["camera"]
    focal = camera["focal_px"]
    width, height = camera["size_px"]
    angle = math.radians(yaw_deg)
    c, s = math.cos(angle), math.sin(angle)
    x, y, z = camera_mm

    def sample(p):
        dx, dy, depth = p[0]-x, p[1]-y, z-p[2]
        if depth <= 0:
            return None
        u = focal * (c*dx+s*dy) / depth
        v = focal * (s*dx-c*dy) / depth
        if abs(u) >= width/2 or abs(v) >= height/2:
            return None
        return [u*depth/focal, v*depth/focal, depth]

    detections = []
    for obj in objects:
        a, b = sample(obj["a_mm"]), sample(obj["b_mm"])
        if a is not None or b is not None:
            detections.append(dict(id=obj["id"], kind=obj["kind"], radius_mm=obj["radius_mm"],
                                   a_mm=a, b_mm=b, confidence=.96))
    return dict(workspace_id=PROFILE["workspace_id"], simulation=True, frame=FRAME,
                vehicle_id=vehicle_id, captured_ms=at_ms, camera_mm=camera_mm,
                camera_to_table=[[c, s, 0], [s, -c, 0], [0, 0, -1]],
                detections=detections, grasp=grasp)


def simulate():
    """Script the synthetic world. Only detections enter Astra's memory."""
    scene = Workspace(PROFILE["workspace_id"], PROFILE["table_mm"])
    objects = {o["id"]: o.copy() for o in PROFILE["objects"]}
    steps = []

    def take(t, camera, yaw, title, note, *, proposed=None, grasp=None):
        scene.observe(observe(objects.values(), "sim-wrist-01", t, camera, yaw, grasp))
        step = scene.snapshot(t)
        checks = []
        if proposed is not None:
            checks = scene.preview("Fork A", t, proposed)["checks"]
        # Table-plane footprint for the viewer only. Elevated objects project differently.
        w, h = PROFILE["camera"]["size_px"]
        x, y, z = camera
        k = z / (2 * PROFILE["camera"]["focal_px"])
        c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        footprint = [(x+k*(u*c+v*s), y+k*(u*s-v*c))
                     for u, v in [(-w, -h), (w, -h), (w, h), (-w, h)]]
        steps.append(dict(step, title=title, note=note, checks=checks, footprint_mm=footprint,
                          preview_mm=proposed, edge_margin_mm=EDGE_MARGIN_MM))

    take(0, [250, 170, 520], 0, "Survey the table",
         "A wide view locates both ends of each fork. Fork A’s handle is closest to the edge.")
    take(450, [190, 135, 108], 20, "The handle disappears",
         "Only the tines of Fork A are in view. A proposed 30 mm push to the left would take its remembered handle over the edge.",
         proposed=[-30, 0, 0])
    take(1100, [170, 145, 410], 90, "Check the other direction",
         "A turned camera sees both forks again. A 110 mm slide toward the post could hit it along the way.",
         proposed=[110, 0, 0])

    def grip(t, height, duck_z, title, note, *, closed=True):
        objects["Jaws"].update(a_mm=[355, 199, height], b_mm=[355, 251, height])
        objects["Duck"].update(a_mm=[355, 225, duck_z], b_mm=[355, 225, duck_z])
        take(t, [355, 225, height+170], -15, title, note,
             grasp=dict(target_id="Duck", gripper_id="Jaws", closed=closed))

    grip(1500, 24, 24, "Close around the duck",
         "The jaws surround the duck. Closure alone gives Astra a possible grasp.")
    grip(1900, 72, 72, "Verify the lift",
         "The duck and jaws rise 48 mm together. The duck clears the tabletop and retains its position between the jaws.")
    grip(3200, 86, 86, "Keep the earlier view",
         "The duck continues to move with the jaws. The fork estimates are now stale, so Astra needs a fresh view before relying on them.")
    grip(3450, 86, 62, "Detect a slip",
         "The duck drops 24 mm relative to the jaws while they remain closed. The map flags the change.")
    grip(3720, 86, 24, "Release",
         "The jaws open. The duck is back on the table. These scripted observations do not model impact or force.",
         closed=False)
    take(4200, [250, 170, 550], 180, "Refresh the map",
         "A wide view from a new orientation updates the same five IDs. Neither proposed fork move was executed.")
    return scene, steps
