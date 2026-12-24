# Observing the Northstar SO-101

Use this with the **same assembled follower** on Joshua's and Lakshya's Macs. The [Mac handoff](../../docs/SO101-Mac-Handoff.md) covers checkout and prior lessons. Run commands from the repository root with Python 3.11. The stationary `so101` adapter has no motion, torque, reset, calibration or register-write command. Follow [Autonomous operation](../../AGENTS.md#autonomous-operation) when working toward a task.

## Controller capabilities

| Interface | What the current implementation does |
| --- | --- |
| [Wrist scene](so101_wrist_scene.py) | Pairs a new frame with measured joint positions. Estimates camera and gripper geometry. Depth needs translated views and consistent bearings. |
| [Mac movement](so101_motion.py) | Accepts one unloaded wrist-roll or gripper request per invocation. Measured startup handles the gripper only. |
| [Pi adapter](so101_pi_read.py) | Selects the identified Waveshare device for the camera and telemetry tools. The Pi gripper controller and session client have been removed. |
| [Coordinated pulses](#coordinated-pulses) | Pi empty-arm group travel, measured release and optional camera checks. |
| [Coordinated hold](so101_hold.py) | Computes targets for multiple joints, monitors feedback and measures stopping. Has no motor write path. |

Inspect the deployed version before planning. Use the measured state to choose the next action. When adding a missing capability, test its expected response, stale feedback, cancellation and failure under the relevant load. Retain the controller's physical limits, independent cutoff, interlocks and fault handling. Verify the outcome with fresh telemetry and a new view before relying on it.

## Start offline

```sh
git rev-parse HEAD
python3 -m adapters.hardware.so101 reference
python3 -m unittest discover -s tests/hardware -v
```

The default command is `reference`. It checks the [saved calibration](../../docs/so101/northstar-2026-12-21.reference.json) against the [physical record](so101-northstar-v1.json) without reading a host cache or listing devices. Check for `historical-reference`, six joints, the same calibration and settings hashes on both Macs, and `motion_permitted: false`. Every `so101` command leaves motion disabled. An exit status of zero means the requested observation or comparison completed. It cannot establish safety.

### What Astra knows from this arm

| Physical evidence from 2026-12-21 | How to use it |
| --- | --- |
| The [hand sweep](../../ledger.md#so-101-follower-calibration) covered 2,586 samples per joint in 111.055 s. Saved limits sit 34 counts inside each observed end, or 57 for wrist roll. | Compare the six saved offsets and limits in the calibrated encoder frame. The observed extremes are outside the saved limits. Neither set gives physical clearance from a desk. |
| The supported empty gripper went 2090 → 2129 → 2091 with a maximum endpoint error of one count. | Evidence for one unloaded test only. Grip strength, jaw width, slip and payload remain unknown. |
| [Two torque releases](../../ledger.md#so-101-box-3) were followed by 423 counts of elbow travel and 137 counts of shoulder travel. The previous speed triggers were −200 and +200 in servo units. | A small requested step did not bound the fall. Retain the speed cutoff. Never replay a previous hold or use torque release as a proven controlled stop. |
| Historical shoulder and elbow goals were 110 and 270 counts below their resting positions. Temperature outliers were unresolved. | Check actual positions, goals and settings afresh. Preserve abnormal readings with timing. A zero speed sample cannot rule out earlier motion. |

The archived pre-calibration CSV is optional and stays local. On a machine that holds the original file, `python3 -m adapters.hardware.so101 audit-sweep /path/to/manual-travel.csv` verifies its checksum, time order, sample count and travel. Only that trace uses `(original + 85 − saved offset) mod 4096`. Never apply this conversion again to live counts. Every joint has 4,096 counts per servo revolution. Link directions, table-relative zeros and tool geometry remain unverified.

## Check a previous Mac startup offline

If Lakshya already has a saved run, he can leave the USB connection alone. In the checkout that recorded the attempt, choose the matching `capture.json` under `adapters/hardware/Saved/observations/` by its timestamp. Replace the example path below. This [file-only check](so101_startup_check.py) neither lists nor opens serial ports. It needs a regular capture file, not a symlink or a device path.

```sh
python3.11 -B -m adapters.hardware.so101_startup_check "path/to/capture.json"
```

| Status | Interpretation |
| --- | --- |
| `confirmed_unset_rejection` | The ordinary Mac controller recorded a matching inactive zero goal and rejected the request in preflight before any recorded write. |
| `stationary_unset_only` | The stationary observation found an unset target. It cannot establish why a motion request failed. |
| `no_unset_evidence` | The movement completed or the stationary observation had no unset goals. |
| `other_failure` | Check the first local error, including possible communication failures. |
| `incomplete_capture` | The record could not be validated. Check the file, timestamp and command type. No diagnosis is established. |

The result describes one historical record. It cannot authorize motion or verify current power, support or servo state. A missing stop test can block a request before capture begins. Use only the local terminal error in that case. Keep raw logs private.

The [Mac measured gripper demo](so101_motion.py) separately exercises a synthetic cold start. The ordinary lock stays in place. The first goal in a physical measured start could energize the gripper. This is never a connection check.

## Optional board inventory

This step needs only the USB board for a port to appear. It cannot check any motor. No need to assemble or move the arm for offline work. On each Mac, install the separate [pinned dependency](requirements.txt) once for USB work.

```sh
python3 -m venv adapters/hardware/Saved/venv
adapters/hardware/Saved/venv/bin/python -m pip install -r adapters/hardware/requirements.txt
adapters/hardware/Saved/venv/bin/python -m adapters.hardware.so101 ports
```

`ports` lists macOS USB callout candidates with vendor and product metadata. It never opens a port or probes a motor. Compare the lists before and after the board is connected. Other USB serial devices can also appear. If the operator cannot positively identify the board, stop. Never guess, auto-select a device or reuse another Mac's device path.

## Check all six connected motors

Use `diagnose` for **one local communication check** when a missing reply would stop `observe`. Leave the six motors connected. This is separate from Astra training. No movement, torque changes, calibration, retries, pose generation or publication.

1. On the Mac connected to the Waveshare, follow [Start offline](#start-offline) and [Optional board inventory](#optional-board-inventory). Identify the exact USB callout on this Mac. Close other serial clients. USB alone cannot power the servos.
2. The Mac diagnostic requires the original 12 V follower, secure mounting and support, clearance, the identified port and read permission. Supply flags only for conditions that are true. Opening a port can affect control lines.
3. From the repository root, replace the placeholder with the confirmed port. A successful diagnostic establishes communication only.

```sh
adapters/hardware/Saved/venv/bin/python -m adapters.hardware.so101 diagnose \
  --port /dev/cu.REPLACE_WITH_CONFIRMED_PORT --original-arm --supported --clear --approve-read
```

The command sends one addressed READ of registers 0–70 per ID, in order from 1 to 6 at 1 Mbit/s. The table shows volts, °C, raw current, position and stored goal in encoder counts, torque flag and fault byte. A blank is unknown. The private JSON file under `adapters/hardware/Saved/diagnostics/` includes the UTC start, elapsed nanoseconds, decoded fields including speed and moving flag, and per-ID issues. Voltage in JSON is in tenths of a volt. Add `--json` to print that format instead of the table. Keep raw results local.

| Result | How to interpret it |
| --- | --- |
| `read` | One decoded sample with no flagged differences. This cannot establish stable voltage under load or safe movement. |
| `review` | Decoded sample with a reference mismatch, state warning, unusual telemetry or target discrepancy. A zero goal has no tracking gap. One sample cannot confirm a startup rejection. |
| `silent` / `partial` | Zero bytes or an incomplete packet by timeout. Later IDs still get their turn. |
| `invalid_reply` / `status_error` / `invalid_data` | Rejected framing, ID, length, checksum, extra bytes, servo status or register data. Never treat the rejected bytes as another motor’s feedback. |
| `io_error` / `interrupted` | Lost transport, unsolicited input or operator stop. Remaining IDs show `not_attempted`. |

The temperature check uses each reported value independently. Warming and brief changes within the window are accepted. A reading below 5 °C or at least 60 °C fails immediately. Hardware faults still fail independently. The 60 °C software cutoff leaves 10 °C below the calibrated servo configuration’s 70 °C limit at register 13. The configuration fingerprint covers this byte.

The diagnostic flags values outside the controller’s 10.5–13.0 V or 5 °C to below 60 °C checks, raw current of 100 or more, and any nonzero goal gap for review. These are screening rules. Do not use them to set the supply. A 6/6 count includes `review` rows. Exit 0 means six `read` rows, 1 means review or failure, and 130 means interruption during the scan.

**If all six are silent**, there is no measured motor voltage. Check the shared power and data path before investigating startup. If some reply, note exactly which IDs responded and the first change along the chain. This alone cannot distinguish a cable failure from a servo or supply issue. Share only the revision, ID outcomes and a redacted issue summary. The [stationary reader](#stationary-observations) stops at the first problem.

## Stationary observations

The Mac commands below take the selected port and explicit attestations of support and read permission. Verify the device, workspace and actual setup before supplying those flags. Keep other serial clients closed. Opening the port can affect [RTS and DTR lines](https://pyserial.readthedocs.io/en/latest/pyserial_api.html#serial.Serial.open) even though software requests both low.

For **Astra training**, the following template takes one stationary reading session and automatically shares its findings. For a private diagnostic only, replace `train` with `observe`. Replace the placeholder with this Mac's identified port. The flags record the operator's confirmation. They cannot sense support or grant permission.

```sh
adapters/hardware/Saved/venv/bin/python -m adapters.hardware.so101 train \
  --port /dev/cu.REPLACE_WITH_CONFIRMED_PORT --supported --approve-read
```

The [transport](so101_read.py) sends only addressed [Feetech READ packets](https://files.seeedstudio.com/wiki/robotics/Actuator/feetech/Communication_Protocol_Manual.pdf) at 1 Mbit/s to IDs 1–6, in order, for three rounds. It reads [STS registers 0–70](https://github.com/huggingface/lerobot/blob/v0.4.4/src/lerobot/motors/feetech/tables.py#L37-L87) with [signed offsets and speeds](https://github.com/pollen-robotics/rustypot/blob/develop/src/servo/feetech/sts3215.rs#L97-L138). The host records UTC start and monotonic elapsed nanoseconds at receipt. Samples are sequential. No claim of simultaneous measurement or sustained rest.

- A packet error, mismatched ID, model, firmware, mode, baud, offset, limits or other saved configuration stops the read. The settings hash covers bytes 7–8, 13–30 and 34–39 in that order from the original backup. These bytes matched all six motors. No serial number is needed or recorded.
- Unexpected torque, unlocked configuration, pending write, fault, movement, nonzero speed, out-of-limit position or out-of-range nonzero goal, or changing RAM settings stop the read. Preserve any partial capture and investigate. Never force a match by writing settings.
- On this calibrated arm, a zero goal can mean **unset** at startup. Each such joint must have zero goal time, torque off and an unchanged, valid position across all three sweeps. The raw goal stays zero. The summary lists any affected joints in `review.unset_goals` and uses `null` for their tracking gaps, including in comparisons. A gap of zero is reserved for a measured match to a real goal. This observation never enables torque or repairs a target.
- Each read saves its own `capture.json` under ignored `adapters/hardware/Saved/observations/`. A complete read also saves `pose.json`. Check `issues`, the review lists, raw voltage in decivolts, temperature in °C and current in servo units. Investigate every goal gap and nonzero spread. No threshold for acceptable physical variation has been established.

## Automatic training records

Use `train` for every approved stationary Astra session on this arm. It runs the same stationary checks as `observe`. The separate `so101_motion live` path records its own preflight and supervised outcomes through this same publisher, including cancelled and failed attempts. Raw movement traces stay local. No stationary command actuates motors. A stationary session begins once the selected port opens. Missing permissions or a failure to open the port cannot establish any physical finding.

1. The adapter closes the serial port and saves local evidence. Each training folder also gets a `training.json` containing the capture checksum, checkout revision and derived lesson. Ordinary `observe`, board inventory, simulation and offline analysis never queue lessons.
2. The [formatter](so101_evidence.py) derives coverage, outcome, signed goal gaps (stored goal minus median position in encoder counts), variation, limits of the evidence and a follow-up check. A stopped or interrupted read retains available coverage and a bounded reason. No raw targets, samples, port paths or exception text go into generated notes.
3. The [publisher](so101_publish.py) checks the tracked Northstar branch, fetches the latest remote commit and prepares an isolated checkout. It appends linked entries to the [ledger](../../ledger.md) and [physical session lessons](../../docs/SO101-Practice-Playbook.md#physical-session-lessons), checks the two paths and pushes them together. Existing local commits, edits, private captures and frozen simulation playbooks stay outside that commit.
4. A confirmed result has `publication.state` set to `published`, a session ID and a verified commit. A stopped read still exits with status 1 even if publication succeeded. A clean, compatible checkout fast-forwards. If `checkout_current` is false, preserve any local work before pulling. On the other Mac, run `git status -sb` and `git pull --ff-only` on `main`.

For automatic publication each Mac needs a Git identity, noninteractive push access to `main` and matching fetch and push URLs for `lbakshi/northstar` on GitHub over HTTPS or SSH. Use [main tracking origin/main](../../docs/SO101-Mac-Handoff.md#use-main-on-both-macs). Other branches, detached checkouts and rejected pushes leave records pending locally. Keep the original checkout for recovery.

### Save Astra’s additional findings

Astra reviews the session before ending it. If there is more to learn than the automatic measurements show, Astra records the observed setup, finding, limitation and next check with the session ID printed by `train`. Include unsuccessful attempts, operator corrections and contrary evidence. This adds a linked follow-up in both documents. No device is opened. A correction gets its own entry and preserves the original.

```sh
python3 -m adapters.hardware.so101 record-lesson SESSION_ID < adapters/hardware/Saved/reviewed-finding.json
```

The input is a single JSON object on standard input with exactly four short plain-text strings. Each field has a 320-character limit. Use the following as a format guide only. If a file is needed, keep it under ignored `Saved/`. Only submit information suitable for GitHub. Validation rejects links, paths and common credential patterns but cannot judge the meaning of prose. Never include secrets, a transcript, raw readings, personal details, motion commands or safety approvals.

```json
{
  "setup": "Describe the support and what changed since the last read.",
  "finding": "Report the measured result and the correction or unresolved issue.",
  "limitation": "Explain what the evidence cannot establish.",
  "next_check": "Identify a specific comparison or verification still needed."
}
```

### Recover a pending update

A pending publication exits with status 3. Read the issues and keep the local training folder. If another Mac publishes first, the adapter rebuilds the update once against the new remote revision. A second conflict, network failure, permission problem or unexpected destination leaves the entry pending. The next training session retries pending entries automatically. To retry immediately after resolving the cause, run this on the Mac that captured the session.

```sh
python3 -m adapters.hardware.so101 sync-lessons
```

This command performs no hardware I/O. It retries only marked training sessions and reviewed follow-ups. It verifies the saved capture and recomputes the lesson before publishing. A local `.published` receipt records confirmation. A lost confirmation can be recovered without duplicating either entry. A conflicting or one-sided entry needs reconciliation. Preserve the upstream history, local evidence and corrections. Never force-push or repeat a physical test to recover a missing note. An `up-to-date` result means there was no pending work on this Mac.

## Compare and share a lesson

Use the same independently supported pose and fixture on both Macs. Describe the setup, power-cycle history and any changes before interpreting differences. Repositioning, load, timing and the host can all vary. Automatic records cover the findings. For a detailed offline comparison, share a separately reviewed `pose.json` only when needed.

```sh
python3 -m adapters.hardware.so101 summarize /path/to/capture.json
python3 -m adapters.hardware.so101 compare /path/to/first-pose.json /path/to/second-pose.json
```

Both commands work offline. Either input to `compare` can be a complete capture or a checked summary. A summary cannot prove who made the measurement. Look for different UTC times, elapsed seconds between records, each second median minus first median, both spreads, both goal gaps and changed RAM settings. `historical_only` always remains true. Even zero differences cannot establish motion repeatability or prove which arm was connected.

For this optional comparison, give each reviewed summary a new dated filename under `docs/so101/`. Add a link and the supported setup, revision, outcome, anomalies, limits and next owner to the [ledger](../../ledger.md) and [Mac handoff](../../docs/SO101-Mac-Handoff.md). Preserve contradictory evidence. Keep host paths, raw samples, recordings and credentials out of Git. Keep the existing calibration and historical profile unchanged. Version any reviewed corrections separately. Never install a saved pose as a target.

## Pi camera and passive pose

On the paired Pi, run `python3 -B -m adapters.hardware.so101_observe --port "$PORT"` with the identified USB by-id path and the Pi controller dependencies. This captures a private still with three rounds of six joint reads on each side. The camera window brackets the camera command, not the exact exposure. Samples cannot detect motion that starts and ends between observations. Raw data stays under `~/.local/state/northstar/observation-*`.

The planning origin is recomputed from the latest observed encoder counts. Faults, changing settings, unstable readings or mismatched calibration suppress the origin. Stored targets remain separate. A zero goal is classified as unset for this calibrated arm. Stale targets remain visible even with a usable pose. No observation clears a motion fault or authorizes movement. Verify that the jaws and task are visible before using the image for planning.

## Six-joint hold controller

[Hold](so101_hold.py) is a target generator with no motor write path. Its only CLI takes `--port` for a passive 40-sweep preview. The preview reports goal mismatches in the saved encoder frame. Never replay that vector. Writing a position can energize a servo.

The control loop requires explicit per-axis drive settings and immediate feedback from an independently established powered hold. No limits for loaded operation have been qualified. The loop checks addressed feedback for every joint, increments each participating target by at most one count per 40 ms and checks that the next sweep echoes the target. Stop freezes progression and observes all six joints for at least 200 ms. The stopped state is terminal. A fault latches an exception. Neither state commands a release. A latched software error cannot arrest physical movement.

The generator has no independent watchdog for process or bus failure. A fault stops target generation. It cannot arrest gravity-driven travel. Joint direction, physical engagement, stopping under load and grip retention remain unverified.

For an isolated test, supply `isolated="wrist_flex"` to `Hold` with only the selected joint's drive settings. Keep all six readings in every sweep. Only the selected joint may report torque and receive generated targets. The other five must stay at the measured pose with unchanged RAM and torque off. This mode does not implement physical engagement.

## Coordinated targets and live wrist scene

Use `Hold.request_group(deltas, now_ns)` for signed offsets in saved encoder counts. The caller supplies a dictionary keyed by joint name. All participating joints share a progress counter. Each update returns a complete target dictionary for the current increment or None. If any member needs more time the group waits. A missed deadline or failed check latches a fault. The scalar request API still returns a pair. Grouping targets in software does not demonstrate simultaneous physical execution.

Inject a fresh `Scene(arm)` as the optional `scene` argument to Hold. Each accepted feedback sweep updates `current_pose` using all six measured positions. A fault clears it. The estimated joint centers, pad locations and camera pose are in mm in the upright MJCF base frame. The camera rotation maps image right, image down and optical forward to that frame. Joint alignment from bench-v1 and B0033 V3 camera constants remain provisional. These estimates are not a collision map.

The separate read-only CLI `python3 -m adapters.hardware.so101_wrist_scene --port PORT` accepts one JSON object per line. Run it only for an approved stationary observation with no competing controller. Use `{"op":"observe"}` for a new 800×600 wrist capture bracketed by matching encoder readings. Use `{"op":"mark","seq":1,"name":"post","u":264,"v":365}` with a label and pixel on the latest frame. Mark the same fixed feature across views within one session. Coordinates start at the upper left after the 180° rotation. Verify that the scene stayed static. Equal endpoints alone cannot rule out motion during exposure.

Each process starts empty. Frames stay private on the Pi. Bearings are retained in memory. Estimated feature depth remains unknown without sufficient translation and parallax or when rays are inconsistent. The model rejects baselines below 10 mm, poorly conditioned fits, points behind the camera and residuals above 5 mm or 5 pixels. These are rejection thresholds, not accuracy guarantees. No historic pose or image is used to initialize a session.

Each observation includes nominal projections of the base origin and the two distal inner jaw corners. A point in frame may be occluded. To compare the projections with the latest image, send `{"op":"check_jaws","seq":1,"fixed":[320,390],"moving":[460,390]}` with the actual sequence and observed corner pixels. The example coordinates are illustrative. Positive horizontal gap error means the observed gap is wider than projected. A single frame cannot distinguish lens, mount, joint-zero or jaw-shape errors. The check leaves calibration unchanged.

## Coordinated pulses

Run from the Pi project root with the verified by-id PORT. Keep the camera and twin geometry with this checkout. Use a new observation each time.

```sh
echo '{"op":"observe"}' | python3 -m adapters.hardware.so101_wrist_scene --port "$PORT" > view.json
python3 -m adapters.hardware.so101_skills view.json scan 3 0 0 --pace approach > plan.json
REQUEST=$(python3 -c 'import json;print(json.dumps(json.load(open("plan.json"))["request"]))')
IMAGE=$(python3 -c 'import json;print(json.load(open("view.json"))["image"])')
python3 -m adapters.hardware.so101_support --port "$PORT" --empty-pulse "$REQUEST" --reference-image "$IMAGE" --observe-after
```

This previews. Inspect the image and predicted path. For empty, supported travel with a clear corridor and stable passive endpoint, add `--execute` to the last command. The image comparison checks large tile differences only. It cannot verify clearance. Never use automatic release for a suspended load. SIGUSR1 to this pulse process interrupts forward steps and requests monitored unloading. On a fault keep monitoring support-watch.jsonl and the live process. Do not disconnect or treat a software stop as a brake.

Scan moves the camera, reach moves the midpoint of the inner jaw corners and lift requests positive Z. Inputs are relative upright-base XYZ mm. Geometry is provisional. Review residual and minimum nominal corner height. Supply --floor-mm to reject low paths. For direct articulation use a JSON object with pace, expected (six fresh measured counts by name) and delta (signed counts for each participating joint). Addressed writes share one trajectory but are sequential. Check the actual displacement and outcome before replanning.

Precision, approach and transit allow 20, 54 and 90 counts per axis with minimum 60, 40 and 25 ms group intervals. Motor speed remains 42. Feedback can slow all axes. Pass --history ~/.local/state/northstar/pulse-v1.jsonl to the planner after the first run. It limits the selected pace using recent local results by joint and direction. A miss favors precision, two matching successes permit transit. The local file records errors, load, temperature, current, duration and release status. Raw UTC-correlated trials and images stay private.

### Temperature alarm reporting

For the Pi cutlery bench log, pipe the original JSON lines to
`python3 -m adapters.hardware.so101_temperature`. Keep the original log.
The powered cutlery bench pauses target progression on a raw reading of
60 °C or higher. Each motor alarms when its full ten-second time-weighted
mean exceeds 70 °C. Each sample contributes until the next receipt, clipped
to the window. A cool sample alone cannot clear a hot average. The live
process logs mean_c with motor IDs. Replay from sparse event logs may differ
from the live gate, which uses every checked sweep. Non-increasing timestamps
or gaps over one second reset the window and report lost coverage during
an active episode. A cold start needs ten seconds to form a mean.

The private cutlery bench loop uses TemperatureGate.pending on measured sweeps.
It keeps targets unchanged while high, logs thermal samples, and requires a
fresh steady check before further steps. Only the alarm raises a high-temperature
exception. Low readings, hardware faults, missing coverage and motion deadlines
remain independent. Other controllers and initial engagement retain their own
checks. Replacing files does not reload a running bench session.

### C018 hardware limits

The [ST-3215-C018 specification](https://www.feetechrc.com/Data/feetechrc/upload/file/20240507/6385067068652648096680943.pdf) lists 12 V nominal, 10 kgf·cm rated at 900 mA and 30 kgf·cm stall at 2.7 A. Section 7-11 describes protection behavior. These thresholds do not define a usable arm payload.

For the powered bench, pass a limits dictionary to so101_return.measured and call so101_limits.pending with the full sweep and a session TemperatureGate before progression. The [decoder](so101_limits.py) intersects registers 13–17 with the 4–14 V envelope, 70 °C thermal boundary and 1000-unit maximum drive. The servo owns thermal shutdown. A reported fault stops the bench immediately. Keep the raw feedback and the hardware fault checks. A RAM drive cap of 150 at register 48 does not measure shaft torque. Do not scale stall torque by this fraction.

The bench retains its tighter supply and current checks, pauses progression at 60 °C and checks tracking separately. Even a single high sample above 70 °C pauses progression. The software heat alarm uses the rolling mean described above. Verify actual thermal conditions independently if readings conflict.
