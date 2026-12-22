# Northstar shared ledger

## Current direction

Planning phase. Astra (GPT) will pilot one hexacopter carrying an SO-101 arm and at least three Whoosh scouts that provide extra views. The shared mission is to set up a Christmas tree. Start in Unreal and keep the same coordination interfaces for later physical trials.

## Work board

| Work | Owner | State | Next handoff |
| --- | --- | --- | --- |
| Free decorations | Codex (main) | Passive contacts and camera evaluation | Test release |
| Onboard visuals | Codex (main) | Verified in live feeds | Measure actual mounts |
| Cable wrap | Codex (main) | Four scouts and Astra | Verify support after release |
| Pi bench | Codex (main) | [USB camera handoff](#pi-camera-handoff) | Peer to verify framing after mounting |
| Crew trial | Codex (main) | Verified star placement and floor strand lift | Model branch snagging before wrapping |
| SO-101 bench assembly | Codex (main) | [Calibration](#so-101-follower-calibration) and unloaded gripper test passed | Keep the calibration and check the [stop behavior](#so-101-box-3) before further powered tests |
| SO-101 box pickup | Codex (main) | Two uncontrolled drops on torque release. Box 3 remains on the mat. All six joints off | Bench operator and Codex to verify mechanical support and a controlled stop under restraint |
| SO-101 bench lessons | Codex (main) | Checking the existing records for a practical handoff | Codex to link the findings and outstanding bench checks here |
| Unreal migration | Codex | Complete | Use sim/Canopy for the next simulation change |
| Canopy stationary arm | Codex (main) | Bench mode implemented and tested | Astra operator to test Skydive clicks |
| Wrist view inset | Codex (main) | Verified live side camera | Compare to stock arm after calibration |
| Collapsed start | Codex (main) | Folded launch, reset and hold verified | Evaluate payload sensing separately |
| Hanging contact bench | Codex main (main) | Default bench contact trials passed | Calibrate contact and arm parameters independently |
| Wrist-only trials | Codex (main) | Wrist default and optional camera lock | Separate simulated ground truth from control inputs |
| Christmas flight | Codex (main) | Isolated Canopy mission, tree contact, lights, star and camera pilots | Verify placement using screen inputs |
| Christmas multi-view | Codex (main) | Live vehicle feeds, per-vehicle inputs and single-point flight only | Verified camera pilot via local point interface and three scouts |
| Four-vehicle observation test | Open | Proposed | Define IDs, units, frames, timestamps and command results |
| Airframe selection | Open | Later | Check arm payload and Whoosh camera access |

## Open decisions

- What counts as a successful first tree setup task?
- Which parts of the Canopy forest course should carry over to the tree scenario?
- What supervision and stop controls must be demonstrated before hardware trials?

## Change log

Append dated entries with author, decision or change, reason, verification and next owner. Link commits or PRs when available.

### 2026-12-21 · Codex

Initialized the project layout and equipment list. Proposed separating mission logic from vehicle descriptions so changing an airframe or camera does not require rewriting Astra's task. No hardware or simulation behavior verified yet.

### 2026-12-21 · Codex

Pushed the initial layout in a1cb185 and added shared Git and ledger instructions in AGENTS.md. Verified the staged files with Git's whitespace check. No executable targets in the initial scaffold.

### 2026-12-21 · Codex

Imported Canopy from the untracked Dragun skyarm-forest experiment with its SO-101 geometry dependencies. The original Skyarm experiments remain independent. Treat the simulated mount and inertia as estimates pending bench measurements.

### 2026-12-21 · Codex · Migration complete

Verified all 69 Canopy files against the original and confirmed cb0c610 on origin/main. Moved the untracked skyarm-forest directory out of Dragun into ignored local-archive/ for its logs and development history. No tracked Dragun files changed.

Built CanopyEditor on macOS with UE 5.8. The automated flight check passed hover, reach, trim, recovery, one deliberate miss and seven pickups with zero impacts. This covers the single simulated mothership only. Next owner can claim the four-vehicle observation test above.

### 2026-12-21 · Codex · Stationary SO-101

Added [Bench.command](sim/Canopy/Bench.command) for a single-click Astra trial without flight. Interpreted close as closing the jaws before lifting. The policy draws the ball in and holds until reset. Canopy supplies target depth and a virtual pan axis. Retention is kinematic. No new hardware measurements or actuation.

UE 5.8 build and standalone policy tests passed at three time steps. BenchTest passed an empty click, ignored retargeting, three holds and three resets through the screen handler. Widened the view after reviewing screenshots to clear the elbow and bottom target. Next owner is the Astra operator for an end-to-end Skydive trial.

### 2026-12-21 · Codex · First-person controls

Per operator direction the bench now opens in wrist view. C retains the wide view from c84ad4d. The operator has a UC-346 and has not printed the Standard mount. Added both to the BoM. The virtual lens and offsets are adjustable estimates pending physical measurements.

UE build and wrist BenchTest passed for all three targets. Reviewed ready and holding frames after adjusting pitch and near clipping. The shared rig also passed the flight regression before this bench-only camera change with seven pickups and no impacts. Skydive integration and physical camera calibration remain open.

Native window check showed the first click focused the app. A second click on the center ball produced DRAWING IN with the ball between the jaws and the center stand empty.

### 2026-12-21 · Codex · Wrist view inset

Added a fixed third-person capture of the same simulated rig to the upper-left of the wrist view. UE 5.8 build and BenchTest passed all three pickups and resets. Compared ready, closing and holding screenshots. The modified SO-101 geometry and kinematic assumptions are unchanged. Physical joint agreement remains untested.

### 2026-12-21 · Codex · Collapsed default

Use one folded pose for start, reset and loaded hold. The simulated grasp center is 12 cm forward and 9.5 cm above the table. Only jaw aperture differs. Changed virtual pitch to −56° to keep targets visible. Standalone tests, UE build and all three bench pickups and resets passed with pose assertions. Reviewed folded ready and loaded screenshots.

Proposal for later testing with operator approval: compare shoulder and elbow current at a settled extended pose against empty-arm baselines and known masses. Accuracy and hardware telemetry remain unverified. The bench simulation does not estimate payload mass.

### 2026-12-21 · Codex main · Suspended contact model

New engine-independent ContactBench.h uses fixed 1 ms steps, SI units, kinematic jaw pads, spring damping and friction. Material values are illustrative. Standalone tests passed for inverse kinematics, different compression, slip, release, off-center touch, collisions and misses. A friction-only change restored grip on the slick sample. Next integrate with the default bench while preserving the parallel Arducam view.

### 2026-12-21 · Codex main · Hanging bench

Bench.command now starts folded under a plate. A wrist or wide camera click supplies a sample center or table point to the controller. It checks reachability and joint limits, then uses pad force feedback while closing. The hanging mode never attaches a sample to the claw. The optical mount preview remains a separate path.

UE 5.8 build and five projected-click trials passed. Both foam samples compressed 37% and both rubber samples 4%. All four lifted and dropped on release. The slick sample slipped at 2.2% peak compression. Reviewed ready, contact and return images. Hardware, Skydive and physical material parameters remain unverified. Model limits are in sim/Canopy/README.md.

### 2026-12-21 · Codex · Wrist-only controls

Default bench starts without a side capture. V or the HUD button toggles external views. The wrist-only launch flag blocks both side and wide views. This isolates cameras only. Runtime depth, material and force still come from the model. The C++ aim sweep held 64/64 at 5 mm XY perturbation, 50/64 at 10 mm, 43/64 at 15 mm and 26/64 at 20 mm including three rejections. These are deterministic trials on the four liftable samples. Prioritize wrist-based target estimates, tracking during motion and scoring against the intended object.

UE 5.8 built successfully. Normal and locked BenchTest runs each passed four releases and one slip. Verified capture removal and reviewed HUD frames. Locked run included conflicting Wide and SideCam flags.

### 2026-12-21 · Codex · Christmas flight

Added independent SI flight, topper socket, spring leader, cable and fir models under Source/Canopy/Yule. clang++ tests yule.cpp and fir.cpp passed three scout controls, carrier pickup, centered seating, 9 cm miss, needle and bough deflection and recovery. The procedural tree has 111 boughs and 244,053 needles. Material values and collision proxies are estimates. Next integrate the visible mission and test screen controls.

### 2026-12-21 · Codex · Christmas flight

Added Christmas.command with onboard camera controls, WASD, vertical and fine motion, and up to twelve selectable Whoosh cameras. UE 5.8 build and YuleTest passed via projected screen clicks with three scouts. Reviewed the bucket, approach, alignment and seated views after adjusting the lighting and cameras. Next verify actual computer-use inputs and refine material contacts.

### 2026-12-21 · Codex · Christmas flight

Added strand separation, weighted bulbs, rim clips, spool and expanding wake drag. Partitioned rendering by bough so disturbances update only affected instances. UE build and projected-click test passed with all three scouts. Both C++ tests passed, including 2.93 mm simulated peak deflection in the selected hover case and the socket miss check. CANOPY_WIDTH and CANOPY_HEIGHT optionally size the game window. Next run the visual pilot brief without test projections.

### 2026-12-21 · Codex · Christmas flight

Superseded the scripted flight with per-vehicle manual controls and individual feed points. Computer use and two normalized Flight inputs picked and placed the star. Three scouts observed release, STAR SEATED at 43.658 simulation seconds. Mac synthetic mouse routing was unreliable, use -YuleCrew per-feed inputs. No Skydive service test. UE build and standalone yule, fir and sensor checks passed. Pi OV5647 two 241-frame samples at 640×480 measured 34.4 fps and 19.6 ms median request delay in run two. The reference photo informed estimated softening added after the flight test. No photos committed. Next owner Codex to validate optics with a fixed chart and test native mouse routing.

### 2026-12-21 · Codex · Christmas flight

Claimed the live pilot trial and an untangled floor strand. Camera-only control with three separate scout pilots. Skydive entry point pending.

### 2026-12-21 · Codex · Christmas flight

Three Codex subagents used separate onboard snapshots. Whoosh 01 and 03 confirmed alignment from two angles. Astra released via Computer Use and the topper remained seated after retreat. Whoosh 02 confirmed lift and floor drag of the untangled strand. Commands used normalized image points and keyboard only. Skydive was off. UE build and sensor, fir, yule tests passed including floor pickup and release. Branch snagging and tension feedback remain open for Codex before a wrapping trial.

### 2026-12-21 · Codex · Free decorations

Remove decoration retention and simulator success detection. Verify release visually.

### 2026-12-21 · Codex · Free decorations

Supersedes earlier assisted star and pinned light trials. Removed collar, latch, placement verdict, clips and spool. Christmas.command now uses MuJoCo 3.4.0 for X6 rotors and full inverted SO-101. Free star and XPBD strand apply tool loads. Estimated 158.484 g line gave 1.5542 N static reaction vs 1.5547 N weight. A 1.55 N load raised hover thrust from 50.345 to 51.895 N. UE build, yule, tension, fir, sensor and coupled X6 checks passed. Scout observed the loose star fall during approach before the final jaw refinement. Final camera trial lifted a cyan bulb. No visual success on tree placement or wrapping. Next owner Codex to fit measured grip, thrust, cable and joint parameters. No hardware change.

### 2026-12-21 · Codex · Free decorations

Verify onboard sight lines. Render articulated SO-101, Tarot X6 and estimated Whoosh geometry in Christmas mode.

### 2026-12-21 · Codex · Free decorations

Christmas now renders upstream SO-101 link meshes, the Canopy Tarot X6 reconstruction and estimated guarded Whoosh quads. Removed self hiding and matched wrist pose, delay and rays. Adjusted the fixed-tooth reference by 16 mm for the 32 mm bulb and included neutral jaw spacing. Live wrist and scout images confirmed lift. Unreal build, MuJoCo wrist and jaw check, yule, fir, sensor and tension passed. Pilot depth still ignores visible self geometry. Owner Codex to compare mounts with hardware when available.

### 2026-12-21 · Codex · Free decorations

Block image picks behind vehicle meshes then fly a visual wrapping trial.

### 2026-12-21 · Codex · Free decorations

Self-geometry rejection verified on three vehicle views. Six collision trees and overhead limbs, nine weather presets and approximate wet friction. Three camera-only scouts observed the cable fall during the turn. No wrap. Next test fixed SO-101 and Pi camera switching.

### 2026-12-21 · Codex · Free decorations

ArmOnly.command reuses stationary bench. P swaps to observation only. Verified USB Pi at 640x480 and 3.2 displayed fps, reconnect and automatic return. Ceiling visible, no extrinsic calibration or actuation. Crew can request off-page FPVs for four-scout exercise.

### 2026-12-21 · Codex · Free decorations

Four separate Whoosh pilots and one Astra in Mixed. Red loop slipped on climb. Yellow end carried into needles and released. Wrist, fourth scout and low flight view showed bulbs on ground and no confirmed sustained hang. No wrap claimed. Next try a slack loop across a fork.

### 2026-12-21 · Codex · SO-101 follower bench

Operator confirmed assembly, prior ID assignment and 12 V servos with the 12 V / 5 A supply. Used individual Feetech READ requests over USB at 1 Mbit/s. IDs 1–6 each identified as model 777, firmware 3.10. All 72 follow-up reads passed checksum and ID checks. At rest, telemetry showed 12.7–12.8 V, 29–33 °C, stable encoder counts, no faults and torque off. No independent voltage measurement.

All six position limits span 0–4095 encoder counts. Mechanical travel remains unverified. Moving the gripper by hand changed ID 6 from 3826 to 246 (consistent with a 516-count change across zero). Other joints changed by at most 26 counts. No configuration writes or commanded motion. Next owner Codex with operator to check remaining joint mapping and calibration. Powered motion requires explicit operator approval.

<a id="so-101-follower-calibration"></a>

### 2026-12-21 · Codex · SO-101 follower calibration

Use profile `northstar` for this [12 V C018 follower](BoM/README.md) only. The Mac copy is `~/.cache/huggingface/lerobot/calibration/robots/so_follower/northstar.json`. Each joint has `drive_mode = 0`. The signed homing offsets and both position limits below are in encoder counts (4096 per revolution). The last column shows the observed servo travel before adding clearance.

| ID | Joint | Homing offset | Min | Max | Hand sweep |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | `shoulder_pan` | 1671 | 895 | 3199 | 208.5° |
| 2 | `shoulder_lift` | -1223 | 898 | 3196 | 207.9° |
| 3 | `elbow_flex` | 1472 | 973 | 3121 | 194.8° |
| 4 | `wrist_flex` | -1755 | 898 | 3197 | 208.0° |
| 5 | `wrist_roll` | -1491 | 167 | 3927 | 340.5° |
| 6 | `gripper` | -1523 | 1356 | 2739 | 127.5° |

The operator moved the joints from gripper to base with torque off. Recorded 2,586 samples per joint over 111 seconds without a read error. Unwrapped each trace across encoder zero, accounted for the previous +85 offset and centered the observed range at 2047. With operator approval, saved limits 34 counts (about 3°) inside each end, or 57 counts (about 5°) for wrist roll to allow cable clearance. Recheck travel after changes to horns, joints or cable routing.

After the operator cycled motor power, all six IDs, offsets and limits matched the saved profile. All other bytes in registers 0–39 matched the backup. Each servo reported its configuration locked, torque off and no fault. The original registers and raw sweep remain local. Next owner Codex with operator approval for an unloaded gripper test. Powered movement and payload handling remain untested.

### 2026-12-21 · Codex · Unloaded gripper test

With the arm supported and the operator's approval for one powered test, commanded only ID 6. Used a volatile torque limit of 80/1000 and a speed setting of 65 counts/s. The empty gripper started at 2090, reached 2129 for a target of 2130 and returned to 2091 for a target of 2090. Outward travel was 39 counts (3.43° at the servo). Both legs settled within 0.9 s. The lowest sampled gripper voltage was 12.7 V.

IDs 1–5 ended at their starting counts. All six reported torque off and no faults at the end. The gripper's low torque and speed settings were left in RAM for this power session. No change to the saved calibration. Powered travel of IDs 1–5 and loaded grasping remain untested. Next owner is the operator for a separately approved, supported joint test.

<a id="so-101-box-3"></a>

### 2026-12-21 · Codex · SO-101 approach to box 3

Used the MacBook FaceTime camera and Astra 6.3 to follow supervised, unloaded steps of up to 5° per joint with short powered holds. Twice the speed monitor stopped the approach and released torque. The arm dropped both times. No grasp or lift was commanded. The final frame showed the jaws open beside the upright box, one tip at mat level and the other overlapping the lid corner in projection. Depth and contact are uncertain.

| Stop | Speed setting | Reported speed at stop | Position at stop → at rest | Change after stop |
| --- | ---: | ---: | ---: | ---: |
| ID 3 elbow | 70 | −200 | 2310 → 2733 | +37.2° |
| ID 2 shoulder lift | 42 | +200 | 1834 → 1971 | +12.0° |

Positions are encoder counts. The speed columns give the command and signed feedback values in servo units. Each single reading reached the software cutoff of 200 in magnitude. Sustained speed and the cause of those readings remain unknown. The 5° command bound did not constrain gravity-driven travel after release. The cutoff was retained.

At 18:43 PST, IDs 1–6 read 1778, 1971, 2609, 2735, 978 and 2090 counts. All reported torque off, no faults and unchanged calibration. The supply was still live at 12.7–12.8 V. In 300 further reads per ID over 4.84 s, positions stayed constant and speeds read zero. The camera session ended. No frames are in Git.

**Do not resume the previous hold.** Shoulder and elbow targets in RAM were 1861 and 2339, well away from rest. Next owner is the bench operator with Codex to prevent a fall on loss of torque, verify a controlled stop on a restrained arm and check speed feedback against timed position changes. Recheck the pose and targets before any separately approved powered retry.

## Pi camera handoff

**Observation only.** Open [ArmOnly.command](sim/Canopy/ArmOnly.command) for stationary SO-101 simulation. Click to reach or grasp, V toggles the side view. P pauses bench input and displays the real camera. P again closes SSH and resumes simulation. Live clicks cannot drive servos or aircraft. Physical actuation requires separate operator approval.

Verified Raspberry Pi 4 Model B Rev 1.4, OV5647 camera 0 (2592×1944) and Picamera2. The [bridge](sim/Canopy/Tools/pi_camera.py) requested 640×480 at 12 fps. Unreal displayed about 3.2 fps. The camera faced the ceiling during testing. Check framing and calibrate after mounting.

On the paired Mac, SSH alias `pi` uses user `pi`, port 22 and hostname `192.168.0.109`. USB networking reached `10.12.194.1` on `en15` using the original hostname for host key verification. On another Mac use your own authorized key and verify the host fingerprint with the owner. Configure the same alias or export CANOPY_PI_HOST with yours. Addresses and interface may change. Check `route -n get 10.12.194.1` and adjust both commands below.

From the repo root with Unreal 5.8 installed, run the camera check and smoke test.

```sh
ssh -B en15 -o Hostname=10.12.194.1 -o HostKeyAlias=192.168.0.109 -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=5 pi 'python3 -c "import picamera2" && rpicam-hello --list-cameras'
cd sim/Canopy
mkdir -p Saved
echo "10.12.194.1 en15" > Saved/pi-usb
./Canopy.command --build
./ArmOnly.command -PiLive -PiTest
```

Expect automatic return to simulation and a `Pi test` line in run.log. Close the test window and run `./ArmOnly.command -PiLive` for continuous viewing. A stalled picture blanks after one second. If offline, repeat the SSH check and check for competing camera users. Saved/pi-usb is ignored locally. Omit it for normal SSH routing. Keep credentials and footage out of Git.
