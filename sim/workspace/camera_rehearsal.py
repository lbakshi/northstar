"""Project a still life to JPEGs. Pass no geometry, labels, pose or depth to the mapper."""
from adapters.vision.observer import paired
from coordination.astra.visual_map import VisualMap
from interfaces.observations.camera import Camera, Exposure
from .camera_scene import WIDTH, HEIGHT, FOCAL, jpeg


def rehearse():
    world = VisualMap()
    frames = []
    views = [(0, 0, FOCAL, 0), (0, 5, FOCAL, 0), (.45, 0, FOCAL, 0),
             (.7, 0, FOCAL, 0), (.7, 0, FOCAL, .25), (.95, -3, 620, .25), (.45, 0, FOCAL, .25)]
    for n, (x, yaw, focal, shift) in enumerate(views):
        vehicle, name = ("sim-arm", "wrist") if focal == FOCAL else ("sim-scout", "FPV")
        lens = Camera(vehicle, name, "virtual pinhole", WIDTH, HEIGHT,
                      focal, focal, WIDTH/2, HEIGHT/2)
        image = jpeg(x, yaw_deg=yaw, focal=focal, plate_shift=shift)
        frames.append(paired(world, Exposure(lens, n*250, "synthetic", image)))
    return frames
