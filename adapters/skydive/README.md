# Skydive

Run `npm ci && npm start` here and open [Skydive](http://127.0.0.1:8765).
With the server running, `npm test` uses local Chrome and synthetic observations.
The server binds to loopback. Use a trusted local machine. Anyone with local
access to this port can see the camera and private replay. With piloting enabled,
local processes can command hardware. Keep port 8765 private. Use the separate authenticated gateway below.

## Astra filming

Open [Astra Queue.command](Astra%20Queue.command) on either Mac for the [example queue](http://127.0.0.1:8778/) and the [GitHub monitor](http://127.0.0.1:8779/). These local pages have no route to the pilot. An open `astra-task` issue from Joshua or Lakshya approves one supervised physical goal without typing `START`. Reapplying `astra-task` on a flagged issue [approves one retry](../../docs/so101/Astra-Filming.md#requeue-a-stopped-issue-once). See the [filming guide](../../docs/so101/Astra-Filming.md) for issue creation, rehearsal, starting the runner and cancellation limits.

For [continuous supervised pickup](../../docs/so101/Astra-Filming.md#continuous-supervised-pickup) on Joshua’s Mac, use [Start Astra Background.command](Start%20Astra%20Background.command). Finish login and wait for **Background runner started** before closing Terminal. Check [Astra Background Status.command](Astra%20Background%20Status.command) and use [Stop Astra Background.command](Stop%20Astra%20Background.command) before leaving the bench. [Run Astra Arm.command](Run%20Astra%20Arm.command) keeps the foreground workflow with Control-C. **Both can move the physical arm automatically.** Keep the bench attended and the independent stop ready.

## Swarm bench

Run `python3 -B -m adapters.skydive.bench --swarm` from the repository root
for [the local Swarm pilot](http://127.0.0.1:8769/#swarm). Use a trusted
machine. Keep port 8769 private. This mode can send physical commands.
It depends on the existing local arm portal at 8765. It does not start a
controller, SSH connection, peer tunnel or radio transmission on launch.

- The left panel reuses the SO-101 pilot. Each arm command and watch
  retains its originating window ID, generation and capture checks. The
  existing controller owns movement and stopping. Stop progression applies
  to the arm, not the radio. Do not change views during a move.
- The right panel reads USB on request. For a disarmed check verify the
  Ranger antenna is attached and flight battery disconnected. Select one
  signed axis. The server reserves USB, inhibits arming, verifies the named
  Ranger and awaits receiver lock before sending neutral, one offset and
  center. Throttle and AUX1 stay low. Cancel check requests an early return
  to neutral. On disconnect verify the physical state. An input check runs
  independently of the arm feed. USB polling resumes afterward and receiver
  loss is expected when the transmitter session ends.
- Each model has independent orbit, zoom and Fit view. The AIR65 render
  follows measured attitude only. Its shape is an approximation based on
  [BETAFPV Air65 II Racing](https://betafpv.com/products/air65-ii-brushless-whoop-quadcopter).
  The red arrow indicates forward. Neither model estimates shared clearance.
- Swarm rehearsal opens four local pose previews. Select any subset to
  recenter together. The preview sliders never address physical hardware.

## AIR65 R and SO-101 on one screen

From the repository root run `python3 -B -m adapters.skydive.bench` and open
[the AIR65 tab](http://127.0.0.1:8768/#air65). This local observer mirrors
the existing arm portal’s live readings on port 8765 without opening a
second Pi session. POST is disabled. The arm pilot stays in the original portal.
The AIR65 tab shows the bench control path and an orbitable, unscaled layout.
Choose **Read USB** to sample Betaflight through the assigned AIR65 serial
port. **Pause USB**, switching bodies or hiding the tab ends polling. Pause
before another program takes the port. A reading expires after two seconds.
Receiver loss hides channel values. A USB reading does not indicate that
the Ranger is transmitting. This view never initiates a radio session.
See [Whoosh](../../docs/Whoosh.md) for the separate link test.

The protected website and Practice show reference details only. Their
servers have no AIR65 observation endpoint. Do not expose port 8768 outside
loopback. No video capture, commands or recorded data are added by this view.

## Practice with the digital twin

On [public Skydive](https://skydive.northstar-bench.workers.dev/), choose **SO-101 → Practice → Open local simulator**. The public tab keeps the pose preview. The new tab opens [the simulator on this computer](http://127.0.0.1:8767/) with **Wrist · Detour** selected. Look for **SIMULATION ONLY** before checking a path. Each person needs a local simulator. Opening the link on a phone would target the phone.

The link is a fixed navigation without an opener, referrer, credentials or joint data. The public page makes no requests to the simulator. The two-file website release leaves the Python workers, hardware bridge and approval policy unchanged. If the browser cannot connect, start the local server as described below and retry the link. Practice never falls back to the pilot.

From the repository root, set up the simulator, its separate [vision environment](../vision/README.md) and an isolated copy of Skydive. The two Python environments use different NumPy versions.

```sh
./sim/so101/practice setup
python3.11 -m venv adapters/vision/Saved/venv
adapters/vision/Saved/venv/bin/python -m pip install --only-binary=:all: -r adapters/vision/requirements.txt
cd adapters/skydive
npm ci
npm run practice
```

Leave the server running while using Practice. This copy skips recorded history, live snapshots, SSH, peer sharing and actuator access. It can run beside another Skydive session. The ordinary local server without Pi options also includes the tools under **SO-101 → Practice**. Pi and peer servers continue to reject simulation requests.

1. Choose **Wrist · Detour** and press **Check path**. The [MuJoCo worker](../../sim/so101/planning/skydive.py) runs a fresh simulation. The twin plays the measured motion at half speed. Blue dashes show the gripper's planned path. Teal traces measured travel up to the playhead. The collision check covers the whole modeled arm. **Run result** summarizes the entire simulation. Leg counts and stop details follow the playhead.
2. Select **Show obstruction** to inspect the first pose that violates the direct path margin. The highlighted pose is a diagnostic. **Back to preview** returns to the executed simulation. A blocked goal produces no playback.
3. Pause, scrub or select a timestamp under **Decision image**. Compare that exact JPEG with the moving **Wrist camera** visualization. **Astra image** enlarges the latest decision JPEG. The image, map and proposal are held together until another observation. Rewind to 0.000 s to see why one image leaves depth unknown.
4. At 0.602 s, drag the **Relative map** to orbit the supported patches. Scroll to zoom. The [mapper](../../sim/workspace/reconstruction/practice.py) works in units of the first camera baseline. Missing patches are unknown. No part of this map supplies metric clearance. Without the vision environment the JPEG and arm simulation still work and the map reports unavailable.
5. Try **Wrist · Partial view**. A jaw hides part of the marker at the waypoint. The second leg stays stopped, even with reconstructed surfaces. The [proposed view](../../docs/so101/Wrist-Viewpoints.md) is a rendered prediction from that decision pose. It supplies no new observation and never moves the arm. **Wrist · Hidden post** stops before moving.
6. **Reset preview** clears the timeline and evidence. **Cancel** discards a pending reply. Choose **Post in path**, **Empty bench** or **Blocked goal** to edit six goal counts. **Preview combined pose** shows only the endpoint. **Check path** tests the new target. **Reset target** restores the scenario.

Select **Arducam V3** to focus the 3D view on the wrist camera. **Fit view** returns to the whole arm. The teal assembly uses the [B0033 V3](../../embedded/so-101/arducam/README.md) mount, fastener envelopes, nominal board and lens, attached to the wrist roll follower independently of the moving jaw. It is a visual reference with no collision or camera calibration claim. After regenerating the Canopy kit run `python3 adapters/skydive/pack_arducam.py` from the repository root to refresh the inline mesh in the two-file release.

Tool XYZ is the estimated gripper site in millimetres from the upright base (+X forward, +Y left, +Z up). The shared display uses measured joint counts for Live and Replay and measured simulation angles for Practice playback. Live has no planner or clearance overlay. The [model alignment](../../sim/so101/twin/README.md) is provisional. A simulated detour around one fixture provides no evidence of physical clearance, unknown obstacles or grasp success.

The local-only `POST /practice/preview` accepts a named scene and optional `goal_counts` for known layouts. Each wrist entry in `images` pairs `at_ms`, the JPEG data URI in `image` and `measured_deg` with the matching `surface` and `viewpoint`. An unavailable result is null with a `surface_error` or `viewpoint_error`. Each run has its own surface worker and viewpoint selector. One simulation runs at a time with a 30 s timeout. Switching views discards a pending reply. A cancelled worker can stay busy until it finishes.

With both environments installed and the isolated server running, use `npm run test:practice` to open the real simulator from a mock HTTPS peer and try all seven scenarios in headless Chrome. Run `npm run test:modes` for synthetic polling, WebSocket transitions and a missing simulator. Practice sends no requests to `/live`, `/stream`, `/link` or `/pilot`. The [independent check](../../tests/integration/skydive/README.md) starts a separate temporary server.

## Paired Raspberry Pi

Install the Mac WebSocket dependency with `python3 -m pip install -r requirements.txt`.
From this directory use `npm start -- --pi` for observation or
`npm start -- --pi --pilot` for explicit physical pilot access. The default
`npm start` has no SSH connection or actuator access. The Pi needs the paired
SSH alias `pi`, Python 3, Picamera2, PIL, pyserial, fuser, the wrist camera and
one Waveshare by-id device. Keep both clocks synchronized.

The bridge retries the paired Tailscale address, SSH alias and raspberrypi.local.
It also checks the recorded USB link on en15. Override addresses with
`SKYDIVE_ADDRESSES` (comma-separated). Alternate routes require the same SSH
host key as the original Pi. The bridge copies controller code and calibration
into a versioned private directory on that Pi. It never kills another bus owner.
Verify the previous session's last goals, torque and settings against the new
observations before any restart movement. A new process cannot prove continuity
across a gap. Never power-cycle the arm to reconnect the camera.

### Live synchronization

The Pi requests 24 frames per second and wakes the stream on each JPEG.
It matches each wrist capture to the nearest measured servo sweep midpoint
within 25 ms, rejecting mismatched control states and generations. Each binary
`/stream` WebSocket message carries a JSON line and its JPEG. Chrome decodes
the image before updating the view, measured joint model and diagnostics
together. Check capture age, sweep duration and pairing skew separately.
The six motors are sampled sequentially. Clock offsets affect apparent age.

At most two pairs await browser acknowledgement. Slow viewers skip older
samples. When the stream advertises `pilot_socket`, the browser sends checked
commands, drag targets, release and watch updates over that same ordered
connection. Receipts carry sequence numbers. Stop retains its independent
`/pilot` path. Polling clients also use `/pilot`. A failed command is never
retried on another transport. Reconnection never replays a command.

### Computer use

Use [local Agent](http://127.0.0.1:8765/#agent) on the host running the pilot
gateway to avoid a Cloudflare round trip. [Remote Agent](https://skydive.northstar-bench.workers.dev/#agent)
uses the same compact SO-101 cockpit. The fragment stays in the
browser. Agent starts without WebGL, model downloads or splat rendering.
**Human** restores the 3D view. Switch when stationary. Switching clears the
illustration but keeps the connection, landmarks and draft without sending it.

The wrist and controls share a screen with **Joints** showing measured and goal
counts, load, current, temperatures and paired timestamps. Uncheck it for a larger image. **Map** exposes
history, pin and mapping tools. Start or stop matching there independently
of panel visibility. **Auto preview** computes nominal XYZ endpoints and
camera overlap estimates after edits. It never sends a move. Unknown space
and gaps still require observation. Stop and fault indicators stay visible.

1. Select SO-101 and Live. Inspect the wrist view, all six torque indicators,
   measured counts, goal errors, temperature, current and load. Establish the
   full clear path and support independently where the wrist view is incomplete.
2. A powered arm starts with readback. **Engage measured hold** is for a stable,
   supported passive arm with the expected RAM settings. It sends measured goals
   and can energize the motors. A joining powered session sends no startup goals.
3. In Holding, select J1–J6 and drag the ring to move that joint immediately.
   Drag straight in the direction of the arrow or tangent where you grabbed
   the ring. You can move outside it. Hold Shift for one count per pixel.
   Hold the pointer at the target to let the servo catch up. Release requests a hold at the measured position. An arrow tap or arrow key moves up to ten counts.
   While moving, the same pilot window can nudge or drag a free joint or
   use **Add joints** to start additional axes. Busy joints keep their
   targets. Releasing a drag leaves other scheduled joints moving.
   **Stop progression** stops all axes. Only one ring drag is active at once.
   **Sequence** opens by default. Enter signed counts for the six joints,
   leaving zero for unchanged axes. Choose **+ Add move** for another row.
   Each row adds to the prior goals. Use **×** to remove a move. Pasting
   one or more six-count rows into any field replaces the list.
   **Preview** shows one blue arm per move over the measured outline.
   Earlier endpoints are fainter than the final pose. A dot follows the
   tool trace. All poses remain visible after playback. The target
   coordinates are nominal tool XYZ in millimetres. Timing is illustrative.
   **Clear** removes the preview.
   Preview also traces the Arducam across all moves. The closest mapped
   sample within 100 mm is marked with its move number and percentage
   through that move. Red means estimated clearance of 20 mm or less.
   Preview sends no commands. These estimates cannot rule out collisions
   with unmapped objects or check the whole arm or payload.

   Choose **Send** once and keep Live visible. Skydive checks cumulative
   travel before starting and waits for fresh paired feedback, matching
   goals and measured settling before advancing. **Stop progression**
   discards pending moves. The editor retains the rows for review. Sending
   again starts from the new goals. End before contact or uncertain clearance
   and inspect the wrist view.

   For direct adjustments choose **Single group** and enter signed offsets.
   Each increment is relative to the current goal. Verify clearance and click **Send group** once. The Pi checks the observed start,
   limits, thermal state and feedback on each fresh sweep. The Pi reports each joint’s
   signed travel from its current goal to its calibrated endpoints with
   tracking margins. Skydive applies no fixed group distance. Missing ranges
   disable movement until fresh bounds arrive. The field converts counts to
   degrees. The Pi sends each selected axis its full target on the next fresh sweep.
   Axes start together and can finish at different times. The largest measured
   distance to target is shown. Startup and thermal recovery require 40 quiet
   sweeps. After 200 ms of continuous stillness the motion receipt reports
   milliseconds from Pi acceptance to first and last encoder changes and hold.
   These timings include all selected axes for overlapping groups.
   Ordinary group and dial motion writes position and maximum running speed together (STS register 46
   = 0 with phase bit 3 set). Wrist roll also sets register 41 to 10, nominally
   87.9°/s². These volatile settings persist on powered restart. Other axes'
   acceleration, torque limits and EEPROM stay unchanged. See the [STS register table](https://github.com/ftservo/ftservo-wiki/blob/main/docs/en/reference/parameter/memory-sts.md).
   Use short groups near contact. Available travel says nothing about obstacles. Compare the returned measured changes with the new image.
   Settling alone does not establish placement or contact.
4. **Stop progression** cancels outstanding movement by targeting fresh measured
   positions and latches off further movement. Watchdog expiry also requests a
   powered hold. Verify stopped feedback and support locally. A controller crash,
   invalid feedback or bus failure can leave a servo pursuing its full target.
   Keep the whole path clear and do not rely on network
   timing for emergency stopping. Inspect and resolve any fault before a fresh
   session. No automatic command retry or automatic release.
   Automatic stops self-repair. A brake that has not settled by its deadline
   is re-targeted to the joint's measured position, up to three times.
   For ordinary automatic stops with no servo fault, the
   Pi resumes on its own after 1 s and re-verifies the hold. Nothing moves.
   After three self-recoveries within 60 s it reports `Needs operator`.
   Stop progression, repeated stops requiring an operator, and servo faults stay latched.
   A stationary joint outside hold tolerance also waits for inspection.
   On localhost, **Hold [joint] here** identifies the affected joint and
   displays its old and measured targets. This applies to shoulder pan,
   shoulder lift, elbow flex, wrist flex, wrist roll and gripper. Exactly
   one joint must be outside tolerance and all six encoders quiet for
   at least 40 sweeps and 200 ms. The range bounds this correction to twice
   that joint’s normal hold tolerance. Check support and clearance first.
   Matching a gripper target can reduce gripping force and drop a payload. Changing
   the target can unload the joint and the arm can settle under gravity.
   This writes only the measured joint position once. It keeps torque on,
   leaves movement stopped and discards the previous trajectory. Verify the
   target and actual pose before choosing Resume. Never repeat an unconfirmed write.
   Each self-correction appears as a toast: re-brakes, joints accepted as
   held under load, stops, self-recovery, re-verified
   holds and requests for the operator. Samples carry the last eight events.
   **Resume after stop** appears while stopped. It clears the latch only when no
   cancellation is pending. The Pi then commands nothing and re-verifies the
   powered hold over 40 quiet sweeps before accepting commands. Each braking
   joint gets a window sized from its measured speed and acceleration register
   (400 ms to 2 s), so slow wrist-roll deceleration does not trip the stop.

The display drops pairs older than two seconds or over 250 ms apart. Dispatch
requires a pair under 750 ms old, a Pi frame under 350 ms old and a browser
watch update referencing a frame under 900 ms old. These are software windows.
A drag expires when its last paired observation reaches 350 ms. Release and expiry discard remaining drag travel. The serial feedback watchdog is separate. Hardware timing remains unverified.

Run `python3 rehearse.py` with Chrome and Pillow installed for an isolated
browser test using synthetic frames and the six-motor register simulator.

## Publishing the live website

Use the [protected release and rollback guide](delivery/README.md) for the
installed bench portal. Its credentials and active website live outside Git.
The development launch below is separate and reads files from this checkout.

## Temporary peer access

With cloudflared installed, use `npm start -- --pi --pilot --peer` for a
temporary public HTTPS link. Omit `--pilot` for observation only. Only use
this with a trusted peer. Cloudflare terminates HTTPS and relays the feed
and credentials. Each launch creates an owner-only `Saved/peer-access.txt`
with three lines containing URL, username and password. Send the password
privately. Anyone with those credentials can see the live bench and, in
pilot mode, operate the arm when the Pi connects. Replay is local only.

Remove `Saved/peer-access.txt` to deny further gateway requests, including
requests from signed-in browsers. This does not stop an in-flight movement.
Use Stop progression and check the measured result first. Restarting with
`--peer` issues a new link and password. Never share port 8765 directly.

One operator should pilot at a time. Each movement is tied to its sending
window's watch updates. A second viewer cannot keep that movement alive.
The stop control is shared. Keep a local observer at the bench for physical
tests. Network delay can cause the Pi to reject a command or stop progression.

## Reading the schematic

The arm uses evergreen outlines with unfilled interiors. Only visible
contours and sharp creases are drawn. J1–J6 link the arm to the
diagnostic cells. Amber indicates a load or temperature warning. Red marks
faults, missing live readings and the stop control. With no fresh pair the
reference schematic uses model center counts and explicitly marks the pose
unknown. This diagram gives no evidence of current clearance.

## Live surroundings

**SO-101 → Live** on the physical portal starts passive mapping automatically. Below the **Digital twin**, **Reference** shows the time of the wrist image used for comparison and the estimated camera shift since then. Browser point matching requires at least 12 mm of shift and enough distributed image matches. A missed starting view can leave the counter below threshold. The next pair starts at zero while the point count and last match stay visible.

The **Digital twin** shows the arm and map together. Each comparison uses the measured encoder positions paired with its wrist images and the nominal B0033 V3 camera geometry. The twin draws the resulting points in metres from the fixed arm base, with Z up. Turning the wrist leaves earlier observations in place. Drag or use Shift + arrow keys on the focused twin to orbit, scroll or pinch to zoom, and use **Fit view** to frame the arm and visible map.

**Arducam plan** previews staged group offsets from the measured start. The amber curve shows the lens path and the dot marks the nearest surveyed sample within 100 mm of the camera assembly. Each sample along the planned joint interpolation tests wrist-local boxes around the V3 mount, fasteners and board with lens. A red indication within 20 mm is a visual caution. XYZ in millimetres is the nominal lens position in the arm base frame. **Load history** adds one local Save for Astra file to proximity checks only. Clear map removes it. The estimate uses historical landmarks and surface samples, even if hidden. It cannot detect unseen branches, cable snags or actual contact. Motion timing, servo lag and deflection can change the path. Direct drags only show current feedback. This display neither authorizes nor blocks motion.

**Image splats** is on by default for new wrist observations. Each textured patch sits in the capture plane at a matched depth. The viewer projects it into the other frame, fades pixels with inconsistent colors and blends Gaussian footprints back to front as you orbit. These are local two-view estimates. A patch can cross a depth edge, and blank space means unknown. Turn off **Image splats** to compare triangles on the same capture. Earlier point exports lack the paired images needed to reconstruct textures.

The **wrist mesh** appears when paired images support depth. The browser checks texture matches in both directions near triangulated features and draws small colored patches at the estimated local depth. It attempts comparisons at most once per 160 ms. Each update retains up to eight recent surface batches from the last 15 seconds. With no new matches the last mesh remains as history. **Fit scan** frames the surface. **Show landmarks** overlays the sparse observations. **Astra scan** switches to the separately supplied mesh when both sources exist. **Survey history** combines up to 64 surface batches (about 12,000 triangles) across pauses in this tab. Older geometry can overlap moved objects. Clear the map after rearranging the scene. The texture cache stays in this tab and draws up to 24,000 splats. Neither the texture nor its footprint enters commands, exports or clearance checks. The mount preview continues to use the underlying observations.

Point centers show captured colors. Teal circles mark recent observations. Amber diamonds mark older or interrupted observations whose current locations are uncertain. Sparse patches use nearby matches from one pair. Numbers identify possible groups by color and proximity. A blank region is unexplored or lacks enough evidence. The grid is a scale reference. Alignment and scale remain unverified. **Never use this view to infer clearance.**

With the [Firefox companion](#restore-a-saved-scan-in-firefox), the same twin shows colored surfaces where overlapping Astra wrist views support depth. **Fit scan** looks toward the mapped area from above the jaws. **Fit view** returns to the arm and map. **Show landmarks** adds the sparse point markers. These controls change only the virtual view. **Provisional scan** can change during a task. **Saved scan** is historical, including after reload. A single image supplies color but cannot measure how far away each pixel is.

**Surroundings** and **Opacity** affect only the drawing. **Stop map** pauses comparisons in this tab and retains estimates. It still stops a slow scan initiated from this tab. After 15 seconds without a match, feed loss or a pause, the map labels old estimates as history. Reconnecting requires a new paired reference. **Clear map** removes this tab’s surface, points, patches and reference, leaving Astra’s saved map and the current capture setting alone. Leaving Live drops tab data. **Save for Astra** downloads the sparse geometry without images or the dense display mesh. Keep it private.

With the updated bench runtime the authenticated site also shows the latest Astra task geometry to late viewers. When the runner supplies an environment check, the readout shows its status, a short ID if available and confidence in the visual match. This gives no measure of physical accuracy. The bench relay needs the [separate runtime handoff](#release-and-bench-handoff). The companion can supply surfaces independently on older portals. No mapping control starts a physical movement.

### Restore a saved scan in Firefox

On the Mac with Astra's [saved environments](../../docs/so101/Spatial-Memory.md#what-survives), open **Open Skydive.html** in Firefox with **⌘O**, then **⇧⌘G** and the path below. Choose **Open Skydive** and sign in as usual. Keep the **Saved surroundings** tab open. In the Skydive tab it opened, choose **SO-101 → Live** and use **⌘R** when stationary to check for the latest saved scan. Look for **Saved scan**, its UTC capture time and the surface triangle count. Older point-only maps still show amber diamonds.

```text
~/Library/Application Support/Northstar/Astra/Open Skydive.html
```

Opening the website directly or closing the companion breaks the link. Open the file again to reconnect. Keep the file private. It contains a temporary ticket for this Mac and changes when the viewer restarts. The companion sends only projected geometry and map status to the official Skydive tab it opened. It has no pilot route. It never gives the website a key, Git access or camera images. Where available, the bench relay supplies the task landmarks while the companion supplies the mesh.

The companion checks the configured replica at Live entry. An offline copy can be older. It then watches local updates while the tab stays linked. During a local task the companion can show provisional geometry while the archive is locked. It checks the archive again after the task. Conflicting versions or multiple possible saved environments stay hidden. **Clear map** disconnects this tab from the companion. Reload to restore saved geometry and resume updates. Only Astra's saved versions participate in sync. Browser comparisons stay in this tab.

For first-time setup on macOS, use a stable, reviewed checkout and the same Python environment and workspace as Astra. [Encrypted sharing](../../docs/so101/Spatial-Memory.md#one-repository-with-encrypted-maps) is optional. From the repository root run

```sh
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.map_companion install
```

This starts a per-user login service on `127.0.0.1:8781` and writes the private launcher above. To uninstall just the viewer, run the same command with `remove` in place of `install`. This keeps Astra, its maps and sync settings intact.

From `adapters/skydive`, run `node check-saved-map.mjs` for a simulated portal and temporary map library in headless Chromium. Set `SKYDIVE_FIREFOX` to a matching Playwright Firefox executable for the Firefox check. No sign-in or bench connection is needed.

### Slow scan

On supported controllers, the slow scan buttons appear beneath the **Wrist camera**. **03 Joint pilot** retains the group controls and **Stop progression**. Use slow scan only in an approved, attended physical session with an unloaded arm, clear sweep and cables, and an independent bench stop. Verify current pose, torque, wrist alignment, motion limits and the full travel path locally. The first bench trial must check actual speed, stopping distance and image alignment. A simulated result cannot establish these.

With the map running and a fresh **Holding** pilot, **Turn base −64** or **Turn base +64** starts one physical turn of about 5.6° from the measured position. Signs follow encoder counts. The Pi moves J1 only. No automatic return, jaw adjustment or second turn follows. Other motion controls lock during the scan. Regular pilot commands retain their usual speed outside the scan. **Stop progression** requests a measured hold. Closing the operator's map or hiding that tab also requests Stop during its own scan. Confirm stopped feedback and use the independent stop if uncertain. Resume rechecks the hold without continuing the scan.

The bridge and Pi both validate a distinct `scan` command, the six-element offset, controller generation, pose, goals and travel. The capture must be under 350 ms old and paired on the Pi within 25 ms. The Pi first writes the measured pan with a nonzero speed and verifies readback. Every travel packet includes the same speed. With the calibrated fine-unit phase, [Feetech STS register 46](https://github.com/ftservo/ftservo-wiki/blob/main/docs/en/reference/parameter/memory-sts.md) is set to 16, nominally 1.4°/s. Actual speed resolution is coarser. The Pi advances the target at most one count per 62.5 ms with at most four counts of lead. It checks measured rate with two counts of tolerance, raw speed, position drift, stall, fresh camera and operator watch (500 ms), and an eight-second deadline. A scan fault requires operator review. Power, bus or network failure can prevent a confirmed stop.

### Release and bench handoff

1. The [approved website release](delivery/README.md) delivers only `index.html` and `app.js`. The buttons remain unavailable until the bridge and Pi advertise slow scan v1. Never substitute a normal group move.
2. On the **bench Mac**, review the release commit and compare the installed files against it first. Preserve local changes. With the arm independently supported and stationary, follow the [powered handoff](../../docs/SO101-Mac-Handoff.md) and arrange a single owner. Back up the pinned runtime directory at `~/Library/Application Support/Skydive/runtime`. From that reviewed revision update only `adapters/skydive/bridge.py`, `adapters/hardware/so101_skydive.py` and `adapters/hardware/so101_scan.py` at the same paths under that runtime. Keep the existing service, website publisher, credentials and trust pins. Do not rerun the installer.
3. At the authorized handoff, restart the existing portal once following the [portal guide](delivery/README.md). Its bridge bundles the new controller for the Pi. Verify exclusive ownership, fresh quiet telemetry, unchanged targets, torque and drive settings, no faults, the approved website revision and available scan controls before a separate test. If verification fails, hold motion. Restore the saved runtime under the same stationary handoff and use the [website rollback procedure](delivery/README.md#freeze-and-recover) if needed.

Run `node check-live-map.mjs` for synthetic parallax, base-frame stability, surface and color rendering, late viewers and controls. Run `node check-modes.mjs` for mode isolation and `python3 rehearse.py` for browser-to-register motion, cancellation and recovery on a simulated bus. From the repo root run `python3 -m unittest discover -s tests/hardware -p 'test_skydive*.py'` with Skydive dependencies installed.

## Active perception

With Python 3.11 and the local server started without Pi options, choose **SO-101 → Practice → Active perception**. The separate [tabletop comparison](../../sim/workspace/README.md#active-perception) pairs virtual camera samples with Astra’s estimated scene. Switch to **Full scene** to see the simulator’s reference. Use the browser’s Back button to return to Skydive.

The local `/workspace` page generates its own synthetic cases. It reads no recorded frames, makes no pilot requests and is unavailable on Pi and peer servers. Live Skydive still pairs the wrist image with the estimated joint pose. A physical workspace overlay needs a calibrated camera pose, a shared table frame and timestamped object observations tied to each image.

For an image-derived estimate, run the separate [camera map observer](../vision/README.md#connect-an-existing-local-feed) on the Mac. It reads the existing local `/live` JPEG and capture clock. Its private viewer on port 8766 has no pilot controls and is separate from the peer gateway. The map uses relative scale and cannot be overlaid on joint geometry without registration.

## Data sources

- **Replay** pairs each available photo event in the local hardware
  `Saved/cutlery/history/cutlery/events.jsonl` with its logged readings.
  Play advances one observation every 650 ms. UTC labels use event time.
  Samples between photos and controller stops are omitted.
- **Practice** is the default without local history. Local sessions support
  [simulated collision previews](#practice-with-the-digital-twin) and pose inspection.
- **Live** without SSH polls a single local snapshot. From a separate acquisition worker
  call [publish](publish.py) with the path in `SKYDIVE_SAMPLE` (default
  `adapters/skydive/Saved/sample.json`), arm ID from the device, original UTC
  timestamps, five six-element integer arrays (position counts, goal counts,
  raw load, °C, raw current), six boolean fault flags and JPEG bytes.
  Use motor IDs 1 through 6 in order. Keep file I/O outside the control loop.
  The worker must supply synchronized clocks. Missing data, more than 250 ms
  skew or ages of two seconds or more cannot refresh the display. This file source
  cannot enable piloting.

SO-101 uses [upstream visuals](../../sim/skyarm/upstream) in metres and
[bench v1](../../sim/so101/twin/bench-v1.json) in the upright Z-up base frame.
The optical mount, cables and bench are omitted. Warning highlights map to
the driving motor on the parent link. Load uses the lower ten bits.
120 is a display threshold chosen for this replay, and bars saturate at 150.
Load is a proxy for effort, not calibrated contact force. Raw temperatures stay visible.
High-temperature warnings and the Skydive controller stop require more than
70°C on the same motor for five continuous seconds. A reading of 70°C or less
resets that motor’s timer. The display resets after a live gap over 500 ms.
Low readings, stale telemetry, hardware faults and device shutdowns remain independent.
Whoosh uses the USB v2 identity and an illustrative quad layout.
