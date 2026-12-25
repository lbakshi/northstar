# Astra’s upright arm planner

From the repository root run `./sim/so101/practice setup` to install or refresh the [SO-101 environment](../README.md#start-here). Each following command starts a fresh offline simulation. No device or server is involved.

## Watch the wrist guide a move

For a browser preview, use [Skydive Practice](../../../adapters/skydive/README.md#practice-with-the-digital-twin). It shows measured poses every 40 ms plus endpoints and rechecks, with the moving wrist view and original decision images. The planner still checks dynamics every 2 ms.

```sh
./sim/so101/run-planner wrist --view
./sim/so101/run-planner wrist --save sim/so101/Saved/planning
./sim/so101/run-planner wrist --pov sim/so101/Saved/planning/wrist-pov.gif
```

Only `--view` opens a window. The optional viewer mirrors the moving arm and labels the latest decision image with its capture time. The image stays fixed until the next observation. Closing the viewer lets the headless check finish. If a scene stops before motion, the viewer stays closed. With `--save`, inspect the scene JSON and the JPEGs named by scene and simulation milliseconds. Repeating a run overwrites matching filenames.

Use `--pov` for a looping, half-speed view through the gripper camera. The replay pauses on the decision images and at the end. It samples measured poses every 40 ms and renders the additional frames after the simulation finishes. Those frames never reach the planner. A refusal before motion produces a still image. The yellow and dark shapes at the bottom are the jaws. The red disk is the post’s cap.

All four wrist layouts use the same arm start and goal. Pass the scene name as the first argument.

| Scene | Expected observation and result |
| --- | --- |
| `wrist` | A direct move would hit the post. The arm takes a detour, checks the post again and reaches the goal. |
| `wrist-clear` | Moving the post leaves the direct path clear. One leg suffices. |
| `wrist-hidden` | No visible marker. Astra requests another observation before moving. |
| `wrist-occluded` | A jaw hides part of the marker at the first waypoint. The second leg stays unexecuted. |

The [renderer](wrist.py) mounts the nominal [800 × 600 lens](../../../adapters/vision/wrist-v1.json) on the simulated gripper. MuJoCo rays see the table, jaws and a single upright post. A JPEG travels through the [camera exposure contract](../../../interfaces/observations/camera.py). The detector receives the image, capture time and measured joint angles. It projects the red cap onto its known 70 mm plane, checks for a complete 10 mm radius disk and estimates XY in the base frame. Only the simulator knows the actual placement. The planner adds 2 mm of uncertainty to the estimated radius and height. The post must remain visible and agree within 2 mm before another leg.

This fixture assumes one known-size marked object, fixed lighting, nominal optics and an otherwise empty table. It cannot recognize arbitrary clutter or establish free space from an image. A convincing wrong image can cause simulated contact. The [relative-scale workspace map](../../../adapters/vision/README.md#what-the-map-can-tell-astra) remains separate. Neither this projection nor the simplified camera housing establishes physical alignment.

The printed pattern is fixed to the table and cap so that features can be tracked as the camera moves. To compare with the independent mapper, pass the saved decision JPEGs as synthetic exposures in timestamp order to [VisualMap](../../../coordination/astra/visual_map.py), using the wrist lens and each view’s `at_ms` from the report. Its landmarks have relative scale only.

## Compare known obstacles

```sh
./sim/so101/run-planner crossing
./sim/so101/run-planner direct
./sim/so101/run-planner blocked
```

The first scene puts a post under the forearm’s path between two clear poses. Compare `direct_obstruction`, `route_deg` and the measured `execution.legs`. The second removes the post. The third blocks the goal and should exit 1 without execution. Add `--max-nodes 0` to test a direct path only.

## How the route is checked

- [Bench v1](bench-v1.json) uses upright base millimetres with X forward, Y left and Z up. Poses are degrees in shoulder pan, shoulder lift, elbow flex, wrist flex, wrist roll and jaw order. Use `plan(start_deg, goal_deg, posts)` with a list of `Post(x_mm, y_mm, radius_mm, height_mm)` estimates for other static layouts.
- [Astra](../../../coordination/astra/joint_route.py) tries a direct segment, trims feasible offsets and compares coordinated travel within each batch. If needed it grows search trees from both ends. An unchanged jaw target stays fixed. The search is deterministic and bounded. Exhaustion does not prove a route impossible.
- The [bench](bench.py) intersects model, actuator and assumed encoder limits. It samples each segment at most 0.4° of summed joint travel apart. A 5 mm MuJoCo contact margin on a private model rejects near contacts with the table, posts and other links. This check uses the model’s collision meshes and base proxies, with attached links excluded. Discrete checks do not prove continuous clearance.
- A second pass runs actuator dynamics, rechecking the next leg from the measured pose. Only a successful preflight yields a route. The independent execution uses the original contact margins. Both passes monitor every 2 ms step through settling, stop on contact, bad feedback or a range violation and require each joint within 0.25° and 1°/s. A failed pass stops the run. Times exclude planning and rendering.

Read `reason` and `execution.legs` to see how far the arm got. A proposed route can include unexecuted legs. Exit 0 means the goal was reached. Exit 1 reports a stopped run. The arm is unloaded. This simulation uses provisional joint alignment and produces no physical targets, clearance guarantee or training results.
