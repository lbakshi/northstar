"""Compare optional image sources against the same empty-start wrist survey."""
import argparse
import json
from pathlib import Path
import re
import secrets

from interfaces.observations.camera import Camera, Exposure
from .exploration_scene import Scene
from .explore import DEFAULT_BUDGET, explore, replay, score


PROFILE_PATH = Path(__file__).with_name("camera-survey-v1.json")


def survey(scene, profile, sources, budget=DEFAULT_BUDGET):
    """Keep mounts and availability in simulation. Only timed images enter explore()."""
    wrist = Camera(**profile["wrist"])
    identities = {(wrist.vehicle_id, wrist.camera_id)}
    schedule = {}
    for name in sources:
        source = profile["sources"][name]
        camera = Camera(**source["camera"])
        key = camera.vehicle_id, camera.camera_id
        if key in identities:
            raise ValueError("Duplicate camera identity in setup")
        identities.add(key)
        seen = set()
        for sample in source["views"]:
            pose = dict(sample)
            for tick in pose.pop("before"):
                if type(tick) is not int or not 3 <= tick <= 40 or tick in seen:
                    raise ValueError("Expected unique optional view numbers from 3 to 40 per source")
                seen.add(tick)
                schedule.setdefault(tick, []).append((camera, pose))

    def arrivals(tick, at_ms):
        for camera, pose in schedule.get(tick, ()):
            yield Exposure(camera, at_ms, "synthetic", scene.view(camera, **pose))

    def capture(x, y):
        return scene.view(wrist, (x, y, 0))

    return explore(capture, budget, lens=wrist, optional=arrivals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, default=PROFILE_PATH)
    parser.add_argument("--seed", type=int, help="first scene seed, random by default")
    parser.add_argument("--count", type=int, default=1, help="number of consecutive seeds")
    parser.add_argument("--budget", type=int, default=DEFAULT_BUDGET, help="maximum wrist images per setup")
    parser.add_argument("--save", type=Path, metavar="DIRECTORY", help="save a replay per setup for the first seed")
    args = parser.parse_args()
    seed = secrets.randbits(32) if args.seed is None else args.seed
    if not 0 <= seed < 2**32 or args.count < 1 or not 1 <= args.budget <= 40:
        parser.error("expected a 32-bit unsigned seed, positive count and 1–40 wrist images")
    profile = json.loads(args.profile.read_text())
    for offset in range(args.count):
        current = (seed + offset) % 2**32
        scene = Scene(current)
        for name, sources in profile["setups"].items():
            if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
                parser.error("use letters, digits, hyphens or underscores in setup names")
            frames = survey(scene, profile, sources, args.budget)
            result = score(scene, frames)
            print(json.dumps(dict(seed=current, rig=profile["profile"], setup=name, **result),
                             allow_nan=False), flush=True)
            if args.save and offset == 0:
                args.save.mkdir(parents=True, exist_ok=True)
                (args.save/f"{name}.html").write_text(replay(current, frames, result))


if __name__ == "__main__":
    main()
