# Northstar

Can Astra coordinate a drone swarm to set up a Christmas tree? We're starting with four bodies in simulation and building the SO-101 arm on the bench.

Read the [shared ledger](ledger.md) before picking up work. Track equipment in the [bill of materials](BoM/README.md).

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

For **joint practice without a camera**, use the [upright MuJoCo arm](sim/so101/README.md). Run `./sim/so101/practice setup` once, then `./sim/so101/practice demo` for nine motions or `./sim/so101/practice session` for Astra's feedback loop. This runs without Unreal, a connected arm or a model service.

For **offline bench simulation**, use the [SO-101 digital twin](sim/so101/twin/README.md). Run `./sim/so101/run-twin profile` to inspect the saved encoder ranges and provisional alignment. The twin compares position error, wrist paths and power loss separately from Astra's practice session.

For the [SO-101 safety rehearsal](sim/so101/safety/README.md), run `./sim/so101/run-safety rehearse` after practice setup. The independent supervisor accepts one simulated joint step at a time. Encoder feedback missed link errors, and both simulated power cuts caused table contact. [Physical retries remain paused](ledger.md#so-101-next-checks).

Open [Bench.command](sim/Canopy/Bench.command) for [point-and-click pickup](sim/Canopy/README.md#stationary-arm-for-astra). Click a ball to attempt a pickup with the suspended arm. Click again to release a held object. Reset restores all five samples. This runs entirely in simulation.

## Run the current simulator

[Canopy](sim/Canopy/README.md) is the single-vehicle Unreal 5.8 baseline. On macOS with Xcode and UE 5.8 installed, run `./sim/Canopy/Canopy.command`. The forest pickup course uses an X6 and a modified SO-101. The separate Christmas mode adds scout views and the topper task.

For optional geometry regeneration, install `sim/skyarm/requirements.txt` in a separate Python environment. Canopy and the upright practice session share the SO-101 model under `sim/skyarm/upstream`. Keep the original SO-101 license with derivatives.
