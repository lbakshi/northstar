"""Replay Astra's synthetic workspace or inspect a saved simulation timeline."""
import argparse
import json
from pathlib import Path

from coordination.astra.workspace import Workspace
from .active import comparison_html
from .scenario import PROFILE, simulate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--save", type=Path, metavar="DIR", help="write both local replays and the original map")
    mode.add_argument("--inspect", type=Path, metavar="FILE", help="load a saved map")
    parser.add_argument("--at-ms", type=int, help="inspect at or after the final simulation time")
    args = parser.parse_args()
    if args.inspect:
        if args.at_ms is None:
            parser.error("--inspect requires --at-ms")
        scene = Workspace.load(args.inspect, PROFILE["workspace_id"])
        print(json.dumps(scene.snapshot(args.at_ms), allow_nan=False))
        return
    if args.at_ms is not None:
        parser.error("--at-ms requires --inspect")
    scene, steps = simulate()
    if args.save:
        args.save.mkdir(parents=True, exist_ok=True)
        scene.save(args.save/"workspace-v1.json")
        template = Path(__file__).with_name("replay.html").read_text()
        data = json.dumps(steps, allow_nan=False).replace("<", "\\u003c")
        (args.save/"astra-replay.html").write_text(template.replace("__WORKSPACE_JSON__", data))
        (args.save/"astra-active.html").write_text(comparison_html())
    for step in steps:
        print(json.dumps(step, allow_nan=False))


if __name__ == "__main__":
    main()
