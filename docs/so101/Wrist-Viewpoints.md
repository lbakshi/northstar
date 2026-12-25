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

## Scope and checks

- [x] Inspect the [bench and wrist projection](../../sim/so101/planning/README.md), [Practice](Skydive-Practice-Plan.md), [surface contract](../../sim/workspace/reconstruction/Practice-Plan.md) and [adaptive survey](../../ledger.md#adaptive-camera-angles).
- [x] Derive information needs from current images and optional relative evidence. Protect identity, time, geometry and explicit limits.
- [x] Rank distinct reachable wrist observations by projected visibility, baseline and overlap. Require the existing planner’s collision checks and dynamics preflight.
- [ ] Test missing, occluded, inconsistent and unchanged scenes. Record actual measured observations and outcomes in an independent offline simulation.
- [ ] Document limitations and checked revisions with a handoff in the playbook and ledger. Leave the two unfinished survey seeds visible.

## Open questions

None. General clutter, live interfaces, physical clearance and task execution are outside this fixture.
