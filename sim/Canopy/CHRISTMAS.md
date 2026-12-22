# Christmas flight

Open [Christmas.command](Christmas.command) on macOS after building with `./Canopy.command --build`. The new game mode uses the same Canopy project. It runs locally without a robot or online services.

## Screen-only pilot brief

Your goal is to put the gold star from the bucket onto the fir and leave it supported after releasing it. Use only the game window. Select Astra to operate the carrier. You may launch additional camera-only Whoosh scouts to inspect the tree, grip or result.

1. Select the center of the gold star in Flight. Wait for HOVER and press F to grip.
2. Lift with Space until clear of the tree. Click the thin central stem at its highest point. Wait for HOVER. F releases the payload. Check for STAR SEATED and confirm from a scout.
3. Each image click commands a single point using simulated range. There is no route planner. Keep the path clear. Keyboard motion interrupts the selected vehicle's point command.

Use N to add a scout, Tab or a header to select a pilot, WASD to move, Space to climb, Ctrl or X to descend, Q/E for yaw, T/G for pitch, Shift for precision, B to brake and R to reset. Both top feeds belong to Astra. Three scouts are visible per page. Tab cycles through all pilots.

## Local concurrent pilots

Launch with `./Christmas.command -YuleCrew` to accept local point inputs. Assign one writer per visible feed and coordinate the two Astra feeds. Use a normalized image position measured from the top left, excluding the header. For example, from sim/Canopy, a center click on Flight is

```sh
echo '0.5 0.5' >Saved/Yule-0.tmp && mv Saved/Yule-0.tmp Saved/Yule-0.point
```

Feed 0 is Flight, 1 Arducam, 2 Whoosh 01 and so on. Each file is a single replaceable input, expires after two seconds and leaves keyboard focus unchanged. Use this path for remote pointers on macOS where synthetic clicks can land in another view. Keyboard focus is shared. Logs use simulation seconds and metres with X forward at zero yaw, Y right and Z up.

## Pi profile

Tools/measure_ov5647.py samples on the Pi. The simulated 640×480 Arducam repeats 240 measured delivery intervals, skips missed deadlines and uses an estimated five-tap blur on each axis before adding noise and approximates translation delay and brightness-dependent YUV noise. Actual FPS depends on rendering. This one scene supplies no calibration for focus, lens geometry, changing illumination, rolling shutter, encoding or network latency.

## Scope

The controller gets simulated range on a click, assists pickup, and preserves lateral aiming error for placement. It does not infer depth from RGB. The vehicle is a hover proxy with a compliant pickup point. The arm, propeller aerodynamics and motor control are outside this mission.

The tree has 111 flexible boughs and 244,053 individually simulated needle tips. Contact bends nearby blades and boughs. An expanding wake approximates airflow below hovering vehicles. Physics runs at 120 Hz of simulated time with a broad-phase check to skip distant foliage. The lights use constrained particles with unequal bulb and cord mobility, clips, gravity and separation between turns. The star rests on a central spool inside the bucket. The star must pass its socket over the leader and settle under gravity. These are estimates for testing interaction. No live tree, material, or vehicle measurements have been fitted.


The blades are tapered proxies with a single bending mode. Twigs share their bough response. Rotor wash is an estimate, without a fluid solver. Collision uses simplified contact volumes. The socket has a finite capture radius and compliant support, and the topper uses a reduced tilt model. The lights can move and collide but cannot be manipulated independently yet.
