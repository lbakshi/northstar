# Northstar

Can Astra coordinate a drone swarm to set up a Christmas tree? We're starting with four bodies in simulation and building the SO-101 arm on the bench.

Read the [shared ledger](ledger.md) before picking up work. [Commit and push directly to `main`](AGENTS.md) by default. Track equipment in the [bill of materials](BoM/README.md).

## Where work belongs

| Path | Responsibility |
| --- | --- |
| coordination/ | Astra's shared view of the mission and task assignments |
| interfaces/ | Commands and observations shared across simulation and hardware |
| adapters/ | Translate those messages for Unreal or physical devices |
| sim/ | Unreal project, replaceable embodiment descriptions and task scenarios |
| embedded/ | Device-specific firmware for the arm and airframes |
| databases/ | Versioned schemas and migrations for mission records |
| tests/ | Interface checks and repeatable simulation runs |

## How Astra operates

Follow [Autonomous operation](AGENTS.md#autonomous-operation) for each body. Start with the device description, then check the connected sensors, actuators and controller. Keep a timestamped estimate of pose, surroundings and uncertainty. Compare each expected effect with fresh observations. If a capability is missing, inspect the implementation, build and test the change, then verify the effect on the intended device.

## First proposed simulation check

Give each vehicle a stable ID. Have Astra request views from three scouts, identify which view shows a target ornament, and direct the mothership to approach it. Record which vehicle produced each observation and whether each command completed. Repeat after changing one camera mount without editing the mission.

Keep geometry, mass, joints, sensors and available actions in versioned embodiment descriptions. Record the selected versions with each run. Start with placeholders and replace them as measurements arrive. Keep the scout count configurable. Hardware execution stays disabled by default.

## Christmas flight

Open [Christmas.command](sim/Canopy/Christmas.command) to fly the carrier, deploy Whoosh cameras and seat the star on the fir. See the [screen-only pilot brief and controls](sim/Canopy/CHRISTMAS.md).

## Astra’s workspace map

[Watch Astra check conflicting views](sim/workspace/README.md#check-conflicting-camera-views) in simulation. Compare the same first sign of movement with a faulty observation and a real change in the virtual scene. [Replay a longer scan](sim/workspace/README.md#how-astra-chooses-another-angle) to see why Astra chooses each extra angle and what evidence is still missing when it stops.

[Compare wrist-only, drone and fixed cameras](sim/workspace/README.md#compare-optional-cameras) on the same simulated scene. Extra cameras can join, leave and return as the wrist explores. The report separates wrist moves, images processed, coverage and surface accuracy.

Try [autonomous camera exploration](sim/workspace/README.md#autonomous-camera-exploration) to watch Astra build a map from scratch in an unfamiliar virtual scene. Each image informs the next camera move. The offline replay shows what Astra saw, how its map changed and why it stopped.

The [camera-only mapper](adapters/vision/README.md) builds a sparse 3D estimate from overlapping JPEGs, remembers landmarks across views and highlights areas that need another look. Its local viewer supports the Skydive wrist feed and Whoosh FPV observations. The seven-frame image rehearsal runs offline. Physical alignment and scale remain unverified.

Run `python3.11 -B -m sim.workspace --save sim/workspace/Saved` for two [offline 3D tabletop replays](sim/workspace/README.md). In `astra-active.html`, compare the simulated camera or full scene with Astra’s memory as it chooses another view of a hidden fork. Open `astra-replay.html` for the scripted sweep, duck lift and slip. Both use synthetic depth observations. No Pi, hardware, service or browser launch required.

## Stationary SO-101

Run `./sim/so101/practice setup` and then `./sim/so101/run-planner wrist` for [collision-aware routing from a simulated wrist image](sim/so101/planning/README.md). Add `--view` to watch the arm and the latest wrist observation in MuJoCo. Use `wrist-occluded` to see why Astra stops partway through a route.

Astra chooses how to explore, reach, grasp and recover. For a pickup, pair each wrist view with measured joint positions. Update the camera and gripper poses together. If the target is hidden, choose a viewpoint that can reveal it. If depth is uncertain, look for parallax from a different position. Coordinate joints when that helps keep the target visible or the arm clear of obstacles. Verify that the object moves with the jaws and remains held after lifting.

Use the [Mac handoff](docs/SO101-Mac-Handoff.md) for the same arm on either Mac and the [hardware guide](adapters/hardware/README.md#controller-capabilities) for the available interfaces. Use [coordinated pulses](adapters/hardware/README.md#coordinated-pulses) to plan several joint changes per observation. The [duck lift](ledger.md#wrist-camera-duck-pickup) used a separate supported loop. The reusable pulse ends unloaded.

Astra’s [stationary training workflow](adapters/hardware/README.md#automatic-training-records) publishes findings and stopped reads to the [ledger](ledger.md) and [physical section of the playbook](docs/SO101-Practice-Playbook.md#physical-session-lessons) together on `main`. Use `git pull --ff-only` on `main` on either Mac. Raw readings and ordinary diagnostics stay local.

For **joint practice without a camera**, use the [upright MuJoCo arm](sim/so101/README.md). Run `./sim/so101/practice setup` once, then `./sim/so101/practice demo` for nine motions or `./sim/so101/practice session` for Astra's feedback loop. This runs without Unreal, a connected arm or a model service.

For three isolated Astra sessions, follow [coordinated SO-101 practice](sim/so101/README.md#coordinated-astra-practice). The coordinator measures 30 practice cases and 20 held-out cases in simulation. See the [practice playbook](docs/SO101-Practice-Playbook.md) for measured corrections and stop rules.

For **offline bench simulation**, use the [SO-101 digital twin](sim/so101/twin/README.md). Run `./sim/so101/run-twin profile` to inspect the saved encoder ranges and provisional alignment. The twin compares position error, wrist paths and power loss separately from Astra's practice session.

For the [SO-101 safety rehearsal](sim/so101/safety/README.md), run `./sim/so101/run-safety rehearse` after practice setup. The independent supervisor accepts one simulated joint step at a time. Run `./sim/so101/run-safety accuracy` to [compare held and moving joint errors](sim/so101/safety/README.md#joint-accuracy-experiment) under different assumptions about mechanical play. Both simulated power cuts caused table contact. See the [physical measurements still needed](ledger.md#so-101-next-checks).

Open [Bench.command](sim/Canopy/Bench.command) for [point-and-click pickup](sim/Canopy/README.md#stationary-arm-for-astra). Click a ball to attempt a pickup with the suspended arm. Click again to release a held object. Reset restores all five samples. This runs entirely in simulation.

## Run the current simulator

[Canopy](sim/Canopy/README.md) is the single-vehicle Unreal 5.8 baseline. On macOS with Xcode and UE 5.8 installed, run `./sim/Canopy/Canopy.command`. The forest pickup course uses an X6 and a modified SO-101. The separate Christmas mode adds scout views and the topper task.

For optional geometry regeneration, install `sim/skyarm/requirements.txt` in a separate Python environment. Canopy and the upright practice session share the SO-101 model under `sim/skyarm/upstream`. Keep the original SO-101 license with derivatives.

## Desktop Vector

Run `python3 -B -m sim.vector` for [Astra’s offline Vector pilot](sim/vector/README.md). The model chooses each turn, drive or stop from fresh simulated feedback.
