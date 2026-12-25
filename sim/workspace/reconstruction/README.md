# Watch Astra reconstruct a tabletop

Use the [vision environment](../../../adapters/vision/README.md#rehearse-without-a-device) from the repository root. The replay runs locally from one HTML file. All images are synthetic. No camera, server or controller is opened.

```sh
PY=adapters/vision/Saved/venv/bin/python
OUT=sim/workspace/Saved/reconstruction
"$PY" -B -m sim.workspace.reconstruction --seed 1 --wrist --save "$OUT/edge"
```

Open `edge/wrist.html` in a WebGL 2 browser. Select **Pause at milestones**, then press **Play** to advance to each stop. Drag the right view to orbit, zoom with the wheel or buttons and use **Reset view** to return. The left image always comes from the selected exposure. Compare **Aligned camera**, **Sparse points**, **Evidence colors** and **Evidence overlay**. The arrow keys and slider work in either direction. Without WebGL 2 the fallback draws a reduced set of points.

| Seed 1, wrist only | What to look for |
|---|---|
| 1 · 0 ms | An image, no geometry. |
| 2 · 250 ms | The lettered front and striped side meet at an angle. Drag across the corner. |
| 4 · 750 ms | Look past the striped edge at the purple object. Two shifted views now support part of its previously hidden front. |
| 8 · 1,750 ms | The earlier table and box remain as Astra looks higher. Orbit to see which pieces of the backdrop are still unknown. |

The edge cue uses only estimates. It fires when at least 100 new samples lie over 15% farther back along previously supported first-camera rays, binned in 4 × 4 pixels. Pose drift can trigger this heuristic. The [separate visibility test](../../../tests/vision/test_surface_replay.py) checks the seed 1 example against hidden geometry after capture.

## Compare the same layout

```sh
"$PY" -B -m sim.workspace.reconstruction --seed 3847057189 --save "$OUT"
"$PY" -B -m sim.workspace.reconstruction --seed 0 --count 2 --save "$OUT/additional"
"$PY" -B -m sim.workspace.reconstruction --seed 0 --challenge --save "$OUT"
```

- Omit the seed for a new layout. The default run makes independent wrist, intermittent drone, fixed pair and mixed surveys. Each starts empty. Change lenses, identities and arrival schedules with `--profile` and a local copy of the [camera profile](../camera-survey-v1.json). The renderer uses undistorted pinhole cameras. The estimator also accepts calibrated distortion.
- `--budget` limits wrist observations to 1–40, default 14. `--count` compares consecutive seeds. A run saves HTML for the first seed and Markdown and JSON results for every seed. Use separate output directories to retain prior runs. Generated files under `Saved` stay out of Git.
- `--challenge` uses the shared [review fixture](../README.md#check-conflicting-camera-views) with parallel panels. Compare `extra_error.html` and `scene_change.html` at images 3, 5 and 8. Both first flag the same patch. One preserves prior positions and restricts a source. The other waits through overlapping questions, then replaces old support. Also compare `wrist_error.html` and `stable.html`. See `challenges.md` and `challenges.json`.

## What enters the estimate

The [runner](./__init__.py) performs a causal replay of the [autonomous survey](../camera_survey.py). The existing explorer chooses each move from its sparse image map. It does not receive dense results. Retained optional snapshots enter in recorded order before the wrist, skipping rollbacks and ignored images. Each [update](../../../coordination/astra/surface_map.py) receives a lens and a single allowlisted snapshot. Only JPEG pixels, camera identity and timing, registration, sparse estimates, epoch and review evidence cross that boundary. No layout, route, robot state, simulator depth or reference pose enters matching.

X points right, Y down, Z forward in the first camera. One unit is the first registered baseline. It has no known physical scale or robot transform. A replay stores additions as little-endian XYZ, two tangent half-vectors (nine float32 values total) and RGBA bytes, with increasing IDs per epoch. It applies removals only through the selected frame. The view fits the first nonempty batch and stays fixed unless the user changes it. A new epoch clears image history, IDs, geometry and trust.

- Select a recent overlapping image by shared landmark IDs, visibility and parallax. Fresh matches constrain the disparity search. Rectification aligns the baseline even for vertical motion. Semi-global matching must agree in both directions to within one pixel. Reject weak texture, color mismatch, depth jumps and angles below the sparse mapper's minimum. Sample every two pixels. Each colored patch follows the local inverse-depth slope. There are no triangles connecting separate samples.
- The experimental limits include eight cached views, a 15 s reference horizon, a three-megapixel rectification workspace and 512 disparities. A duplicate image, a lost pose or an unavailable baseline adds nothing. Nearby estimates within 2.5% depth refresh support. Unseen patches remain in memory and turn stale after 3 s. The source pair, last supported time and support count belong to the current map.
- Disputes come from the shared reviewer. Keep the last map and pause fusion during open questions. Mark prior samples near reported landmarks within 8% image width and 7.5% depth. Only confirmed changes retire those regions when a fresh stereo pair succeeds. A prior confirmation releases the hold. Limited cameras cannot extend the surface or serve as references. Older snapshots only provide a global hold and approximate change pixels. Multiple pending groups can be hard to localize because the reviewer exposes targets for the oldest group.
- A missing patch can mean occlusion, low texture, weak overlap or a rejected match. Unknown space gives no clearance evidence. The output is a simulation experiment for inspecting perception. Live operation and portal integration remain separate work.

## Read the scores

[Scoring](evaluate.py) runs after the survey stops. It aligns the final epoch once using the origin and distance to the first registered wrist pair. The held-out camera is offset by (0.23, −0.17, 0) scene units from the origin. It samples every fourth pixel on each axis. The depth buffer keeps the nearest projected patch at each sample using a local parallelogram approximation, with search bounded to four sample cells. Sparse points each occupy one nearest sample.

Coverage counts visible reference pixels receiving an estimate. Accurate coverage also requires a Z error of at most 0.18 scene units. Median and P90 measure absolute camera-Z error over overlapping samples. Color error uses mean absolute RGB differences per sample. An incorrect foreground or an exposed background can yield a large error even for a genuine surface. The sparse comparison is especially sensitive to this effect. Missing pixels do not enter the error percentiles.

Projected area weights each sample by 16 Z² / (fx fy), using reference depth for supported area and predicted depth for false area in known gaps. The challenge panels have a full backdrop with no gap samples. Timings cover individual surface updates, excluding the sparse survey, rendering, serialization, browser and scoring. Memory reports peak retained NumPy payloads between updates, excluding Python objects, transient OpenCV buffers and the replay. These measurements cannot establish live throughput.

## Repeat the checks

```sh
"$PY" -B -m unittest discover -s tests/vision
sim/so101/Saved/venv/bin/python -B -m unittest discover -s tests/simulation
node sim/workspace/reconstruction/check-replay.cjs "$OUT"/{wrist,drone,fixed,mixed,stable,extra_error,wrist_error,scene_change}.html "$OUT/edge/wrist.html"
```

The full simulation suite uses its [own environment](../../so101/README.md). The optional browser check needs Playwright and its isolated Chromium headless shell (tested with Playwright 1.62.1). It uses offline contexts at 1360 and 390 px and rejects network requests. Run it on the examples above with successful translated pairs. The Python tests cover unregistered and empty runs separately.
