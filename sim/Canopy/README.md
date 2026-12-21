# Canopy

A standalone Unreal Engine 5.8 forest flight game for macOS. Open **Canopy.command** in Finder. It builds the game module if needed, then opens a 1280 × 800 window. The first launch may spend a few minutes compiling shaders. The Mac launcher expects Unreal in `/Users/Shared/Epic Games/UE_5.8` and a working Xcode toolchain. No local servers, network access or inference service are required for gameplay.

## Stationary arm for Astra

Open **Bench.command** or run `./Canopy.command -Bench`. This mode accepts ordinary mouse clicks. Skydive needs a view of the game window and a left-click action. No model or external service runs inside Canopy.

Every launch and reset starts with the arm folded and the empty jaws closed. The jaws open during the reach. After lifting, the arm returns to the same folded pose with the jaws around the ball. The wrist camera moves with the gripper. The upper-left inset shows the same arm live from a fixed side camera. Aim in the main view. Press **C** for the wide diagnostic camera or start with `./Canopy.command -Bench -Wide`. The view can change mid-grasp without changing the selected target.

1. Wait for READY. Choose the center of one orange ball in the current image. Mint brackets confirm aim on hover. Click once.
2. Watch the status as the arm reaches, lowers, closes, lifts and draws inward. Additional target clicks are ignored. An empty click leaves the arm ready for another try.
3. Confirm HOLDING and check that the ball moved with the claw and its stand is empty. RESET restores the whole scene at any time. R does the same.

### Virtual camera v1

The defaults are illustrative. They do not represent measured UC-346 optics or the unprinted Standard mount. Try `./Canopy.command -Bench -ArmBack=5 -ArmUp=15 -ArmPitch=-56 -ArmFov=90`. Back and up are centimetres from the grasp center in a frame that follows pan with Z up. Pitch is degrees from horizontal, negative down. Fov is horizontal degrees. These settings affect the image and aiming ray only. No physical camera is opened.

The simulator intersects the camera ray with three known spheres. It supplies their depth. The independent policy in `Source/Canopy/BenchPolicy.h` interpolates tool poses in centimetres and radians. The Unreal adapter solves joint angles for an upright version of the existing arm with a simulated pan axis and placeholder base. The table is Z=0, +X is forward at zero pan, +Y is right. A grasp requires the tool center to come within 5 mm of the target at closure. The ball then follows the tool to (12, 0, 9.5) cm. This is a kinematic approximation without collision, force, slip or hardware control.

Run `./Canopy.command -BenchTest` and check for `BenchTest PASS` in run.log. It projects the targets to pixels, exercises the click handler, and saves ready and held views under Saved. For the standalone policy test, run `clang++ -std=c++17 tests/canopy/bench.cpp -o /tmp/canopy-test && /tmp/canopy-test` from the repository root.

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
