# Christmas flight

Open [Christmas.command](Christmas.command) on macOS after building with `./Canopy.command --build`. The new game mode uses the same Canopy project. It runs locally without a robot or online services.

## Screen-only pilot brief

Your goal is to put the gold star from the bucket onto the fir and leave it supported after releasing it. Use only the game window. Select Astra to operate the carrier. You may launch additional camera-only Whoosh scouts to inspect the tree, grip or result.

1. Click the gold star among the string lights. Watch for CARRY. Moving the active carrier by hand interrupts guided flight.
2. Aim at the very top of the thin central stem and click. Wait for ALIGNED. This means the carrier reached your requested point. It does not guarantee the socket will catch.
3. Inspect the tool camera or launch a Whoosh. Switch back to Astra and release. Check for SEATED after the star settles and inspect from a scout. If you miss, pick up the star again or reset.

| Keys | Action |
| --- | --- |
| W A S D | Fly relative to the active camera's heading |
| Space / Ctrl | Ascend / descend |
| Q / E | Turn left / right |
| T / G | Look up / down in flight view |
| Shift | Fine movement |
| C | Switch forward and downward cameras |
| N | Launch a camera-only Whoosh and switch to it |
| Tab | Cycle Astra and launched Whoosh feeds |
| F | Release from Astra |
| R | Reset the mission |

The top controls also accept clicks. A and W01 through W12 identify individual feeds. Inactive vehicles brake and hover. The pilot does not need to keep a mouse button down during assisted motion.

## Verification

From the repository root run the following checks.

```sh
clang++ -std=c++17 -O2 tests/canopy/yule.cpp -o /tmp/yule && /tmp/yule
clang++ -std=c++17 -O2 tests/canopy/fir.cpp -o /tmp/fir && /tmp/fir
cd sim/Canopy
./Canopy.command --build
./Christmas.command -YuleTest
grep 'YuleTest PASS' run.log
```

The Unreal check projects the known geometry into pixels. This verifies input routing and simulation behavior independently of visual recognition. Screenshots go to Saved/Yule*.png. Logs use simulated seconds, vehicle ID, control phase and world coordinates in metres. The engine-independent model uses X forward at yaw zero, Y right and Z up.

## Scope

The controller gets simulated range on a click, assists pickup, and preserves lateral aiming error for placement. It does not infer depth from RGB. The vehicle is a hover proxy with a compliant pickup point. The arm, propeller aerodynamics and motor control are outside this mission.

The tree has 111 flexible boughs and 244,053 individually simulated needle tips. Contact bends nearby blades and boughs. An expanding wake approximates airflow below hovering vehicles. Physics runs at 120 Hz of simulated time with a broad-phase check to skip distant foliage. The lights use constrained particles with unequal bulb and cord mobility, clips, gravity and separation between turns. The star rests on a central spool inside the bucket. The star must pass its socket over the leader and settle under gravity. These are estimates for testing interaction. No live tree, material, vehicle or camera measurements have been fitted.


The blades are tapered proxies with a single bending mode. Twigs share their bough response. Rotor wash is an estimate, without a fluid solver. Collision uses simplified contact volumes. The socket has a finite capture radius and compliant support, and the topper uses a reduced tilt model. The lights can move and collide but cannot be manipulated independently yet.
