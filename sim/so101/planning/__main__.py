"""Compare direct and collision-aware SO-101 motion on an offline bench."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path

from . import PROFILE, run_scene


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    scenes = [*PROFILE["scenes"], *PROFILE["wrist"]["layouts_xy_mm"]]
    parser.add_argument("scene", choices=scenes, nargs="?", default="crossing")
    parser.add_argument("--max-nodes", type=int, default=160, help="0 checks only the direct path")
    parser.add_argument("--view", action="store_true", help="open a MuJoCo window during execution")
    parser.add_argument("--save", type=Path, metavar="DIRECTORY", help="save JSON and synthetic views")
    parser.add_argument("--pov", type=Path, metavar="FILE.gif", help="save a slow-motion wrist replay")
    args = parser.parse_args()
    if not 0 <= args.max_nodes <= 1000:
        parser.error("expected a search budget between 0 and 1000")
    replay = None
    if args.pov:
        if args.scene not in PROFILE["wrist"]["layouts_xy_mm"] or args.pov.suffix.lower() != ".gif":
            parser.error("--pov requires a wrist scene and a .gif path")
        from .replay import WristReplay
        replay = WristReplay()
        args.pov.parent.mkdir(parents=True, exist_ok=True)
    viewer = None
    if args.view:
        from .viewer import LiveView
        viewer = LiveView(f"Astra  /  SO-101  /  {args.scene}")
    if args.save:
        args.save.mkdir(parents=True, exist_ok=True)

    def on_frame(frame):
        if args.save:
            (args.save / f"{args.scene}-{frame.at_ms}.jpg").write_bytes(frame.jpeg)
        if viewer:
            viewer.wrist(frame)
        if replay:
            replay.observe(frame)

    def sample(model, data, phase):
        if viewer:
            viewer.sample(model, data, phase)
        if replay:
            replay.sample(model, data, phase)

    with viewer or nullcontext():
        report = run_scene(args.scene, max_nodes=args.max_nodes, sample=sample, on_frame=on_frame)
    if replay:
        replay.save(args.pov)
    output = json.dumps(report, allow_nan=False, indent=2)
    if args.save:
        (args.save / f"{args.scene}.json").write_text(output + "\n")
    print(output)
    return 0 if report["reason"] == "reached" else 1


if __name__ == "__main__":
    raise SystemExit(main())
