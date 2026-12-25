# SO-101 joint practice for Astra

Use the [upright SO-101](../skyarm/upstream/arm.xml) to practice moving each joint and coordinating poses. The simulator runs locally with no camera, hardware driver, Unreal project or model service. Astra 6.3 can drive it through a terminal or a persistent subprocess. This does not train a model or connect to a particular agent account.

## Start here

For a fresh Mac or Astra session, use the [Mac handoff](../../docs/SO101-Mac-Handoff.md) and [reviewed practice lessons](../../docs/SO101-Practice-Playbook.md). The simulator ignores hardware and local calibration. For physical measurements on the same arm, use the separate [read-only guide](../../adapters/hardware/README.md). Never pass simulator outputs to servos.

From the Northstar root, use Python 3.11 and run setup once per checkout. Setup installs MuJoCo 3.4.0, NumPy and Pillow in `sim/so101/Saved/venv` using pip. Rerun setup in an older environment to add JPEG support. The remaining commands run offline.

```sh
./sim/so101/practice setup
./sim/so101/practice demo
```

The demo moves one joint at a time, reaches high and low, then moves back to neutral under simulation. It prints one JSON result per exercise and stops if a pose misses or ends in contact. The starting posture is the model's zero pose. No physical calibration or previous robot state is loaded.

## Collision-aware motion

Use [Skydive Practice](../../adapters/skydive/README.md#practice-with-the-digital-twin) to check a target in the browser, compare the direct obstruction to the detour and inspect the simulated wrist view.

After setup, run `./sim/so101/run-planner crossing` for the forearm detour or `./sim/so101/run-planner wrist` for the [wrist-guided route](planning/README.md). The separate planner uses the same joint feedback and actuators on a private copy of the arm with a table, camera and obstacles.

## Practice with feedback

An ordinary session accepts only simulator commands. Start with `observe` and judge the actual readings. On a rejection, missed pose, contact, stale motion response or missing data, stop the exercise and report the evidence. The raw simulator remains open for inspection. Only the [coordinator](#coordinated-astra-practice) accepts the `predict` field and the `next`, `finish` and `stop` operations.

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
| `nudge` | Add degrees to the previous targets. A miss leaves those targets in place. Stop and inspect the discrepancy. |
| `reset` | Reinitialize the simulation instantly at time zero and include limits. Use `move` to practice an actual return. |

The joint names are `shoulder_pan`, `shoulder_lift`, `elbow_flex`, `wrist_flex`, `wrist_roll` and `gripper`. Gripper angle describes the moving jaw hinge in degrees. It does not measure jaw spacing. Use finite numbers within `limits_deg`, the intersection of the joint and actuator ranges rounded inward to 0.001°. Extra fields, unknown joints and invalid targets reject the entire command. An error response has `ok: false` and an `error` message. A subsequent observation can confirm the unchanged state.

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

## Coordinated Astra practice

The [Mac handoff](../../docs/SO101-Mac-Handoff.md) links the exact two playbooks from the completed run. They are available for reference without local run files. New scored runs still start with the common brief alone in P1. The coordinator reviews the new evidence before publishing each subsequent version.

Use `evaluate.py` with three fresh, independent `gpt-6.3-astra` sessions and a coordinator. This is measured in-context practice. It updates a shared playbook, leaves model weights unchanged and never connects to hardware. The coordinator alone reads the v1 manifest, launches each phase and reviews evidence. Keep workers out of this guide, the source, other channels, scores and future cases. The local client uses separate opaque channels in a trusted checkout. A shared filesystem is not an OS security boundary. Use restricted contexts and flag any prior access to reserved inputs as exposed.

1. Start on a clean simulator revision. Run setup, tests and demo above. Start three fresh sessions with no inherited conversation. Record the launcher-selected model and unique session identifiers from the host, not from worker self-reports. Put records keyed A, B and C in ignored `sim/so101/Saved/sessions.json`. Each value has this shape.

   ```json
   {"id":"<launcher session ID>","model":"gpt-6.3-astra","verified_by":"<launcher evidence>","settings":"<actual settings>","exposed":false}
   ```

2. Use a new run name and keep the phase command running. It prints one temporary channel per worker. Give each worker **only** its letter, its own channel and the instruction to run `python3 sim/so101/worker.py CHANNEL '{"op":"next"}'` from the repo root and follow [the returned brief](brief.md). Their first packet includes the identical approved playbook, if any. Each gets a separate Python process with one arm. Wait for all three to finish before sharing any findings.

   ```sh
   python=sim/so101/Saved/venv/bin/python
   runner=sim/so101/evaluate.py
   "$python" "$runner" trial1 init sim/so101/Saved/sessions.json
   "$python" "$runner" trial1 phase P1
   ```

3. Review each worker's events and lessons in `sim/so101/Saved/runs/trial1/`. Write a short v1 in `sim/so101/Saved/review1.md`. Assign each promising observation to a different worker to check on a new example. Publish only general procedures, supporting evidence and limitations. Retain contradictory evidence. Promote a lesson only after independent reproduction. Repeat with `review2.md` and freeze v2 before E. Issue the new channels each time. Do not give hints, scores or cross-worker feedback in E.

   ```sh
   "$python" "$runner" trial1 publish P2 sim/so101/Saved/review1.md
   "$python" "$runner" trial1 phase P2
   "$python" "$runner" trial1 publish E sim/so101/Saved/review2.md
   "$python" "$runner" trial1 phase E
   "$python" "$runner" trial1 report
   ```

The 15 + 15 practice and 20 reserved cases measure single-joint and full-pose accuracy (0.25° per joint), tool XYZ (5 mm Euclidean), lift-only height (2 mm) and evidence-backed stops followed by a clean reset. The motion budgets are 3, 4, 12, 8 and 0 respectively. Each case has 20 worker requests and 300 seconds after setup. The scorer checks restrictions throughout, counts rejected requests and samples contact and minimum site height during ramp and settling. Fixture failures and missing coverage cannot pass. A clean path does not establish real-world clearance.

The run folder holds `run.json`, the frozen brief and session records, playbooks, per-worker events and lessons, individual case records, `results.jsonl` and `report.md`. Keep these local. The report uses the longest intersection of three within-case request intervals for overlap. A correction means a requested motion beyond the first in a case. The rounds differ in difficulty. Do not infer a training effect from the counts.

If launch identity is unavailable, record all assignments with `"$python" "$runner" trial2 blocked "specific reason"`. If interrupted, stop the old phase processes before running `report` or resuming the same phase with the same revision and sessions. The coordinator preserves started cases as infrastructure errors and resumes only unstarted IDs on fresh channels. A worker timeout during a case is a failure. Absence before a case leaves it blocked. Never replay a request after losing a response. Use a new run name for further experiments. Keep the [physical restart checks](../../ledger.md#so-101-next-checks) open regardless of results.
