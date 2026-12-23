# Christmas flight

Open [Christmas.command](Christmas.command) on macOS after building with `./Canopy.command --build`. The new game mode uses the same Canopy project. The launcher compiles a native bridge using clang++ and the MuJoCo 3.4.0 macOS library. First launch needs python3 with pip and network access to fetch the wheel under Saved/mj. Only its C headers and dylib are used. No Python interpreter runs in the physics loop. Rebuild Unreal after changing shared headers. Run one simulation per checkout.

## Screen-only pilot brief

Your goal is to put the gold star from the bucket onto the fir and leave it supported after releasing it. Use only the game window. Select Astra to operate the carrier. You may launch additional camera-only Whoosh scouts to inspect the tree, grip or result.

1. Fly over the bucket and pitch down to locate the loose star. Select its center. Wait for hover, press F to close and allow time for the jaw to settle.
2. Lift with Space until clear of the tree. Click the thin central stem at its highest point. Wait for HOVER. F releases the payload. Retreat, inspect multiple camera angles and judge whether the star remains supported. The simulator supplies no placement verdict.
3. Each image click commands a single point using simulated range. There is no route planner. Keep the path clear. Keyboard motion interrupts the selected vehicle's point command.

Use N to add a scout, Tab or a header to select a pilot, WASD to move, Space to climb, Ctrl or X to descend, Q/E for yaw, T/G for pitch, Shift for precision, B to brake and R to reset. Both top feeds belong to Astra. Three scouts are visible per page. Tab cycles through all pilots.

Select joints 1–5 for shoulder pan, lift, elbow, wrist flex and roll. Hold J/L to adjust the selected target. Select 6 to inspect jaw torque and use F to operate the grip. The bottom strip shows six thrust readings in newtons starting at the nose, actual joint angle and actuator torque, tool reaction magnitude and maximum segment tension. These are engineering diagnostics. Camera pilots should use the separate feeds for task assessment.

## Local concurrent pilots

Launch with `./Christmas.command -YuleCrew` to accept local point inputs. Assign one writer per visible feed and coordinate the two Astra feeds. Use a normalized image position measured from the top left, excluding the header. For example, from sim/Canopy, a center click on Flight is

```sh
echo '0.5 0.5' >Saved/Yule-0.tmp && mv Saved/Yule-0.tmp Saved/Yule-0.point
```

Feed 0 is Flight, 1 Arducam, 2 Whoosh 01 and so on. Each file is a single replaceable input, expires after two seconds and leaves keyboard focus unchanged. Use this path for remote pointers on macOS where synthetic clicks can land in another view. Keyboard focus is shared. Logs use simulation seconds and metres with X forward at zero yaw, Y right and Z up.

## Untangled lights trial

From sim/Canopy launch `./Christmas.command -YuleCrew`. This puts one straight 5.21 m strand on the floor. Press N three times and Tab once to return keyboard focus to Astra. Assign pilots to 2, 3 and 4. Each pilot can run `python3 Tools/pilot.py 2` with their feed number to request a fresh onboard PNG and `python3 Tools/pilot.py 2 0.5 0.5` to send one center click. Only visible feeds respond. Each snapshot replaces the previous one for that feed under Saved. Pilot observations contain no world coordinates. The simulator uses depth internally to translate clicks into flight.

Aim at a bulb, check the downward feed, grip with F and lift with Space. F releases. Both tails can slide. A fast move or snag can exceed the estimated friction budget.

## Pi profile

Tools/measure_ov5647.py samples on the Pi. The simulated 640×480 Arducam repeats 240 measured delivery intervals, skips missed deadlines and uses an estimated five-tap blur on each axis before adding noise and applies the estimated sensor delay to buffered wrist images and their pointing rays and brightness-dependent YUV noise. Actual FPS depends on rendering. This one scene supplies no calibration for focus, lens geometry, changing illumination, rolling shutter, encoding or network latency.

## What appears in each camera

