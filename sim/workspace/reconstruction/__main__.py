"""Reconstruct an unknown virtual scene from a new autonomous survey."""
import argparse
import json
from pathlib import Path
import re
import secrets

import numpy as np

from interfaces.observations.camera import Camera
from ..camera_survey import CHECKS, PROFILE_PATH, challenge, survey
from ..exploration_scene import Scene
from ..explore import DEFAULT_BUDGET
from . import reconstruct, replay
from .evaluate import PanelReference, evaluate
from .scene import Tabletop


def run(seed, setup, profile, budget, directory=None):
    if setup in CHECKS:
        scene = Scene(seed)
        frames, _ = challenge(scene, profile, setup, budget)
    else:
        scene = Tabletop(seed)
        frames = survey(scene, profile, profile["setups"][setup], budget)
    model, playback, times = reconstruct(profile, frames)
    if directory:
        (directory/f"{setup}.html").write_text(replay(seed, setup, playback), encoding="utf-8")

    # Hidden scene details are used only for scoring after the final frame.
    if setup in CHECKS:
        if setup == "scene_change" and len(frames) >= 3:
            scene = scene.shifted(*profile["check"]["shift_xy"])
        scene = PanelReference(scene)
    score = evaluate(scene, Camera(**profile["wrist"]), frames, model.supported)
    final = frames[-1]
    return dict(seed=seed, setup=setup, rig=profile["profile"], wrist=len(frames),
                inputs=len(frames)+sum(len(f.get("extra_views", [])) for f in frames),
                retained=len(playback), reason=final["survey"]["reason"],
                unresolved=final["review"]["unresolved"],
                supported_patches=int((~(model.stale | model.disputed)).sum()),
                retired=sum(len(f["remove"]) for f in playback),
                peak_retained_array_bytes=max(f["retained_bytes"] for f in playback),
                median_update_ms=float(np.median(times)), p90_update_ms=float(np.percentile(times, 90)),
                **score)


def comparison(results):
    """Keep sparse and surface results side by side without hiding incomplete runs."""
    lines = ["# Camera-only reconstruction · simulation", "",
             "Each pair compares textured surfaces / sparse points on the same images. "
             "Coverage counts visible samples in a withheld view. Median and P90 are absolute "
             "depth errors in scene units. Areas are projected square scene units. "
             "A dash indicates missing evidence or no gap samples.", ""]
    for seed in dict.fromkeys(r["seed"] for r in results):
        runs = [r for r in results if r["seed"] == seed]
        lines += [f"## Seed {seed}", "",
                  "| Setup | Coverage | Area | Median | P90 | False gap area |",
                  "|---|---:|---:|---:|---:|---:|"]
        for r in runs:
            def pair(key, fmt=".3f"):
                values = (r[model][key] for model in ("surface", "sparse"))
                return " / ".join(format(v, fmt) if v is not None else "—" for v in values)
            gap = pair("false_surface_area") if r["surface"].get("gap_pixels") else "—"
            lines.append(f"| {r['setup']} | {pair('coverage_fraction', '.1%')} | "
                         f"{pair('supported_area', '.2f')} | {pair('median_surface_error')} | "
                         f"{pair('p90_surface_error')} | {gap} |")
        lines += ["", "| Setup | Wrist / inputs | Update ms, median / P90 | Peak MiB | Retired | Stop |",
                  "|---|---:|---:|---:|---:|---|"]
        for r in runs:
            lines.append(f"| {r['setup']} | {r['wrist']} / {r['inputs']} | "
                         f"{r['median_update_ms']:.0f} / {r['p90_update_ms']:.0f} | "
                         f"{r['peak_retained_array_bytes']/2**20:.1f} | {r['retired']:,} | "
                         f"{r['reason'].replace('_', ' ')} |")
        lines.append("")
    lines.append("Timing covers surface updates. Memory counts retained arrays only. "
                 "The stop describes the explorer’s sparse coverage goal.")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, help="first layout, random by default")
    parser.add_argument("--count", type=int, default=1, help="consecutive layouts, save HTML for first only")
    parser.add_argument("--budget", type=int, default=DEFAULT_BUDGET, help="maximum wrist views")
    parser.add_argument("--save", type=Path, help="directory for offline HTML, Markdown and JSON")
    parser.add_argument("--profile", type=Path, default=PROFILE_PATH)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--wrist", action="store_true", help="run only the wrist baseline")
    group.add_argument("--challenge", action="store_true", help="use the shared review challenge panels")
    args = parser.parse_args()
    seed = secrets.randbits(32) if args.seed is None else args.seed
    if not 0 <= seed < 2**32 or args.count < 1 or not 1 <= args.budget <= 40:
        parser.error("expected an unsigned 32-bit seed, positive count and 1–40 wrist images")
    profile = json.loads(args.profile.read_text())
    setups = CHECKS if args.challenge else tuple(profile["setups"])
    if not args.challenge and any(name in CHECKS or not re.fullmatch(r"[A-Za-z0-9_-]+", name)
                                  for name in setups):
        parser.error("use simple setup names distinct from camera review cases")
    if args.wrist:
        setups = ("wrist",)
        profile["setups"]["wrist"] = []
    if args.save:
        args.save.mkdir(exist_ok=True, parents=True)
    results = []
    for i in range(args.count):
        for setup in setups:
            result = run((seed+i) % 2**32, setup, profile, args.budget, args.save if i == 0 else None)
            results.append(result)
            print(json.dumps(result, allow_nan=False), flush=True)
    if args.save:
        name = "challenges" if args.challenge else "comparison"
        (args.save/f"{name}.json").write_text(json.dumps(results, allow_nan=False, indent=2)+"\n")
        (args.save/f"{name}.md").write_text(comparison(results))


if __name__ == "__main__":
    main()
