# Astra’s 3D workspace map

Explore an unfamiliar scene using only virtual camera images, or follow the [fork incident](../../ledger.md#cutlery-fall-and-self-assessment) as a synthetic example. Both exercises run offline with simulated views. Neither opens a device or sends commands.

## Check conflicting camera views

Watch the same apparent movement lead to two different decisions. Use the [vision environment](../../adapters/vision/README.md#rehearse-without-a-device) from the repository root.

```sh
adapters/vision/Saved/venv/bin/python -B -m sim.workspace.camera_survey --challenge --seed 0 --save sim/workspace/Saved/camera-checks
```

Open the saved replays locally. Use **Play**, **Previous**, **Next** or the arrow keys. Hide matches to see the input alone. Drag the 3D map to rotate it. Filled dots are features matched in this image. Outlines preserve earlier observations. Bright rings mark the earliest open group at its previous positions, projected into the current camera when possible. Crosses mark observed mismatches. A match in a held image can help estimate pose without updating the stored point.

| Replay | What to compare on seed 0 |
| --- | --- |
| `extra_error.html` | Image 3 raises a question about 75 landmarks. On image 5 the wrist supports the earlier locations of 57. Images 6 and 8 let the drone earn back the ability to add points. |
| `scene_change.html` | The same image 3. On image 5 the wrist now corroborates 57 changed positions. Other groups still need checks. |
| `wrist_error.html` | The wrist supplies the misleading view. A later drone view checks it. |
| `stable.html` | No injected change. Compare the map and number of views. |

Each run begins empty. The [fixture](camera-survey-v1.json) changes one foreground panel for one image or for every camera from wrist observation three onward. The simulator only gives Astra timestamped images and lens descriptions. It scores the final map against the applicable scene after the stop. The report records each event, the reporting camera, the checking observer, their timing and support. `unresolved` counts open groups. A coverage stop still requires an aligned, unrestricted wrist and no open groups.

### How Astra chooses another angle

Compare the same moving panel with and without a hard limit. In each directory open `scene_change.html`. The wrist count excludes optional camera images.

```sh
adapters/vision/Saved/venv/bin/python -B -m sim.workspace.camera_survey --challenge --seed 254893745 --budget 14 --save sim/workspace/Saved/angle-limit
adapters/vision/Saved/venv/bin/python -B -m sim.workspace.camera_survey --challenge --seed 254893745 --save sim/workspace/Saved/angle-recovery
```

At wrist image 14, three groups of landmarks still disagree. The longer run reaches 25 supported regions with no open groups at wrist image 30. The drone stays restricted despite the real shift. Reaching the coverage target does not establish that every camera judgment was correct. See [the comparison and remaining misses](../../ledger.md#adaptive-camera-angles).

1. Astra projects every open group into neighboring viewpoints. It favors steps that keep at least 12 stable landmarks in view for alignment, then those that can check more groups from a different position. It considers tentative new locations separately from the accepted map. The replay shows predicted overlap before the next image arrives.
2. A moving patch can dominate the matches. When fewer than two thirds support the estimated camera pose, Astra also tries a fit with at most three features per 0.1-wide bin in normalized image coordinates. The alternative needs at least six more inliers on this sample and must pass the alignment checks.
3. After a disagreement, Astra looks for missing areas that two overlapping views could cover. It requests one image and decides again from the result. Predictions use relative depths, the current pose estimate and previous visits. The simulator never previews a candidate view.

Automatic mode starts with 14 wrist images. A recheck earns one more image when the next view registers at a distinct recheck position and Astra had predicted enough stable points and overlap to test a group. Failed alignment and repeat checks at the same position earn nothing. At the limit after such a check, Astra can take one more view if the wrist is usable, all questions are settled, coverage sets a new record and an unvisited neighbor could add at least one region. Each continuation must qualify again. The ceiling is 40. An explicit `--budget` from 1 to 40 always takes precedence.

The JSON summary includes `automatic`, `image_limit`, `recheck_steps`, `cells_needed` and `core_needed`. Each entry in `open_groups` gives the minimum support and the best single-view counts for the old and changed positions. Those counts can come from different images. They never sum across views. Try seed `1457023112` for an incomplete example.

### How a camera earns trust

- **Unassessed** means the source has yet to register. **Usable** means the source may contribute to the map. Identity is the vehicle and camera pair. No camera has a permanent priority for resolving contradictions.
- **Checking** holds a questioned view. At least six matches must miss their projected positions by over four pixels. They must number at least 10% of accepted matches or include six shifts over eight pixels agreeing within two pixels of a common shift. Astra estimates the next pose from other features. It favors a step that keeps the disputed area visible with enough lateral separation.
- A later view needs more than 1.5° of parallax. Support must cover at least six landmarks and a quarter of the group, with at least twice the opposing support. Astra preserves earlier positions or replaces only the landmarks it can triangulate again. Unsettled groups block completion.
- A recently active second camera gets priority for up to 1.5 seconds. During that interval the reporting camera can establish movement with three separated views. Each new triangulation must also project within two pixels of the intermediate sighting. When alone or after that wait, the source can settle geometry from two views. It cannot restrict or restore its own camera.
- **Limited** means a different camera supported the earlier map. A view with its own open disagreement cannot disqualify another camera. New measurements from the contradicted camera cannot settle other questions or extend the map. Recovery requires two separated checks against another usable source with at least 18 matches and at most 5% strong rejections. A renewed disagreement restarts recovery. A single fixed camera repeating its image cannot pass both checks.

All thresholds are simulation heuristics. This is temporary map and camera memory for one run. No weights are trained. A disagreement may come from a moving object, a bad match or pose drift. Agreement can also be wrong. The tests assume textured surfaces and an initial overlapping pair. They do not verify physical scale, clearance or synchronization. See [results and limits](../../ledger.md#camera-disagreement-results).

## Compare optional cameras

Use the same [vision environment](../../adapters/vision/README.md#rehearse-without-a-device). Each setup starts with a new map on the same hidden layout. To repeat a case where an extra angle helped, run this from the repository root.

```sh
adapters/vision/Saved/venv/bin/python -B -m sim.workspace.camera_survey --seed 3847057189 --save sim/workspace/Saved/camera-surveys/comparison
```

Open `wrist.html`, `drone.html`, `fixed.html` or `mixed.html` in that directory. **Next** advances one image. Look at the vehicle and camera labels. The wrist chooses the next displacement. Each extra image shows how many landmarks matched and how many it added at that moment. Later evidence can retire points. A stationary repeat may match many points and add none.

- Omit `--seed` for a fresh scene. Use `--seed 3847057186 --count 16` to reproduce the [matched comparison](../../ledger.md#optional-camera-results). The command prints JSON per setup and seed. Only the first seed is saved as HTML when requested.
- `observations` counts wrist images. Subtract one for wrist steps. `--budget` limits wrist images, including the first. `images` also counts optional inputs. `registered` counts extra views retained as aligned, including views with unresolved matches. Inspect `optional_views` for camera IDs, times, outcomes, rejections and new point counts. `pending_change` blocks a successful stop even when coverage appears full.
- Pass `--profile PATH` with a copy of [the example profile](camera-survey-v1.json) to vary the rig. A setup names any list of sources, including an empty list. Each camera needs a unique vehicle and camera ID pair and its own intrinsics in pixels. Keep the same identity and calibration across changes of viewpoint. The wrist uses the provisional 53.5° field of view on the [virtual slide](survey-v1.json).
- In `views`, specify `xyz` in scene units and optional `yaw_deg`, `pitch_deg` and `roll_deg`. Positive yaw looks right and positive pitch looks down. The renderer supports undistorted pinholes, X and Y within ±4 units, Z within ±1.5 and angles within ±30°. These are fixture limits. A fixed view can list several wrist image numbers in `before`. For a moving camera, give successive poses distinct numbers. Gaps simulate missing feeds. Only the simulator reads these schedules and poses.

The [moving survey](camera_survey.py) waits for two registered wrist positions to define the map’s relative scale. It accepts extra images from the third wrist observation onward. The [loop](explore.py) also accepts an `optional(tick, at_ms)` callback returning any number of synthetic exposures since the last wrist image. It needs no list of expected cameras. It ignores late, duplicate, future and conflicting identities. A camera that lacks overlap supplies no new geometry. If the wrist cannot register after a batch, the loop discards that batch and retries the same wrist image against the earlier map.

The survey retains up to five recent keyframes per camera in one map, with a 15-second expiry. It prefers the same camera’s tracks and can match across cameras when needed. The regular observer keeps its existing shared window. The [stationary-wrist test](../../tests/vision/test_camera_survey.py) separately demonstrates that two separated, overlapping fixed cameras can initialize relative depth. Repeated images or a turn in place cannot. These experiments do not model physical arm reach, flight or live synchronization.

## Autonomous camera exploration

Start with the [vision environment](../../adapters/vision/README.md#rehearse-without-a-device). From the repository root run the survey with a fresh random layout and an empty map.

```sh
adapters/vision/Saved/venv/bin/python -B -m sim.workspace.explore --save sim/workspace/Saved/exploration.html
```

Open `sim/workspace/Saved/exploration.html` locally. **Next** shows the image that resulted from Astra’s previous decision. Toggle **Matched points** to examine the image or drag the cloud to see which points Astra remembers. The decision includes the change in supported regions since the last view. Regions can lose support as landmarks leave memory. The last frame adds the simulator’s independent accuracy check when a map exists.

The command prints a JSON summary including the seed, camera profile, route, stop reason and errors. Omit `--save` for JSON only. Use `--seed 2868598774` to repeat the [example run](../../ledger.md#autonomous-camera-exploration). Use `--budget 2` to try a short run. The [automatic limit](#how-astra-chooses-another-angle) starts at 14 images.

### How Astra chooses

1. The [scene](exploration_scene.py) varies the depths, positions, dimensions and textures of six overlapping panels in front of a background. The [virtual camera](survey-v1.json) faces forward on a two-axis slide. It starts at the center and can translate three steps either way on each axis. X points right, Y down and Z forward. Each requested step spans 0.5 scene units. The simulation clock advances 250 ms per image.
2. The [runner](explore.py) renders only the requested JPEG. The [explorer](../../coordination/astra/exploration.py) uses that image, its calibration, the [visual map](../../coordination/astra/visual_map.py) and its own step history. It receives no starting map, seed, object labels, supplied depth, true pose or previews. First it seeks a textured edge for an overlapping view. Then it estimates which direction can reveal more detail using the map’s pose, visible depths, weak regions and previous visits. Lost overlap prompts a return and a different choice where possible.
3. The initial image spans the central 4 × 4 cells of a 6 × 6 grid of viewing directions. A cell needs reconstructed points in at least three distinct 8 × 8 pixel bins projected into that first camera. Astra stops at 24 supported cells including 12 central ones, with a registered view and no pending change. A blank start, lost tracking, a map reset, exhausted viewpoints or an observation limit can end the run without reaching the goal.
4. Only after stopping, the simulator converts the final map from first-baseline units using the simulated distance between the first registered pair. It reports the median and 90th percentile of distances to the nearest finite surface in scene units. A wrong point can still be near another surface. This score cannot establish correspondence, map completeness or clearance.

This is a short, static, textured simulation. Astra uses no training or saved route. The coverage goal is an observation heuristic. The exercise does not model arm reach, flight, camera drift, real-time performance or safe motion. It runs offline and leaves the [seven-view camera regression](camera_rehearsal.py) and supplied-depth replays intact.

## Try the tabletop replays on the Mac

From the repository root with Python 3.11, run the following command. It prints nine JSON snapshots and writes three files under the ignored `Saved` directory. Running it again replaces the same three files.

```sh
python3.11 -B -m sim.workspace --save sim/workspace/Saved
```

## Active perception

Open `sim/workspace/Saved/astra-active.html` locally, or select **Active perception** in [Skydive’s local SO-101 Practice view](../../adapters/skydive/README.md#active-perception). Start with **Rotated**. Step forward once, then switch between **Camera** and **Full scene**.

- **Camera** shows the current synthetic depth detections projected into the image. The tines are visible, but the handle is missing.
- **Full scene** shows the simulator’s reference for the same timestamp. Drag Astra’s map or choose **Top** to compare the two from the same angle. The reference is for the viewer only.
- **Astra’s 3D map** keeps the last measured position of each end. Compare the remembered handle with the real position in the simulation. The preview is an 8 mm slide toward negative X. The object list shows the current estimate before the slide.

The first two views are fixed. After that [Astra](../../coordination/astra/perception.py) selects from [unused virtual views](views-v1.json) using the last measurements. It ranks coverage of missing ends first, then coverage of both ends together, then projected pixels per millimetre. For incomplete tracks it prefers a survey covering more of a nine-point table grid. Each selected view produces a new observation. The search ends when both ends are freshly observed with adequate quality or no useful view remains. A miss cannot establish that an object is gone.

| Hidden change | Result of the observation loop |
| --- | --- |
| Rotated | A 20° turn around the tines moves the handle outside the detail view. A wider view changes the predicted slide from 8 mm inside the edge to 2.5 mm over it. |
| Still | The detail view confirms both ends. The slide remains inside the 10 mm warning margin. |
| Removed | Both requested views miss. Astra retains the last measurements, labels the position unresolved and requests reobservation. |

The [simulation](active.py) supplies labelled points, known camera poses and discrete views. It does not infer depth from pixels, test arm reachability or plan camera motion. Each case has its own clock. The replay contains the simulator reference for comparison. Only sensor frames enter the map’s saved history. No preview issues a command or certifies clearance.

## Scripted replay

Open `sim/workspace/Saved/astra-replay.html` locally. Drag to rotate, select **Top** for a plan view or use the arrow keys to step through time. The blue area is the camera footprint at table height. An elevated point can project differently. The dashed perimeter marks the 10 mm warning margin. The orange fork outline shows a proposed translation. No proposal moves the fork.

| Step | Evidence to look for |
| --- | --- |
| 1–2 | The camera sees only the tines of Fork A. The remembered handle has 16 mm of clearance. A proposed 30 mm slide gives −14 mm and a request for another view. |
| 3 | A rotated view refreshes both ends. A slide toward the post could overlap it and the other fork. |
| 4–6 | Closing the jaws gives a candidate. A 48 mm rise with the duck supports a held estimate. The old fork observations become stale. |
| 7–9 | A 24 mm change relative to the closed jaws signals a slip. A wide view after release refreshes all five objects. |

Omit `--save` for JSON lines only. To inspect the saved evidence in a new process, supply a time on the **same simulation clock** at or after the last frame (4,200 ms). At 6,700 ms all five estimates are stale.

```sh
python3.11 -B -m sim.workspace --inspect sim/workspace/Saved/workspace-v1.json --at-ms 6700
python3.11 -B -m unittest discover -s tests/simulation -p 'test_workspace*.py'
```

## Use the map from Python

```python
from coordination.astra.workspace import Workspace
from sim.workspace.scenario import PROFILE, observe

world = Workspace(PROFILE["workspace_id"], PROFILE["table_mm"])
frame = observe(PROFILE["objects"], "sim-wrist-01", 0, [250, 170, 520], 0)
world.observe(frame)
report = world.preview("Fork A", 0, [-30, 0, 0])
assert report["edge_mm"] == -14 and not report["motion_permitted"]
```

- The [versioned table](table-v1.json) defines a 500 × 340 mm plane at Z = 0. X and Y increase from the origin along its sides. Each object uses a labelled line segment with a radius. For forks, A is the handle and B the tines.
- The [observation contract](../../interfaces/observations/workspace.py) accepts strictly ordered integer milliseconds, a workspace and vehicle ID, camera origin in table millimetres, a right-handed camera-to-table rotation and labelled depth points. Camera axes are right, down, forward. A missing endpoint is null. The [scenario](scenario.py) clips points to the virtual image. IDs, depth and camera poses are supplied. This exercise does not test pixel detection, objects blocking one another, mechanical contact or optical calibration.
- [Workspace](../../coordination/astra/workspace.py) registers each visible endpoint independently. `snapshot(at_ms)` reports the source and time of each end. An unseen end keeps the object in `incomplete` until both ends have been observed. Geometry from different times is a memory estimate. A changed or removed object may be elsewhere. The older end sets the age. Each end’s score halves every 2,000 ms and the lower score wins. The score is a recency heuristic. It has no probability calibration.
- `preview` checks a linear translation and optional Z rotation in degrees about a fixed pivot (default midpoint). It bounds swept segments in intervals of up to 10° with extra room for the arc. Signed edge distance includes the radius. Bounding boxes can overestimate overlaps. Only known objects participate. A lack of warnings never proves clearance.
- Grip estimates require a named target and jaws in fresh views with both endpoints and scores of at least 0.6. After an initial close candidate, both target ends and the jaws must rise at least 10 mm with positive table clearance. Relative endpoint drift over 6 mm or separation signals possible slip. Rotation can also cause that signal. Missing evidence resets the comparison. An open-jaw observation reports release, without verifying placement.
- `save` atomically replaces a versioned JSON timeline of numeric observations and labels. `Workspace.load(path, workspace_id)` revalidates and replays the frames. Retain the same workspace and forward-moving simulation clock to continue. Start a new map for a changed table or reset clock. Memory and replay time grow with the number of frames, so use short runs.

All thresholds are simulation assumptions. The tests also register views from one carrier and three separately identified scouts, including a changed camera pose. They do not test flight or control.
