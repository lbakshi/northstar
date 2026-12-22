# Canopy

A standalone Unreal Engine 5.8 forest flight game for macOS. Open **Canopy.command** in Finder. It builds the game module if needed, then opens a 1280 × 800 window. The first launch may spend a few minutes compiling shaders. The Mac launcher expects Unreal in `/Users/Shared/Epic Games/UE_5.8` and a working Xcode toolchain. No local servers, network access or inference service are required for gameplay.

## Stationary arm for Astra

Open **Bench.command** or run `./Canopy.command -Bench`. This mode accepts ordinary mouse clicks. Skydive needs a view of the game window and a left-click action. No model or external service runs inside Canopy.

The arm starts folded beneath a fixed plate. The default view is wrist-only. **V** or the top-right camera button adds or removes the side camera. With external views enabled, **C** switches between the wide view and the wrist view with its inset. Disabling external views returns to the wrist camera and destroys the side capture. Reset preserves the current view.

Use `./Canopy.command -Bench -WristOnly` to prevent enabling either external view during a trial. This takes precedence over `-SideCam` and `-Wide`, which start with the inset or wide view respectively. The lock restricts camera access only. Aim assistance, exact object centers, material labels and simulated grip readings remain available. **R** or **Reset** restores the starting scene.

1. Click a ball for a centered attempt. Click a nearby table point to try an off-center grasp or nudge a ball. Unreachable targets are rejected.
2. Watch the aperture, contact force and compression. The controller checks the path, opens, descends, squeezes under force feedback, lifts and folds. During motion it ignores other targets.
3. Once holding, click to release. After a miss or slip, aim again. Dropped objects can bounce, push neighbors and settle in new locations.

| Sample | Mass | Contact stiffness | Pad friction | Expected centered trial |
| --- | ---: | ---: | ---: | --- |
| Orange foam | 35 g | 135 N/m | 0.85 | Substantial compression, slow recovery |
| Red rubber | 65 g | 1,400 N/m | 0.82 | Firm grip, higher rebound |
| Silver slick | 95 g | 2,600 N/m | 0.065 | Slides out as pads lift |

### Contact model and limits

[ContactBench.h](Source/Canopy/ContactBench.h) is independent of Unreal. It steps at 1 ms in metres, with +Z up, +X forward at zero pan and +Y right. The origin is on the table below the shoulder. The shoulder hangs 28 cm above the table. The empty and loaded fold aim 11 cm forward and 8 cm high. The planner samples the inverse kinematics path and commands a fixed tool pitch. The simulator supplies depth from a sphere or table ray intersection. No learned model, vision reconstruction or real device runs here.

Each pad uses spring and damping forces with a friction limit. The display shows the weaker of the two pad loads for the strongest pinch and the greatest current compression. The grip limit is an illustrative 1.25 N target. The ball positions evolve under gravity and impulses. Contact compression changes the grip aperture and the rendered shape. These are illustrative parameters and simplified translational proxies. There is no volumetric soft-body mesh, ball spin, full-link collision, joint torque simulation or hardware calibration. The virtual camera defaults are adjustable with `-ArmBack=-1.5 -ArmUp=20 -ArmPitch=-76 -ArmFov=94` in centimetres and degrees.

Run `./Canopy.command -BenchTest` and check for `BenchTest PASS` in run.log. It projects each target to pixels, exercises the click handler, verifies four lifts and releases plus one slip, and saves frames under Saved. From the repository root run `clang++ -std=c++17 tests/canopy/contact.cpp -o /tmp/canopy-contact && /tmp/canopy-contact` for contact, aim, material and collision tests.

### How much does accurate aim matter?

Run `clang++ -O2 -std=c++17 tests/canopy/aim_sweep.cpp -o /tmp/aim-sweep && /tmp/aim-sweep` from the repository root. The sweep offsets the commanded XY point after projection, using 16 equally spaced directions per nonzero radius for each of four liftable samples. It leaves the physical objects in place. Success requires HOLD and the intended object's center above 7 cm at five simulated seconds. The slick sample already slips on a centered attempt.

These deterministic trials isolate targeting sensitivity. They do not estimate camera accuracy or real grasp success. The next useful comparison is between exact target centers and estimates from wrist images with the same initial scenes. Score using simulator truth kept separate from controller inputs.

## Fly

Collect seven amber sample pods. The small amber chevron points to the next one. You can pick them up in any order. The first is within reach at spawn. Each catch saves a checkpoint. Impacts send you back to that checkpoint. The clock starts when you move or reach.

| Control | Action |
| --- | --- |
| W / S | Forward / backward |
| A / D | Strafe left / right |
| Space / Ctrl | Climb / descend |
| Q / E | Turn left / right |
| Shift | Hold for fine movement |
| C | Toggle between chase and overhead cameras |
| Left click | Reach toward a point in the camera view |
| P / R | Pause or resume / restart the run |

