# SO-101 joint practice for Astra

Use the [upright SO-101](../skyarm/upstream/arm.xml) to practice moving each joint and coordinating poses. The simulator runs locally with no camera, hardware driver, Unreal project or model service. Astra 6.3 can drive it through a terminal or a persistent subprocess. This does not train a model or connect to a particular agent account.

## Start here

From the Northstar root, use Python 3.11 and run setup once per checkout. Setup installs MuJoCo 3.4.0 and NumPy in `sim/so101/Saved/venv` using pip. The remaining commands run offline.

```sh
./sim/so101/practice setup
./sim/so101/practice demo
```

The demo moves one joint at a time, reaches high and low, then moves back to neutral under simulation. It prints one JSON result per exercise and stops if a pose misses or ends in contact. The starting posture is the model's zero pose. No physical calibration or previous robot state is loaded.

## Practice with feedback

Give an agent with shell access this exercise.

> Start `./sim/so101/practice session` and keep it running. Observe the initial pose. Move the simulated tool to 320 mm above the base within 2 mm using only joint angles and the returned tool position. After each reply, check tracking error and contacts before choosing the next small correction. Return all six targets to zero with a move. Report each measured height and any missed poses. Stay entirely in simulation.

Write one JSON object and a newline, flush, then read one response line. The simulator advances only during moves and keeps its state until reset or end of input. Each new process starts fresh. A scripted example is below.

```sh
./sim/so101/practice session <<'END'
{"op":"observe"}
{"op":"move","deg":{"shoulder_pan":-15,"shoulder_lift":-15,"elbow_flex":5,"wrist_flex":-10,"wrist_roll":25,"gripper":12}}
{"op":"nudge","deg":{"shoulder_lift":-2.35}}
{"op":"move","deg":{"shoulder_pan":0,"shoulder_lift":0,"elbow_flex":0,"wrist_flex":0,"wrist_roll":0,"gripper":0}}
END
```

In the verified example the first move put the tool at 308.532 mm. The shoulder adjustment brought it to 319.945 mm. That correction depends on the other joint angles. Try a different starting pose and use the new measurements.

| Operation | Effect |
| --- | --- |
| `observe` | Read measurements and model limits without advancing time. |
| `move` | Set absolute degree targets for the joints in `deg`. Omitted targets stay unchanged. |
| `nudge` | Add degrees to the previous targets. After a miss, use `move` with measured angles if you need a new starting target. |
| `reset` | Reinitialize the simulation instantly at time zero and include limits. Use `move` to practice an actual return. |

The joint names are `shoulder_pan`, `shoulder_lift`, `elbow_flex`, `wrist_flex`, `wrist_roll` and `gripper`. Gripper angle describes the moving jaw hinge in degrees. It does not measure jaw spacing. Use finite numbers within `limits_deg`, the intersection of the joint and actuator ranges rounded inward to 0.001°. Extra fields, unknown joints and invalid targets reject the entire command. An error response has `ok: false` and an `error` message. Correct it and continue the same session.

## Reading the result

- `ok` means the request was accepted. `reached` requires all six absolute tracking errors at or below 0.25° and all absolute speeds at or below 1°/s at the final sample. Check both. Targets follow a smooth ramp capped at 60°/s, followed by 0.3 simulated seconds to settle. The cap applies to the target trajectory.
- `target_deg`, `actual_deg`, `error_deg` (target minus measured) and `speed_deg_s` are keyed by joint name. `contacts` lists simulated body pairs touching at the final sample. It can miss brief contacts during motion.
- `tool_mm` gives the model's `gripperframe` site in world XYZ millimeters, with the origin at the fixed base, +X along the neutral reach, +Y to the left when facing +X and +Z up. `tool_quat_wxyz` rotates site axes into world axes. This site is fixed to the gripper body, so the jaw can move without shifting it appreciably.
- `time_s` is simulated time since reset. Successful readings identify `arm_id`, `model` and the `mujoco` version.

The model has gravity and self-contact but no tabletop, box, aircraft, cable routing or physical stop behavior. A step can stay inside the joint limits and still miss. For example, targeting 96° of elbow flexion from neutral brings the gripper into the shoulder. These simulation coordinates are unsuitable for replay on the physical arm. The [physical bench checks](../../ledger.md#so-101-next-checks) remain separate.

Run the regression checks from the repository root.

```sh
sim/so101/Saved/venv/bin/python -m unittest discover -s tests/simulation -v
```
