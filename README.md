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

## First proposed simulation check

Give each vehicle a stable ID. Have Astra request views from three scouts, identify which view shows a target ornament, and direct the mothership to approach it. Record which vehicle produced each observation and whether each command completed. Repeat after changing one camera mount without editing the mission.

Keep geometry, mass, joints, sensors and available actions in versioned embodiment descriptions. Record the selected versions with each run. Start with placeholders and replace them as measurements arrive. Keep the scout count configurable. Hardware execution stays disabled by default.

## Christmas flight

Open [Christmas.command](sim/Canopy/Christmas.command) to fly the carrier, deploy Whoosh cameras and seat the star on the fir. See the [screen-only pilot brief and controls](sim/Canopy/CHRISTMAS.md).

## Stationary SO-101

**The goal is for Astra to pilot the physical arm live.** Give Astra a task such as “pick up the box” and fresh camera and joint observations. Astra should work out which joints to move, in which direction and how far, then observe the result and decide whether to adjust, continue or stop. If the box shifts, Astra should notice and revise the approach on her own.

Keep task decisions with Astra. Do not train or hand-code a library of movements for her to select or sequence. The local controller handles motor timing, limits and independent stopping. The default adapter executes one supervised request at a time. The experimental [Pi session adapter](adapters/hardware/README.md#persistent-gripper-session) accepts successive gripper actions under one supervised envelope. Its automatic return and the scripted alignment demo are engineering checks. Live model control of the physical arm remains to be demonstrated.

**Sharing the same arm between Macs?** Start with the [SO-101 handoff](docs/SO101-Mac-Handoff.md). Run `python3 -m adapters.hardware.so101 reference` offline to load the measured travel, calibration and bench results. The [read-only adapter](adapters/hardware/README.md) saves observations for comparison after a supervised check. The arm [dropped twice on torque release](ledger.md#so-101-box-3). Powered retries remain paused pending independent support and operator verification.

For **one unloaded gripper or wrist movement**, run `python3 -B -m adapters.hardware.so101_motion` offline. The [supervised movement guide](docs/SO101-Supervised-Movement.md) covers the separate live adapter, restrained interruption test, direct step and measured return. The new controller has only been tested offline. For the [synthetic box alignment exercise](docs/SO101-Supervised-Movement.md#box-alignment-without-a-camera), run `python3 -B -m sim.so101.box_alignment`.

Astra’s [stationary training workflow](adapters/hardware/README.md#automatic-training-records) publishes findings and stopped reads to the [ledger](ledger.md) and [physical section of the playbook](docs/SO101-Practice-Playbook.md#physical-session-lessons) together on `main`. Use `git pull --ff-only` on `main` on either Mac. Raw readings and ordinary diagnostics stay local.

For **joint practice without a camera**, use the [upright MuJoCo arm](sim/so101/README.md). Run `./sim/so101/practice setup` once, then `./sim/so101/practice demo` for nine motions or `./sim/so101/practice session` for Astra's feedback loop. This runs without Unreal, a connected arm or a model service.

For three isolated Astra sessions, follow [coordinated SO-101 practice](sim/so101/README.md#coordinated-astra-practice). The coordinator measures 30 practice cases and 20 held-out cases in simulation. See the [practice playbook](docs/SO101-Practice-Playbook.md) for measured corrections and stop rules.

For **offline bench simulation**, use the [SO-101 digital twin](sim/so101/twin/README.md). Run `./sim/so101/run-twin profile` to inspect the saved encoder ranges and provisional alignment. The twin compares position error, wrist paths and power loss separately from Astra's practice session.

For the [SO-101 safety rehearsal](sim/so101/safety/README.md), run `./sim/so101/run-safety rehearse` after practice setup. The independent supervisor accepts one simulated joint step at a time. Run `./sim/so101/run-safety accuracy` to [compare held and moving joint errors](sim/so101/safety/README.md#joint-accuracy-experiment) under different assumptions about mechanical play. Both simulated power cuts caused table contact. [Physical retries remain paused](ledger.md#so-101-next-checks).

Open [Bench.command](sim/Canopy/Bench.command) for [point-and-click pickup](sim/Canopy/README.md#stationary-arm-for-astra). Click a ball to attempt a pickup with the suspended arm. Click again to release a held object. Reset restores all five samples. This runs entirely in simulation.

## Run the current simulator

[Canopy](sim/Canopy/README.md) is the single-vehicle Unreal 5.8 baseline. On macOS with Xcode and UE 5.8 installed, run `./sim/Canopy/Canopy.command`. The forest pickup course uses an X6 and a modified SO-101. The separate Christmas mode adds scout views and the topper task.

For optional geometry regeneration, install `sim/skyarm/requirements.txt` in a separate Python environment. Canopy and the upright practice session share the SO-101 model under `sim/skyarm/upstream`. Keep the original SO-101 license with derivatives.

## Desktop Vector

Run `python3 -B -m sim.vector` for [Astra’s offline Vector pilot](sim/vector/README.md). The model chooses each turn, drive or stop from fresh simulated feedback.
