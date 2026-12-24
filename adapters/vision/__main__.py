"""Compare a camera feed and Astra's local visual map, or write a synthetic rehearsal."""
import argparse
import json
from pathlib import Path
import sys
from threading import Thread

from interfaces.observations.camera import Camera
from .observer import HERE, TEMPLATE, Observer, from_scout, from_skydive, server


def load_camera(path, vehicle):
    camera = Camera(**json.loads(path.read_text()))
    if camera.vehicle_id != vehicle:
        raise ValueError("Unexpected vehicle in lens profile")
    return camera


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", type=Path, metavar="HTML", help="render only synthetic views")
    parser.add_argument("--skydive", action="store_true", help="poll an existing local /live feed")
    parser.add_argument("--wrist-profile", type=Path, help="override the nominal wrist intrinsics")
    parser.add_argument("--whoosh-stdin", type=Path, metavar="PROFILE",
                        help="read existing Whoosh observations from stdin with this lens profile")
    args = parser.parse_args()
    if args.demo:
        if args.skydive or args.whoosh_stdin or args.wrist_profile:
            parser.error("choose the offline demo or live sources")
        from sim.workspace.camera_rehearsal import rehearse
        frames = rehearse()
        data = json.dumps(frames, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
        args.demo.parent.mkdir(parents=True, exist_ok=True)
        args.demo.write_text(TEMPLATE.replace("/*DEMO_JSON*/null", data))
        for frame in frames:
            print(frame["at_ms"], frame["status"], len(frame["points"]), frame["action"])
        return
    if not args.skydive and not args.whoosh_stdin:
        parser.error("specify --demo HTML, --skydive or --whoosh-stdin PROFILE")
    if args.wrist_profile and not args.skydive:
        parser.error("--wrist-profile requires --skydive")

    observer = Observer()
    workers = [Thread(target=observer.run, daemon=True)]
    if args.skydive:
        wrist = load_camera(args.wrist_profile or HERE/"wrist-v1.json", "so101-bench-01")
        workers.append(Thread(target=from_skydive, args=(observer, wrist), daemon=True))
    if args.whoosh_stdin:
        scout = load_camera(args.whoosh_stdin, "whoosh-01")
        workers.append(Thread(target=from_scout, args=(observer, scout, sys.stdin), daemon=True))
    with server(observer) as host:
        for worker in workers:
            worker.start()
        print("Camera map at http://127.0.0.1:8766", flush=True)
        host.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, OSError) as exc:
        sys.exit(f"Camera map unavailable: {exc}")
    except KeyboardInterrupt:
        pass