* Flight uses a virtual mast on the deck and follows deck attitude. The visible forward boom, motor and blade are parts of the vehicle. The five frame meshes come from Canopy’s dimension-based Tarot X6 reconstruction in Tools/assets.py. The blade shapes, spin rates and camera hardware are illustrative.
* The wrist view uses a bracket estimate relative to the gripper body. Both fingertips, the servo and nearby objects can occlude the target. Physics/visuals.py caches body-local shells and motors from the upstream SO-101 visual STLs in Saved/SO101. The full base, pan joint and moving jaw follow MuJoCo body poses. The nominal pickup point targets the center of a 32 mm bulb measured from the fixed tooth. The grip still approximates pad contact.
* Whoosh uses an estimated four-rotor guarded scout. Its forward guards enter the FPV view. The actual scout and lens mounting dimensions remain unverified.

All feeds render their own vehicle. Point commands reject visible parts of the camera vehicle using the sampled pose. Other scene depth remains approximate. Visual meshes do not add rigid body contacts.

## Task physics v1

The Christmas launcher selects the X6 model. MuJoCo advances the floating deck, six thrust sites and the inverted six-joint SO-101 at 480 Hz. The velocity and attitude controllers drive the mixer with a 35 ms motor lag and 18 N limit per motor. Nominal estimates are a 4.5 kg deck and a 0.96 m motor span. The arm uses the full base and pan joint from the vendored [SO-101 model](../skyarm/upstream/arm.xml). Regenerate the compact MJCF with `python3 Physics/model.py`. Simplified contact shapes cover the deck, booms, arm, trunk, bucket wall and floor. Scouts retain lightweight flight dynamics. Other Canopy modes are unchanged.

The 120 Hz task loop exchanges tool velocity and world-frame force with MuJoCo. Force is applied at the gripper site on the next tick. F selects a candidate within 58 mm. A compliant jaw model estimates normal force from thickness and joint angle. Friction limits transport and excessive slip breaks contact. This approximates grasping without individual finger contact patches. The 74 g pressed star has free rotation, approximate inertia and sampled contacts. There is no socket or retention logic.

The 5.207 m strand uses 128 particles, 12 g/m wire, 32 bulbs of 3 g each, 120 N axial rigidity and 1.1 N maximum grip friction. Four substeps per tick solve unilateral XPBD stretch with 24 iterations each. Each link reports tensile force from the constraint multiplier divided by squared substep time. Slack carries zero axial load. The cord exchanges contact with flexible wood and can slide across it. Needle deflection and rotor wash are approximations. Discrete contact can miss fast crossings. Cable twist, prop strikes, calibrated electrical current, thermal limits and detailed jaw geometry are outside this model. All material and motor numbers are estimates. The wrist camera rotates and translates with the fixed jaw. Image points use simulated range.

## Checks

From sim/Canopy after first launch run `bash Physics/build.sh Physics/check.cpp -o Saved/check && Saved/check` for hover, payload, joint motion, thrust saturation and a coupled strand lift with three scouts. From the repo root compile tests/canopy/{yule,fir,tension,sensor}.cpp individually with C++17. The tension check suspends the strand from a stronger clamp, compares its reaction against weight after ten seconds and then reduces grip to test slip.

Press C to cycle forest conditions or launch with -Weather=Mixed. Options include Clear, Mixed, Overcast, Gusts, Wet, Fog, Dusk, Backlit and Squall. Wind loads and wet contact friction are estimates. Six foreground trees and overhead limbs have collision proxies. Distant forest is scenery.

## Benchmark prompts and pilot setups

From sim/Canopy, give the pilot the exact prompt file and use a setup name that identifies the model, reasoning level, tools, camera access and crew arrangement. The coordinator fingerprints the file and launches the simulation. It does not launch an agent or verify which instructions the pilot used. Keep the same task and a separate Computer Use judge across trials. No physical commands are involved.

```sh
python3 Tools/benchmark.py run --prompt prompts/survey.txt --setup astra-high-cua --weather Mixed --scouts 4 --seconds 300
```

