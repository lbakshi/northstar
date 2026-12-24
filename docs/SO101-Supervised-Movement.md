# One supervised SO-101 movement

**Start with an empty gripper, with every link independently supported.** This controller has only run offline. The arm [fell twice after losing torque](../ledger.md#so-101-box-3). If the fixture cannot catch the entire arm on power loss, stay offline. No live try has been approved by a previous session.

## Try it without a device

From the Northstar root with Python 3.11, run the default demonstration. It needs only the standard library.

```sh
python3 -B -m adapters.hardware.so101_motion
```

Look for `simulation: true`, two measured endpoints and `release: verified-off`. The [simulated bus](../sim/so101/serial_bus.py) generates all three. Simulation cannot create physical lessons or qualify a later trial. The existing [stationary reader](../adapters/hardware/README.md) stays read-only.

## Mac gripper startup from fresh feedback

The default Mac path blocks an unset goal on any joint. The separate `--measured-start` option covers **only the unloaded gripper**. The [saved-capture check](../adapters/hardware/README.md#check-a-previous-mac-startup-offline) can help distinguish this lock from a communication failure. Use the offline demonstration without a device.

```sh
python3.11 -B -m adapters.hardware.so101_motion demo --measured-start
```

The demo starts with six inactive zero targets. It simulates a restrained interruption and reports `startup` as `measured-gripper`. It creates no physical stop evidence. A `stop-tested` result applies to the simulated run alone.

**Physical retries remain paused.** The following describes the operator option for a future separately approved test under [the bench requirements](#at-the-bench). It is never part of Astra's JSON request. The operator would select `--measured-start` on the existing Mac adapter for a gripper `stop_test`. A wrist request is rejected before the port opens.

1. Require all six stationary with torque off. IDs 1–5 must have inactive zero goals and remain unchanged. ID 6 may have an unset goal or a valid retained goal within two counts. Stale targets, drift, nonzero goal times, configuration mismatches and bad telemetry stop the test. No command repairs these conditions automatically.
2. Check three six-joint sweeps before the operator challenge and three more afterward. Verify conservative settings by readback. The first position goal uses only the gripper position just measured, which must still match the approved origin. [A position write can energize a servo](https://github.com/iory/feetech-cli#torque), as observed in the Pi trial recorded in the [ledger](../ledger.md#so-101-startup-lock). Treat it as actuation. Never send an enable against zero. A missing acknowledgement or missing torque feedback stops the sequence without a fallback enable.
3. Require measured rest before the existing bounded ramp. Retain the ordinary tracking, stop, release and publication checks. Only ID 6 can receive writes. The other five joints receive reads during setup, motion and release.
4. After reviewing a successful physical interruption and verified release, a separately approved measured gripper step or return requires the latest local motion record to be that stop test. It must be on the same port, within five minutes of capture start, with the same six positions and RAM settings as the final release sweep. The next recorded motion attempt consumes eligibility, including cancellation or failure. Ordinary and measured stop records cannot substitute for each other. A matching port and counts cannot establish physical identity or continuous power. Any change to the assembly, power, support or workspace requires a new review.

In the synthetic bus at 2 ms per exchange, preflight reached the operator challenge in 36 ms. With immediate simulated consent the first measured goal was issued at 114 ms and the first travel increment at 428 ms, compared with 416 ms for a gripper already initialized under ordinary control. The extra 12 ms covers one six-motor feedback sweep. These are simulated timings for the default interruption request. Physical timing and Mac startup remain unverified.

## At the bench

1. Use [main tracking origin/main](SO101-Mac-Handoff.md#use-main-on-both-macs). Check the [reference and latest lessons](SO101-Mac-Handoff.md#start-a-physical-arm-session-offline) first. Confirm the original assembly, secure mount, independent support throughout the sweep, no load, clearance for both possible directions and slack leads. Keep hands clear and an independent power cutoff accessible. The operator must stay present. The firmware, USB link and host scheduler have no verified stop time.
2. After fresh read approval, [identify the specific port](../adapters/hardware/README.md#optional-board-inventory) and use the current Mac's pinned environment. Close other serial clients. Use a stationary `train` session to review all six positions, stored goals, speeds, limits and faults before the first powered trial. Preserve any mismatch. If a previous target is stale, **stop there**. Never use a torque command, calibration, or a saved pose to force agreement.
3. For a separately approved restrained interruption test, set `PORT` to the identified device path. The following is a template. Only the bench operator can confirm movement when the fresh readings appear.

```sh
PY=adapters/hardware/Saved/venv/bin/python
PORT=/dev/cu.REPLACE_WITH_CONFIRMED_PORT
"$PY" -B -m adapters.hardware.so101_motion live --port "$PORT" --supported --approve-read \
  --request '{"op":"stop_test","joint":"gripper","delta_deg":1.5}'
```

The flags attest to support and permission for this read. Before any write, the terminal shows the proposed action and counts. Enter the displayed one-time code within 30 seconds **only to approve that exact test**. Any other answer cancels. Never automate the answer. The controller repeats the preflight after approval. A positive offset means increasing encoder counts. Opening direction and millimeters of jaw travel still need independent measurement.

**Ctrl-C cancels the request.** The local loop stops sending goals and attempts to disable only the selected end joint. Keep clear. If movement is unexpected, the host stalls or release is unconfirmed, use the independent cutoff with the arm mechanically supported. Assume torque may remain on. Do not reach into the workspace or retry automatically. A program, serial adapter or power failure can prevent software cleanup.

### What to check before a return

The interruption test stops advancing the goal after about a third of the requested displacement. It observes the last small goal under power, then requests torque off. A pass requires measured rest for 200 ms and another 200 ms of checks after release. Review `stop_counts`, `stop_excursion_counts`, `stop_requested_s`, `stop_confirmed_s`, `peak_speed_raw`, `peak_100ms_counts_s`, temperature, current and the private timestamped trace. Confirmation time includes the observation window. Check actual motion and clearance independently. An encoder can miss a moving link, an impact or slip.

A successful interruption alone cannot clear the [bench pause](../ledger.md#so-101-next-checks). Review actual restrained stopping and the unexplained speed readings with the operator first. Investigate unexpected readings or drift. Check the publication receipt and [record additional findings](../adapters/hardware/README.md#save-astras-additional-findings).

Once those checks pass in the same setup, the operator can separately approve **one** relative position and return. Use the same port only after reconfirming it and permission for the new read. Each request gets a fresh terminal challenge.

```sh
"$PY" -B -m adapters.hardware.so101_motion live --port "$PORT" --supported --approve-read \
  --request '{"op":"request_position","joint":"gripper","offset_deg":1.5,"return_to_start":true}'
```

The controller checks for a local, intact successful stop trial on that joint since any failed or cancelled attempt. Repeat commissioning with separate approval after a setup change. The return targets this session's starting count from the measured outbound endpoint. Every session ends with torque off requested, including a successful step without a return. Holding at a position after release is unverified.

## Astra interface

Astra proposes one JSON request. The terminal owns consent. No model runs in the powered loop. Use `demo --request` for a simulation of the same packet path.

```sh
python3 -B -m adapters.hardware.so101_motion demo \
  --request '{"op":"request_step","joint":"wrist_roll","delta_deg":-1.5}'
```

The [request parser](../interfaces/commands/so101.py) accepts the three shapes above, either end joint and a signed 1–2° encoder offset. A position with `return_to_start: false` is a single step. No raw target, port, approval, extra fields or queue belongs in a request. Sign and extent refer to the saved 4,096-count frame, rounded toward zero. A wrist trial requires its own support, cable and stop checks. IDs 1–4 have no write path.

Read the JSON outcome, issues, endpoints, offset from start and release status before proposing any other action. Exit 0 means complete, 1 indicates an incomplete session and 3 means publication is pending even if movement succeeded. Check both outcome and publication. The port closes before the [paired publisher](../adapters/hardware/README.md#automatic-training-records) runs for completed, cancelled and failed sessions. Recover pending publication with `python3 -m adapters.hardware.so101 sync-lessons` without repeating motion. A crash or disk fault can leave only an incomplete capture. Inspect the private `motion-*` folder under ignored `adapters/hardware/Saved/observations/` and reconcile it before further trials.

## Limits of the controller

The [local supervisor](../adapters/hardware/so101_control.py) adapts the [rehearsal](../sim/so101/safety/README.md) to sequential feedback and a single finite request. These are proposed test bounds. They cannot establish the mechanical limits of this arm.

- Three sweeps before and after consent check IDs 1–6, saved configuration, torque off, rest, faults, goal gaps at most two counts and a five-count endpoint margin on the selected joint. The controller checks every addressed reply and requires the expected RAM state. An unset goal or excessive gap blocks ordinary motion, even on an idle joint. The [stationary reader](../adapters/hardware/README.md#later-with-supervision-and-independent-support) can still observe inactive zero goals. The measured gripper option and separate Pi trial have their own engagement rules.
- Only addressed [Feetech WRITE_DATA](https://files.seeedstudio.com/wiki/robotics/Actuator/feetech/Communication_Protocol_Manual.pdf) to [STS RAM registers](https://github.com/huggingface/lerobot/blob/v0.4.4/src/lerobot/motors/feetech/tables.py#L35-L87) is used. The controller sets torque limit 80/1000, speed setting 42 and acceleration 1 with readbacks. It requires zero goal time. Ordinary mode enables the selected motor only after these checks. Measured mode treats the first fresh position goal as engagement. Neither mode writes EEPROM, broadcasts, restores old goals or retries an uncertain write. The changed RAM settings can persist after the session.
- The smooth ramp permits up to two counts per goal change and five counts of tracking error. A leg has a 1.4 s ramp deadline and up to 600 ms to settle within two counts. The interruption window is 450 ms with at most two counts of observed excursion. Feedback older than 30 ms, a 10 ms packet timeout, unexpected motion on another axis, raw speed magnitude at least 200, current at least 100 raw, voltage outside 10.5–13 V, temperature outside 5–45 °C or change over 5 °C stop the trial. Thresholds have only been exercised synthetically. Host checks cannot interrupt a blocked operating system call.
- The bus model covers lag, quantization, packet errors and delays. It has no gravity, contact or payload model. Both [MuJoCo power-loss trials](../sim/so101/safety/README.md#what-happened-after-the-stop) hit the table. A camera-based reach would additionally need measured joint directions, jaw and tool geometry, a fixed camera reference and support for loaded stopping. Never send image pixels, simulator angles or a historical pose as a joint command.

## Box alignment without a camera

Run this optional synthetic exercise separately. It accepts no port, video or live input.

```sh
python3 -B -m sim.so101.box_alignment --angle-deg 3.1
```

The [scripted loop](../sim/so101/box_alignment.py) projects the two jaw tips and four corners of a centered lid into an ideal overhead view. It assumes wrist roll increases clockwise image angle. It checks whether the tips span the lid along their projected axis, then takes at most two simulated wrist steps on the packet bus. A second step depends on a newer view and a smaller error. A displaced center, repeated view, worsening error or controller fault stops the exercise. No step is attempted for a residual below 1° but above the 0.25° tolerance.

The [landmark reader](../interfaces/observations/so101_box.py) can measure one separate set of coordinates from a future vision client. This example uses invented pixels.

```sh
printf '%s\n' '{"arm_id":"so101-bench-01","captured_ms":100,"size_px":[640,480],"tips_px":[[245,240],[395,240]],"lid_px":[[265,210],[265,270],[375,270],[375,210]]}' | python3 -B -m interfaces.observations.so101_box
```

Use capture time in monotonic milliseconds and pixels from the upper left, right and down positive. Trace the lid perimeter in order, placing the intended opposing grip edges first–second and third–fourth. The output gives the signed clockwise angle from the tip axis to the line joining those edge midpoints, modulo 180°. Center error is the mean of the four corner coordinates minus the jaw midpoint. The span test is one-dimensional. The reader does no object detection or actuation. A single view cannot establish depth, clearance, contact, physical opening or a grasp.

## Pi cold-start interruption trial

This experimental path covers the single supported Northstar follower observed with six zero goals. It does not change Mac admission rules or qualify other powered trials. Treat a position command as immediate actuation. A [reported STS3215 test](https://github.com/iory/feetech-cli) observed torque enabling on a goal write. The Pi later observed engagement on ID 6. This does not establish behavior on every device.

Run from the matching checkout on the Pi, with pySerial 3.5, using the identified USB by-id path. The stop loop runs locally. SSH only carries operator interaction. Keep the mechanical restraint and independent cutoff in place even if SSH drops. No software stop time is guaranteed.

```sh
python3 -B -m adapters.hardware.so101_pi --port "$PORT"
```

The default Pi command reads 72 register images with no writes. It accepts zero goals only while the corresponding joints remain stationary with torque off, unchanged position and zero goal time. Other configuration, fault, limit and timing checks remain active. IDs 1–5 must retain zero goals. A nonzero gripper goal left after release must pass the ordinary saved limits and two-count tracking check. Do not cycle power to force eligibility.

For a separately approved interruption trial only, add `--stop-test` in an attended terminal. Review the fresh counts and press lowercase **g** once within 30 seconds to approve this single Pi trial. No Return is needed. Other keys cancel. Never automate this input. The Pi checks again after approval. Only ID 6 gets writes. After verifying conservative RAM settings it sends the freshly measured position as the first potentially powered goal. It never enables torque against a zero goal. If torque stays off it aborts without a fallback enable. Otherwise it requires stable feedback before starting the existing +1.5° interruption trial. This is a partial step without a return. The last gripper goal may persist after release. No automatic retry or publication. Inspect the Pi's private trace under `~/.local/state/northstar/` and physically verify release before proceeding. A missing or incomplete record means release is unknown.

### Pi gripper travel after a reviewed stop

The experimental Pi controller accepts one signed `--sweep-deg` value from 1 to 12 encoder degrees in magnitude, instead of `--stop-test`. The gripper is the only eligible joint. A single operator keypress covers the displayed envelope. The controller subdivides the leg into increments of at most 20 counts, checks settling at each endpoint, then releases. It does not automatically return or retry. Encoder degrees do not establish jaw travel or collision clearance.

The latest Pi trial must be a successful, reviewed restrained interruption with verified release on the same adapter and Pi boot within five minutes. The measured pose must still match. Every motion attempt consumes this eligibility. The 12° ceiling is a software constraint, not a verified physical capability. No larger sweep has been qualified. Keep the bench pause until the stopping and tracking failures are resolved.

During release a residual target mismatch still fails the trial. The Pi continues checking rest and torque feedback for the full release window if that mismatch is the only issue. It never treats a single torque flag as sustained release. A mismatch at startup continues to block writes.

### Gripper feedback pacing

Both controllers check fresh gripper feedback before changing a ramp target. Either a moving flag or nonzero speed pauses the ramp. If the jaw is already more than two counts behind, the controller also waits for measured progress. The same 100 ms clock covers both conditions. An admissible step requires both motion indicators clear, a smaller gap when progress was required, and a proposed target within five counts of the measured jaw. A wait never extends the 1.4 s leg deadline. Faults, cancellation, stale telemetry and existing limit violations still stop the trial.

The next segment starts from the measured position. If that position finished short, the ramp catches up to the last commanded target before issuing a new one. A return leg may deliberately change direction. Each endpoint still requires sustained rest within two counts.

Review `wait_for_rest`, `wait_for_feedback`, `gap_counts` and `wait_elapsed_s` in the private trace. A residual gripper gap over two counts during release fails the movement even if the controller separately verifies torque off. If cleanup also fails, the record keeps `first_failure` and reports the unconfirmed release. No retry or target synchronization occurs automatically.

### Stationary gripper recovery

A goal write can energize the servo. Do not run an unattended target-matching loop. The Pi observer always refreshes the software pose from stable encoder measurements. The separate `--check-sync` inspection is read-only. It checks a stationary, unloaded gripper with the previously verified low settings, no pending command, all six joints off, five inactive zero goals and an in-range gripper goal no more than five counts from its measured position. Ordinary motion admission still rejects gaps greater than two counts.

Only for an operator-attended recovery, `--sync-gripper` requests no travel. When already aligned it exits without writes. Otherwise it requires the same physical restraint, independent cutoff, clearance and fresh operator key as a stop trial. It repeats the stationary check and uses the fresh count once. Any mismatch or unexpected motion stops the trial. It verifies release separately and grants no stop qualification. Never retry automatically. This mode cannot clear the pause on loaded or multi-axis operation.
