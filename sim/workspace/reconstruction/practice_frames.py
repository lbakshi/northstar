"""Emit synthetic SO-101 wrist exposures in simulation time order.

The optional reference is written separately after the run for offline scoring.
Only camera identity, timing and JPEG bytes go to stdout for reconstruction.
"""
import argparse
from base64 import b64encode
from dataclasses import asdict
import json
from pathlib import Path

from sim.so101.planning import run_scene
from sim.so101.planning.bench import at_start, model_for
from sim.so101.planning.wrist import WRIST, capture, optics


def positive_ms(value):
    milliseconds = int(value)
    if milliseconds <= 0:
        raise argparse.ArgumentTypeError("Sample interval must be positive")
    return milliseconds


def produce(scene, every_ms=None, reference=None):
    """Collect completed simulation images without passing simulator poses to the mapper."""
    decisions = {}
    sampled = {}
    reference_views = {}
    next_sample = every_ms

    def sample(model, data, phase):
        nonlocal next_sample
        ms = round(data.time * 1000)
        due = next_sample is not None and ms >= next_sample
        if due:
            next_sample = (ms // every_ms + 1) * every_ms
        if reference is not None and (phase in ("start", "recheck", "endpoint") or due):
            eye, axes = optics(data)
            reference_views[ms] = dict(at_ms=ms, eye_mm=eye.tolist(), axes=axes.tolist())
        if (phase == "endpoint" or due) and ms not in sampled and ms not in decisions:
            sampled[ms] = capture(model, data)

    def on_frame(frame):
        decisions[frame.at_ms] = frame

    report = run_scene(scene, on_frame=on_frame, sample=sample)
    images = sampled | decisions  # A planner decision wins over a sample at the same instant.
    if reference is not None:
        if 0 in images and 0 not in reference_views:
            # A stop before execution has no sample callback. Evaluate the
            # initial reading on an empty bench without consulting post placement.
            arm = at_start(model_for([]), report["views"][0]["measured_deg"])
            eye, axes = optics(arm.data)
            reference_views[0] = dict(at_ms=0, eye_mm=eye.tolist(), axes=axes.tolist())
        missing = images.keys() - reference_views.keys()
        if missing:
            raise RuntimeError(f"Missing simulator reference for image times {sorted(missing)}")
        reference.write_text(json.dumps(dict(reason=report["reason"],
                                            motion_permitted=report["motion_permitted"],
                                            simulation=report["simulation"],
                                            decisions=sorted(decisions),
                                            views=[reference_views[ms] for ms in sorted(images)]),
                                        allow_nan=False), encoding="utf-8")
    for ms in sorted(images):
        frame = images[ms]
        print(json.dumps(dict(camera=asdict(frame.camera), at_ms=frame.at_ms,
                              time_source=frame.time_source,
                              jpeg_base64=b64encode(frame.jpeg).decode("ascii"))), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", choices=sorted(WRIST["layouts_xy_mm"]))
    parser.add_argument("--every-ms", type=positive_ms)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    produce(args.scene, args.every_ms, args.reference)


if __name__ == "__main__":
    main()