The launcher builds Unreal and prints a trial ID. It starts with Astra and the requested scouts, default four. Reset, weather changes and adding scouts are locked for the trial. Pilot normally. Time starts on the first render tick and includes reasoning, control, observation and judgment. The judge uses only the displayed cameras, never the clock file or internal state. After release, back away and inspect at least two sides. For wrap, verify a complete supported turn around the fir. For --task star, verify the released star stays on top. Use partial for visible incomplete placement, failed for a clear miss and inconclusive for insufficient visibility. Submit once from a second terminal in sim/Canopy, replacing TRIAL_ID and the example observation.

```sh
python3 Tools/benchmark.py finish TRIAL_ID failed "Flight shows the cable on the ground. Whoosh 02 sees bare branches."
python3 Tools/benchmark.py report
```

Unreal checks at roughly 100 ms intervals and closes on judgment or deadline. Deadline wins a tie. Results live under ignored Saved/trials by trial ID. run.json records the setup, revision, source and prompt hashes. judge.json records the visual verdict. clock.json records elapsed wall and simulation seconds, closest estimated gap, peak closing speed and first major event. Aircraft 0 is Astra. Other IDs identify scouts, with -1 ground, -2 grove, -3 fir trunk and -4 excessive tilt.

Compare [survey](prompts/survey.txt) and [slack](prompts/slack.txt) in alternating order with fresh pilot sessions. Repeat equal counts within each weather preset. Change only one factor at a time. Reports separate task, weather, time budget, runtime input hash and display size. A setup with interrupted or open runs sorts last. Among complete sets prefer higher visual success without a major event, then lower major rate, then lower average cost, then less near-hazard time. Cost charges the full budget for every attempt except a success without a major event. Median seconds covers those successes alone. Brackets give exploratory 95% Wilson intervals in percent assuming independent attempts. A single clean run is weak evidence.

Risk v1 uses approximate spheres for the carrier, rotor hubs and scouts against each other, the ground, solid grove members and the fir trunk. Near seconds count simulated time within 10 cm of any hazard. Contacts count transitions into overlapping or imminent contact across the fleet. A predicted contact at 1 m/s or faster normal closing speed or carrier tilt beyond 60 degrees flags the run as major. These are proposed simulation thresholds. The monitor uses translational velocity and omits angular blade motion, flexible needles, arm collisions, cable entanglement, dropped loads and damage. Safe in the report means no major flag during a successful attempt. It is not a hardware safety assessment.

### Visual milestones for wrap trials

Have the pilot check that Astra is selected before keyboard inputs and hold the first lift for three seconds. The independent Computer Use judge checks live camera views for the final verdict as above. During timed trials Canopy also archives half-resolution flight (0) and delayed wrist (1) frames about once per second under Saved/trials/TRIAL_ID. Names give elapsed wall milliseconds at display sampling. No score or physical camera feed is embedded. Inspect these frames after the run to document progress, including on timeout.

| Stage | Visual evidence |
| --- | --- |
| approach | A bulb or cord segment within the open jaws at pickup range |
| grasp | Jaws visibly close on the strand with a bulb or cord retained |
| lift | Strand suspended clear of the ground for at least two seconds |
| transport | Suspended strand visibly carried to the fir |
| release | Open jaws withdrawn and strand still supported on branches for at least two seconds |
| wrap | Supported full turn confirmed from multiple angles with an on-time success verdict |

Record only confirmed stages. Use the earliest convincing images, two or more separated by at least two seconds for lift and release. The last cited image timestamps confirmation. Omitted stages count as unconfirmed. The written explanation should distinguish missing evidence from an observed failure. Example with illustrative filenames, replacing TRIAL_ID and frame names with the actual run values.

```sh
python3 Tools/benchmark.py review TRIAL_ID "White bulb gripped and suspended against receding ground, later fell." approach=view-000015020-1.png grasp=view-000017040-1.png lift=view-000018100-1.png,view-000021260-1.png
python3 Tools/benchmark.py report
```

One review per run. For no confirmed progress, submit an explanation alone. The report shows reviewed runs over total attempts, counts per milestone and median seconds among confirmations. Visual reviews never override timeout, incident flags or final verdict. Compare only groups with equal review coverage. Timing includes pilot and tool latency. These images show sampled evidence and can miss short events.
