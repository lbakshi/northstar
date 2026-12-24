# Astra’s 3D workspace map

Use this offline replay to follow the [fork incident](../../ledger.md#cutlery-fall-and-self-assessment) as a synthetic example. The script uses invented dimensions and views. It reads no camera, servo, Pi or Skydive data and has no command interface.

## Try it on the Mac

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
