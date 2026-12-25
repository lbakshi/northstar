# SO-101 wrist viewpoints

Give the Practice simulator a single proposed observation from the latest measured state on the one-post bench. Keep the task route stopped while evidence is missing.

## Python interface for Practice

```python
from sim.so101.planning.viewpoints import WristViewpoints

views = WristViewpoints(budget=4)  # one instance per simulated run
decision = views.observe(frame, measured_deg, at_ms, surface=None)
```

Pass each settled synthetic wrist `Exposure` with its own six measured joint angles in degrees and the matching integer simulation time in milliseconds. Include the initial observation. Use the [corresponding relative surface snapshot](../../ledger.md#practice-surface-handoff) when available. Reset on a new run. The caller owns the images, measured feedback, fixture and any separate simulation rollout.

The result is a JSON-compatible dictionary. `viewpoint_deg` is a proposed six-angle observation or null. `route_deg` contains the measured start and the proposed destination after a successful one-leg preflight, otherwise an empty list. `reason` describes the request or stop. `uncertainty_mm` concerns only the calibrated marker estimate and is null if unavailable. `measured_deg`, `at_ms`, `camera_id`, `vehicle_id` and `calibration` identify the paired input. `observations` and `budget` count decision images, including the first. `simulation` is true and `motion_permitted` is false throughout.

Use the [Practice worker](../../sim/so101/planning/skydive.py) decision images and matching entries in `report["views"]`. Timestamp mismatches, repeated frames, unpaired relative snapshots, invalid measurements and calls after exhausting the budget raise `ValueError`. A budget from 1 to 40 is explicit and never grows.

| Reason | Interpretation |
| --- | --- |
| `missing_surface` | Look for an overlapping baseline through unsupported image regions. |
| `check_disagreement` | Check a relative map conflict while the metric obstacle estimate agrees. |
| `reveal_marker` | The current partial cap still bounds the earlier center. Seek a complete image. |
| `need_observation`, `scene_changed` | The obstacle is unresolved. Keep the interrupted route stopped. |
| `clearance_unresolved`, `no_checked_view` | No observation route passed all checks. |
| `budget_exhausted`, `view_checked` | No further view proposed. The latter means the marker has a second angle when no surfaces are supplied, or sampled table directions have support. |

## Choosing an observation

The selector projects supported relative patches onto a 12 × 9 image grid. It only uses the resulting directions. A larger or smaller initial baseline cannot change obstacle dimensions. Missing and stale support leave gaps. The table plane, the red cap's dimensions and the measured wrist transform come from the [one-post fixture](../../sim/so101/planning/README.md#watch-the-wrist-guide-a-move). The selector never reads the layout or samples a future image.

The first complete cap provides the post estimate. A partial cap can justify an observation only if there was an earlier measurement. Each visible cap pixel constrains the center to a disk on the known plane. The selector intersects outer bounds for those disks with 0.1 mm of synthetic raster tolerance. The whole remaining box must fit within 2 mm of the earlier estimate. A complete cap that disagrees by more than 2 mm also stops selection. Neither case authorizes resuming a task.

The selector compares up to 80 local poses using offsets of 0° or ±5° in pan, lift, elbow and wrist flex. It keeps roll and jaw targets at measured values. It rejects out-of-range poses, projected cap samples behind the jaws or outside the image, fewer than 12 overlapping table samples and parallax at or below 1.5° from any accepted view. It favors broad overlap for scattered gaps. When the missing samples' center shifts by over a sixth of the normalized image, it favors a lateral view that centers those samples. A disagreement favors separated views with shared evidence. `expected_overlap` counts unsupported table samples expected to stay visible.

The top six candidates are eligible for a direct segment check against the padded estimate, including table and arm contacts. The [planner](../../sim/so101/planning/__init__.py) must also pass its independent dynamics preflight with `max_nodes=0`. A rejected proposal provides no route. The selector never calls the task executor. These samples and the 5 mm model margin cannot prove continuous clearance, arbitrary free space or physical arm alignment.

## Repeat the checks

From the repository root after [simulation setup](../../sim/so101/README.md#start-here), run the following command.

```sh
sim/so101/Saved/venv/bin/python -B -m unittest discover -s tests/simulation -p 'test_*viewpoint*.py'
```

The occlusion check first verifies the normal stop. A separate unpadded simulated arm starts at that measured waypoint, takes the proposed observation and captures the result at its own timestamp. Check the [results and limits](../../ledger.md#so-101-viewpoint-results) before interpreting any supported patches as an improvement.

## Scope and checks

- [x] Inspect the [bench and wrist projection](../../sim/so101/planning/README.md), [Practice](Skydive-Practice-Plan.md), [surface contract](../../sim/workspace/reconstruction/Practice-Plan.md) and [adaptive survey](../../ledger.md#adaptive-camera-angles).
- [x] Derive information needs from current images and optional relative evidence. Protect identity, time, geometry and explicit limits.
- [x] Rank distinct reachable wrist observations by projected visibility, baseline and overlap. Require the existing planner’s collision checks and dynamics preflight.
- [x] Test missing, occluded, inconsistent and unchanged scenes. Record actual measured observations and outcomes in an independent offline simulation.
- [x] Document limitations and checked revisions with a handoff in the playbook and ledger. Leave the two unfinished survey seeds visible.

## Open questions

None. General clutter, live interfaces, physical clearance and task execution are outside this fixture.