Hover slightly above and beside a pod. Click its orange body and hold position while the claw closes. The aircraft yaws for the arm because the shoulder has no pan drive. You keep control of flight during the reach. A click never commands translation. There is no range readout.

## Model and scope

The digital [Tarot X6 TL6X001](https://store.foxtech.com/x6-hexacopter-frame-tl6x001/) uses a 960 mm motor span, 328 mm center plates and 18-inch propeller span. The folding gear is represented in its retracted pose. The HUD shows pitch, roll, fore-aft center of mass relative to the deck center, and six thrust bars in hub order starting at the nose.

At 250 Hz the game uses the visible arm transforms to recompute the combined center of mass, roll and pitch inertia, and angular momentum due to link motion. The deck counterrotates as the arm moves. Each motor applies thrust about the current center of mass. A velocity controller commands tilt, with rate feedback and a slower trim that compensates for the arm's new position. Expect a brief tilt and rebound, then roughly level hover with unequal thrust. The camera stays horizon-stabilized.

These are game estimates. The model assumes a 4.5 kg airframe with 0.19 kg m² transverse inertia, 580 g of arm and mounting hardware represented by point masses, a 35 ms motor time constant, an 18 N limit per motor and 220 ms trim time constant. It uses small-angle roll and pitch dynamics with prescribed heading. It omits rotor gyroscopic precession, aerodynamic interference, servo load limits and payload retention. No parameters have been flight validated.

 Collision proxies cover the ground, trunks, obstacles, pickup stands and play boundaries. Pickup uses fingertip proximity to the clicked pod. Collected pods disappear. There is no force-based grasp or hardware interface.

- **Data/Canopy-X6.glb** contains the assembled drone and baseless arm in metres in the neutral pose.
- **Data/X6-adapter-mm.stl** is a 154 × 84 × 6 mm bridge. The inner pattern matches the cradle's 66 mm square. The outer pattern is an assumed 120 × 60 mm rectangle.
- **Data/SO101-cradle-mm.stl** is the pan-free lift cradle. The flange sits against the bridge, with the lift joint below the deck.

The X6 hole pattern, gear clearance, wiring, strength, and fasteners are unverified. Both meshes are simulation concepts and have no flight qualification.

## Assets and development

The modified arm uses [TheRobotStudio SO-101](https://github.com/TheRobotStudio/SO-ARM100/tree/141aea7bcac2744d92998e30268c413202a56f96/Simulation/SO101) meshes. The base and pan motor are removed and link meshes are simplified. See LICENSE-SO101.

Forest materials and scans are from Poly Haven under CC0. The scene uses [pine bark](https://polyhaven.com/a/pine_bark), [fir foliage](https://polyhaven.com/a/fir_tree_01), [fern](https://polyhaven.com/a/fern_02), [ground](https://polyhaven.com/a/forest_ground_04), [stump](https://polyhaven.com/a/tree_stump_01) and [mossy stone](https://polyhaven.com/a/rock_moss_set_01).

The generated assets are included. For source edits run `./Canopy.command --build`. Run `./Canopy.command -FlightTest` for automated flight checks, screenshots in Saved and logs in run.log. The pilot hovers for five seconds, reaches without movement input, deliberately misses a distant pod and then flies the course. Each BalanceTrace row records seconds since click, fore-aft CG in mm, pitch, roll and total tilt in degrees, angular speed in rad/s, front and rear thrust in N and deck displacement in cm. Add `-Proof` to capture the first reach in Saved/BalanceFrames. After the game exits, run `python3 Tools/check_flight.py run.log` before starting another session. Optional asset regeneration uses Tools/fetch.py followed by Tools/assets.py in the adjacent Skyarm environment with Pillow and fast-simplification available. Tools/material.py and Tools/textures.py are Unreal editor scripts used for the included materials and texture imports.

### SO-101 with a switchable Pi camera

Build once with `./Canopy.command --build`, then open `ArmOnly.command` for the stationary hanging bench. Press **P** to switch to the physical camera. Press **P** again to close SSH and resume simulation. Use `./ArmOnly.command -PiLive` to start in observation mode. The live picture replaces all simulated views and blocks bench input. It does not estimate arm pose, send servo commands or record video. A stalled feed blanks after one second. Toggle out and back to reconnect.

The Pi needs Picamera2 and a paired, noninteractive SSH login. Set CANOPY_PI_HOST to your SSH alias (default `pi`). For USB networking, put the Pi address and optional Mac interface on one line in ignored `Saved/pi-usb`, separated by a space. The USB connection checks the host key against the alias's configured hostname. Remove this file for normal SSH routing. A USB cable alone does not configure networking or camera access.

For a smoke test run `./ArmOnly.command -PiLive -PiTest`. Look for `Pi test` in run.log after multiple frames arrive and the view switches back. The displayed rate measures texture submissions. The requested stream is 640×480 at 12 fps, approximately 15 MB/s before SSH overhead.
