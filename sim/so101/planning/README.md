# Astra’s upright arm planner

Use the [SO-101 environment](../README.md#start-here) from the repository root. Each command starts a new offline simulation. No device or server is involved.

```sh
sim/so101/Saved/venv/bin/python -B -m sim.so101.planning crossing
sim/so101/Saved/venv/bin/python -B -m sim.so101.planning direct
sim/so101/Saved/venv/bin/python -B -m sim.so101.planning blocked
```

The first scene puts a post under the forearm’s path between two clear poses. Compare `direct_obstruction`, `route_deg` and the measured `execution.legs`. The second removes the post. The third blocks the goal and should exit 1 without execution. Add `--max-nodes 0` to test a direct path only.

## How the route is checked

- [Bench v1](bench-v1.json) uses upright base millimetres with X forward, Y left and Z up. Poses are degrees in shoulder pan, shoulder lift, elbow flex, wrist flex, wrist roll and jaw order. Use `plan(start_deg, goal_deg, posts)` with a list of `Post(x_mm, y_mm, radius_mm, height_mm)` estimates for other static layouts.
- [Astra](../../../coordination/astra/joint_route.py) tries a direct segment, trims a feasible intermediate offset, then searches from both ends if necessary. An unchanged jaw target stays fixed. The search is deterministic and bounded. Exhaustion does not prove a route impossible.
- The [bench](bench.py) intersects model, actuator and assumed encoder limits. It samples each segment at most 0.4° of summed joint travel apart. A 5 mm MuJoCo contact margin on a private model rejects near contacts with the table, posts and other links. This check uses the model’s collision meshes and base proxies, with attached links excluded. Discrete checks do not prove continuous clearance.
- A second pass runs actuator dynamics, rechecking the next leg from the measured pose. Only a successful preflight yields a route. The independent execution uses the original contact margins. Both passes monitor every 2 ms step through settling, stop on contact, bad feedback or a range violation and require each joint within 0.25° and 1°/s. A failed pass stops the run. Times exclude planning and rendering.

The arm is unloaded. This is a simulation study with provisional joint alignment. No physical targets, clearance guarantee, or training results are produced.
