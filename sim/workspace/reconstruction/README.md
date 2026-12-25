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

## Replay the SO-101 Practice wrist

Use the [SO-101 simulator](../../so101/README.md) for capture and the [vision environment](../../../adapters/vision/README.md#rehearse-without-a-device) for reconstruction. Both used Python 3.11 in this checkout. Each keeps its own pinned NumPy. The vision worker needs only the [vision requirements](../../../adapters/vision/requirements.txt). No real camera, arm, browser session, server or network connection is needed.

Run from the repository root. The [capture command](practice_frames.py) keeps every decision JPEG and the actual end of each simulated leg. `--every-ms` requests intervening views at the first simulation step at or after each interval. Decision images win at equal times. Only synthetic camera data enters [reconstruction](practice.py).

```sh
OUT=sim/workspace/Saved/reconstruction/tracking
mkdir -p "$OUT/continuous" "$OUT/recovered"
for interval in 80 160
do
    if [ "$interval" = 80 ]; then folder=continuous; else folder=recovered; fi
    PYTHONPATH=. sim/so101/Saved/venv/bin/python -B sim/workspace/reconstruction/practice_frames.py \
        wrist --every-ms "$interval" > "$OUT/$folder/input.jsonl"
    adapters/vision/Saved/venv/bin/python -B -m sim.workspace.reconstruction.practice \
        --replay "$OUT/$folder/wrist.html" < "$OUT/$folder/input.jsonl"
done
```

- **Continuous** has 18 views, including samples every 80 ms, the 602 ms decision and the final 1,202 ms exposure. Watch the printed bench extend at 720, 800 and 880 ms. The last image repeats 1,200 ms, so it adds no independent depth.
- **Recovered** uses the original 160 ms intervals plus the endpoint. Turn on **Pause at milestones**. Steps 7 and 8 mark recovery at 800 and 960 ms. Use **Evidence colors** to distinguish new geometry from remembered patches and **Aligned camera** to follow the wrist. The two replays have different initial baselines.
- Substitute `wrist-occluded` to see the original stop at 602 ms. The capture never advances a stopped task. Omit `--every-ms` for just decision images and leg endpoints. Optional `--reference PATH` writes simulator camera poses to a separate file for scoring only. The [route tests](../../../tests/vision/test_practice_routes.py) compare positions and orientations after the final update using one initial baseline per run.

### How the wrist regains tracking

When the wrist turns away from the red cap, consecutive views can share many features but too few known 3D landmarks. On the original detour, the strongest single reference gave eight consistent landmarks at 800 ms. The pose solver needs at least twelve. Keeping the last map alone cannot give the new camera pose.

[Practice tracking](../../../coordination/astra/wrist_tracking.py) first uses the ordinary sparse mapper. Only an unregistered view with an existing map and no open review can request recovery.

1. Combine matches across recent keyframes. Count each landmark and each image feature once, dropping ambiguous associations. Fit the pose using the original reprojection and image spread checks.
2. If that fails, use matched image regions to guide optical flow between two earlier registered images and the new one. A projective transform only initializes the search. Require two-way corner tracking, triangulate temporary anchors from the earlier poses, then fit the current pose against those anchors. Require at least 18 pose inliers and agreement from at least three and at least half of the previous descriptor matches in that reference.
3. Both paths must triangulate at least 18 additional features before review. Dense geometry still requires independent two-way stereo. A failed recovery gives no pose and adds no depth. Temporary flow anchors never become surface patches.

These are experimental checks for a static textured scene. Simultaneous motion, repetitive patterns and missing overlap can still defeat registration. At 800 ms the 80 ms stream exceeded the [Practice portal worker](../../so101/planning/skydive.py) response limit of 2,000,000 bytes. The offline player reads its own data. The portal continues to consume decision snapshots only.

### Read one snapshot at a time

With the vision packages, pass each synthetic [Exposure](../../../interfaces/observations/camera.py) to one mapper per run.

```python
from sim.workspace.reconstruction.practice import PracticeSurfaces

mapper = PracticeSurfaces()
snapshot = mapper.update(frame)
```

The equivalent worker command is `adapters/vision/Saved/venv/bin/python -B -m sim.workspace.reconstruction.practice`. Send one JSON line per synthetic exposure with `camera` (dataclasses.asdict), `at_ms`, `time_source` ("synthetic") and `jpeg_base64`. Read one flushed JSON line per input. Neither interface reads a wall clock. Reject a failed worker's output and start a new instance on reset. Preserve the run identity outside the worker so a delayed previous response cannot replace a new scene.

| Snapshot fields | Meaning |
| --- | --- |
| `simulation`, `motion_permitted` | Always true and false respectively. |
| `vehicle_id`, `camera_id`, `calibration`, `at_ms` | Match these against the current image. One camera and calibration per run, strictly increasing simulation time. |
| `epoch`, `origin`, `frame`, `units`, `pose` | Origin identity and time, or null before initialization. Coordinates are `first_camera_right_down_forward` in `initial_baseline` units. The 3 × 4 pose maps the origin frame to this camera and is null without registration. Clear prior geometry across epochs. |
| `status`, `landmark_count`, `reason` | Sparse tracking status, retained landmarks and this step's surface result. A mapped image can still lack reliable depth. |
| `pending_change`, `disputed`, `disputed_count`, `stale`, `stale_count` | An open question sets the dispute flag even if it affects no existing patch. Disputed and stale counts can overlap. Both classes are withheld. |
| `patch_count`, `patches_b64` | Replace the entire visible set. Decode 40 bytes per supported patch in the layout below. This includes remembered evidence that remains fresh. An empty payload means unknown. |

Ordinary stereo uses the full rectified views. When a corner approaches the projection horizon or the full canvas is too large, at least six fresh landmarks must project safely inside both images. The experimental crop covers the 2nd to 98th percentiles of their projected coordinates plus 10% of the smaller image height. Both views still require a forward ray, normalized rectified Z of at least 0.35 and a valid texture neighborhood. The size, disparity, color, texture, parallax and reverse-match checks still apply. A missing window or rejected match adds nothing.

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
