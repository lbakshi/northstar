"""Compare direct and collision-aware SO-101 motion on an offline bench."""
import argparse
import json

from . import PROFILE, run_scene


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", choices=PROFILE["scenes"], nargs="?", default="crossing")
    parser.add_argument("--max-nodes", type=int, default=160, help="0 checks only the direct path")
    args = parser.parse_args()
    if not 0 <= args.max_nodes <= 1000:
        parser.error("expected a search budget between 0 and 1000")
    report = run_scene(args.scene, max_nodes=args.max_nodes)
    print(json.dumps(report, allow_nan=False, indent=2))
    return 0 if report["reason"] == "reached" else 1


if __name__ == "__main__":
    raise SystemExit(main())
