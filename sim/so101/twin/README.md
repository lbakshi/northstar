# SO-101 offline bench twin

**Use this twin to compare simulated movements. Absolute gripper position remains provisional.** The recorded encoder sweep verifies the saved count ranges. Applying the assumed link angles to the last resting snapshot places the tool point 4.45 mm below the model table. Use [fresh measurements](../../../ledger.md#so-101-next-checks) for physical control.

The twin loads a private copy of the [upright arm](../../skyarm/upstream/arm.xml) and adds a horizontal plane at Z = 0. It has no hardware, camera, aircraft or training interface. The [practice session](../README.md) still uses the original model. These studies use scripted calculations and MuJoCo dynamics. They do not score Astra.

## Reproduce the studies

From the Northstar root, run `./sim/so101/practice setup` once if this checkout has no simulation environment. Each command below prints one JSON report and works from tracked files alone.

```sh
./sim/so101/run-twin profile
./sim/so101/run-twin pose 1770 1882 2315 2766 1053 2091
./sim/so101/run-twin uncertainty --samples 4096 --seed 101
./sim/so101/run-twin motion
./sim/so101/run-twin stops
./sim/so101/run-twin heights --seed 101
./sim/so101/run-twin calibration --trials 100 --seed 20261222
./sim/so101/run-twin robustness --trials 100 --seed 20261222
./sim/so101/run-twin robustness --trials 100 --seed 20261223
```

For the optional local audit, substitute the path to the December 21 archive. The command reads only `northstar.json`, `original-calibration.json` and `manual-travel.csv`. It checks both profiles, timestamp order, integer counts, continuity and both end margins. It never writes to the archive.

```sh
./sim/so101/run-twin audit /path/to/so101-bench-20261221
sim/so101/Saved/venv/bin/python -B -m unittest discover -s tests/simulation -v
```

Keep reports in the ignored `sim/so101/Saved/` directory. Numbers below use MuJoCo 3.4.0, NumPy 2.4.6, the 2 ms step and profile [northstar-so101-bench-v1](bench-v1.json). Times are elapsed simulation seconds unless labeled otherwise.

## 1. What the calibration gives us

The joint order is shoulder pan, shoulder lift, elbow flex, wrist flex, wrist roll and gripper. The [saved profile](../../../ledger.md#so-101-follower-calibration) has 4,096 counts per revolution. The archived sweep covered 2,586 samples per joint over 111.055 s. Its observed extrema extend 34 counts beyond each saved end, or 57 counts for wrist roll.

- **Saved counts** go directly into `pose`. Use `--original` only for old sweep counts. That conversion applies `(old + 85 - signed_homing_offset) % 4096` once.
- **Assumed alignment** uses positive count directions and model angles of `[0, 0, -5, 0, 0, 47]` degrees at count 2047. Each angle changes by `(saved - 2047) × 360 / 4096`. A snapshot outside the intersection of saved, joint and actuator ranges fails without clipping.
- **Tool point** is the model's `gripperframe` site. XYZ is in millimeters from the fixed base, with +X forward at neutral, +Y left and +Z up. Orientation uses a WXYZ quaternion. Finger surfaces can contact the table even with a positive site height.

At the same recorded resting counts, elbow midpoint assumptions of −10°, −5° and 0° put the site at +4.11, −4.45 and −11.22 mm respectively. All three show a collision. The rest snapshot is used only for this static check. It does not establish link zeros, jaw geometry or mat height.

## 2. Where encoder estimates lose precision

Each row uses the same 4,096 synthetic poses, uniformly sampled in the interior of the shared joint ranges. We rejected 2,307 candidates with contact or a tool height below 60 mm. Error is Euclidean distance between the true and estimated tool sites in the model. Every row includes count rounding. The perturbations are assumptions for sensitivity analysis.

| Assumed perturbation | Median | 95th percentile | Within 5 mm |
| --- | ---: | ---: | ---: |
| Rounding alone | 0.19 mm | 0.40 mm | 100% |
| Independent ±2 tick integer noise | 0.94 mm | 2.00 mm | 100% |
| Shoulder lift offset of +11 ticks (0.97°) | 5.67 mm | 6.91 mm | 30.2% |
| Either side of ±6 ticks of play per joint | 3.85 mm | 7.91 mm | 67.6% |
| Offset, noise and play together | 5.83 mm | 13.14 mm | 41.5% |

The reversal trace separately models an elbow changing direction. In this example the link stays still for 12 ticks before it follows the motor back. The assumed play is applied in the estimator study only. Motion and stopping use the stock rigid joints.

Gravity is a separate tracking experiment. With identical position targets, 12 paired 0.2 s holds had median drift of 0.178 mm with gravity and zero with gravity disabled. Neither group made contact. The model's position gains and friction remain unverified.

## 3. Rotate the wrist while holding the tool near one point

The synthetic target is (330, 30, 285) mm. Wrist flex, roll and jaw change from (−28°, 35°, 22°) to (28°, −35°, 8°). All paths share endpoints, 2 s of movement and 0.3 s to settle. The direct path interpolates joint angles. A damped Jacobian solver adjusts the first three joints at 41 knots. The comparison tries 25%, 50%, 75% and 100% correction with smoothstep and trapezoidal speed profiles. The latter spends 10% of move time accelerating and 10% decelerating.

| Path | Peak drift | Total travel | Peak torque | Work |
| --- | ---: | ---: | ---: | ---: |
| Direct, smoothstep | 8.809 mm | 177.758° | 0.7554 N·m | 1.3386 J |
| 50%, trapezoidal | 4.431 mm | 179.761° | 0.7219 N·m | 1.2393 J |
| 100%, smoothstep | 0.348 mm | 183.804° | 0.8112 N·m | 1.3759 J |

**Choose half correction for the lowest work within 5 mm on this exercise.** Full smoothstep correction gives the smallest peak drift. Work sums absolute simulated actuator torque times angular speed over time. It measures mechanical effort. Battery use, heating and wear remain unknown.

The JSON includes all candidates and both selected paths in model degrees. Candidates must improve peak drift, remain in bounds, avoid contact and finish within 0.25° and 1°/s per joint. The comparison caps travel, work and peak torque at 1.30, 1.50 and 1.25 times the direct result respectively. These are simulation selection rules. No candidate touched the table or itself.

## 4. What happens after a stop

The two starting snapshots come from the earlier [pre-stop simulation](../../../ledger.md#so-101-bench-lessons). They approximate the two incidents. The actual recorded changes were 37.2° at the elbow and 12.0° at shoulder lift from trigger to rest. Only one joint's trigger count is known per incident. The signed speed flags were in servo units and do not give a reliable initial angular velocity.

Each strategy runs 54 cases, combining two snapshots, three elbow midpoints, friction loss at 0.5×, 1× and 2×, and assumed initial speed of −20, 0 or +20°/s at the triggering joint. Other joints start at rest. The arm carries no load. A pass requires 1.5 s without contact or range violations, no joint moving more than 5° from its start and all joint speeds at or below 1°/s for the final 0.2 s. A contact ends measurement immediately, so the reported drops exclude subsequent motion.

| Simulated strategy | Passed | Table hits | Largest tool drop |
| --- | ---: | ---: | ---: |
| Disable actuators immediately | 0/54 | 54 | 93.0 mm |
| Ramp velocity to zero over 120 ms and keep holding | 54/54 | 0 | 4.5 mm |
| Same hold, disable actuators at 350 ms | 0/54 | 54 | 92.9 mm |
| Independent catch after 50 ms | 54/54 | 0 | 12.2 mm |
| Independent catch after 150 ms | 54/54 | 0 | 31.0 mm |
| Independent catch after 250 ms | 1/54 | 0 | 51.3 mm |

**Holding only helped while power remained available.** First table contact occurred 0.410–0.748 s after immediate cutoff and 0.762–1.106 s from the start with delayed cutoff. The 18 immediate cuts from rest took 0.428–0.722 s, consistent with the earlier 1 ms study. The simulated hold starts at the current state and never reuses old controller targets.

The hypothetical catch disables actuation at time zero. After the delay it applies independent spring and damping torques about each joint's position at engagement. The assumed values are 25 N·m/rad, 2 N·m·s/rad and a 2 N·m cap per joint. At 250 ms, 53 of 54 cases exceeded the excursion limit despite avoiding the table. These experiments do not establish a physical brake design, a safe response time or permission for powered trials.

## 5. Predicting gripper position at five heights

**With both joint zeros varied across ±1°, 71.8% of the at-height predictions were within 5 mm.** The share fell from 76.2% at the lowest targets to 64.5% at the highest. With correct alignment, the largest error at any of these heights was 0.56 mm.

The [estimator](encoder_fk.py) copies the nominal arm geometry at construction. Its only input at prediction time is a batch of six integer encoder counts per observation. It applies the saved calibration and composes the link transforms with NumPy. The tool site is on the fixed gripper body, so opening the jaw alone leaves its position unchanged. The [experiment](heights.py) uses simulated joint states to generate counts and scores predictions against MuJoCo's tool site. The estimator never receives the target, timestamps, hidden offsets or simulated pose. This measures current position using a known arm model. No Astra training or camera input is involved.

### Error by target height

The table uses the full grid of 441 shoulder lift and elbow offset pairs within ±1° each, including count rounding. The first two error columns measure 3D distance. The third isolates absolute vertical error.

| Height | Median | 95th percentile | Vertical 95th | Within 5 mm in 3D |
| ---: | ---: | ---: | ---: | ---: |
| 100 mm | 2.97 mm | 7.52 mm | 7.20 mm | 76.2% |
| 175 mm | 3.01 mm | 7.60 mm | 7.60 mm | 75.7% |
| 250 mm | 3.14 mm | 7.99 mm | 7.66 mm | 73.3% |
| 325 mm | 3.37 mm | 8.62 mm | 7.43 mm | 69.4% |
| 400 mm | 3.69 mm | 9.47 mm | 6.87 mm | 64.5% |

The shoulder accounts for much of the additional error at height. With only shoulder lift varied across ±1°, the 95th percentile rose from 4.35 to 6.59 mm between the lowest and highest targets. With only elbow flex varied, it stayed between 5.05 and 5.08 mm. The combined grid also scored 69.7% within 5 mm during approach and 72.4% at the two settled endpoints.

### How much does alignment matter?

Every row uses 21 equally spaced values per joint including the extremes. The noise columns add independent integer noise from −2 through +2 ticks to each reading with seed 101. Matching conditions reuse the same noise draws. The last column counts offset pairs that stay within 5 mm at every sampled point at all 45 targets under that noise.

| Shoulder and elbow range | Within 5 mm | With noise | All targets with noise |
| --- | ---: | ---: | ---: |
| ±0.25° each | 100% | 99.985% | 408/441 |
| ±0.50° each | 99.1% | 96.9% | 261/441 |
| ±1.00° each | 71.8% | 70.5% | 130/441 |

For comparison, widening just the elbow to ±5° with shoulder lift at ±1° left 18.4% within 5 mm without added noise. These are fractions of a synthetic grid. Neither the offset distribution nor the noise has been measured on the bench.

**Why alignment cannot be inferred from a single snapshot.** With all six encoders at 2047 the estimator predicts Z = 252.11 mm. Shifting both true joint zeros by −1° gives Z = 262.81 mm. Shifting them by +1° gives Z = 241.36 mm. Both poses are contact-free with identical counts, yet their 3D positions differ by 22.15 mm.

### Reproduction and limits

- Run `./sim/so101/run-twin heights --seed 101`. Each height uses X = 290, 310 and 330 mm crossed with Y = −60, 0 and 60 mm. These are fresh synthetic targets measured from the base.
- Start at joint angles (0°, 0°, 0°, 0°, 0°, 22°). Approach for 2 s, settle for 0.3 s, then perform the half-corrected wrist motion from section 3 and settle again. Check contacts and joint ranges every 2 ms. The 45 nominal paths all stayed within 5 mm of the target during wrist motion. Peak drift was 4.73 mm. This is target tracking, scored separately from position estimation.
- For each hidden offset pair, keep the true zeros fixed and convert the same actual joint trajectories to integer counts. This isolates sensing error. It leaves control, gravity and geometry unchanged and excludes backlash and flex. Results cannot establish physical accuracy or closed-loop performance with misaligned actuators.
- Sample every 50 ms during each move and once after each settle. `approach` contains the first 40 samples. `at_height` includes arrival, 40 wrist samples and the final settled point. `settled` is the two-endpoint subset. Each two-joint grid yields 45 × 42 × 441 = 833,490 at-height estimates from 45 motions. Repeated samples are correlated.

## 6. Calibrating shoulder lift and elbow flex

**The only sensor input is a timed history of integer encoder readings.** Gravity provides an angle reference through the assumed dynamics. In a control run without gravity, two sets of joint zeros 2° apart produced identical stationary histories. The estimator rejected them. Counts by themselves cannot resolve absolute alignment in that case.

This is a simulation experiment. The [earlier drops](../../../ledger.md#so-101-box-3) make the passive motions unsuitable for replay on the physical arm. The saved profile and physical settings stay unchanged.

### How the test works

1. The [simulator](calibration.py) draws continuous hidden changes to the shoulder and elbow angles at count 2047. These are independent and uniform within ±1° unless specified. Each arm starts from the same set of encoder values with a random fraction of a tick hidden inside each reading. The absolute angles change with the hidden zeros.
2. Each trial uses 14 configurations at three pan headings, 0° and ±90°. Each trace provides 41 stationary readings followed by 50 readings at 10 ms intervals during simulated unpowered motion from rest. The 2 ms physics loop rejects contact and joint-limit crossings. There is no known absolute starting angle, mechanical stop or camera reference.
3. The [estimator](gravity_fit.py) reconstructs the starting encoder counts and simulates a separate nominal arm. It compares measured shoulder and elbow displacement curves with finite differences of the model. The least-squares fit halves the weight of the mean displacement to reduce sensitivity to the unknown fraction of the starting tick. Multiple pan angles help distinguish an error in the base orientation from a shoulder zero error.
4. The full fit estimates two zero corrections, two damping changes, two friction changes, two gravity tilt components and one gripper mass scale. The JSON also compares keeping all dynamics fixed and fitting dynamics with gripper mass fixed. No simulated truth, commanded angles, forces or tool poses enter the fit.
5. Each trial passes only when **both** errors are at most 0.25° before rounding. The [independent reach check](calibration_check.py) freezes the two corrections and applies them to new counts without writing a calibration file.

### Evaluation conditions

The two evaluation runs use 100 new simulated arms each, with seeds `20261222` and `20261223`. To reproduce the second, substitute that seed in the command above. The estimator was fixed before either run. Each row reuses the underlying random draws, so comparisons are paired. The rows are separate conditions on the same 200 draws.

- Sensor noise adds independent uniform integers from −2 through +2 ticks to every static and moving reading. The estimator assumes this bound when establishing the resting count.
- The dynamics test varies damping by up to ±5% and friction loss by up to ±10% independently for each joint under study. Gravity tilts by 0.5° in a random direction. The heavier gripper test also increases the fixed gripper body's mass and inertia together by 5% without moving its center of mass.
- The wider elbow test uses ±5° at the elbow and ±1° at shoulder lift. It includes sensor noise with the original dynamics.

### Results

**Both joint corrections were within ±0.25° in 200/200 trials per condition with the full fit.** The middle columns count trials passing on both joints. Both fits allow damping, friction and gravity direction to vary. Only the full fit estimates gripper mass. The last two columns show the largest absolute errors with the full fit.

| Condition | Fixed mass | Full fit | Shoulder | Elbow |
| --- | ---: | ---: | ---: | ---: |
| Count rounding only | 200/200 | 200/200 | 0.0810° | 0.1233° |
| Added encoder noise | 200/200 | 200/200 | 0.1581° | 0.1896° |
| Noise, damping, friction and tilt | 199/200 | 200/200 | 0.2193° | 0.2447° |
| Same changes plus 5% heavier gripper | 116/200 | 200/200 | 0.1956° | 0.2495° |
| Noise and wider elbow offset, nominal dynamics | 200/200 | 200/200 | 0.1629° | 0.1848° |

The worst elbow error was 0.24954° before rounding to four decimal places. The margin was small. Holding all dynamics fixed passed only 25/200 trials in the heavier-gripper condition. Without any correction, 14/200 of the original ±1° offset pairs met the threshold.

For the heavier-gripper condition, we checked the fitted zeros at three new targets 130, 260 and 390 mm high. At each target, 82 counts per joint covered approach, rotation and settling. The validation uses the nominal reach dynamics and integer rounding without further sensor noise to isolate residual alignment error. Across the two runs, 95th-percentile 3D position error fell from 7.28 and 8.29 mm to 0.58 and 0.59 mm respectively. The largest corrected error was 1.11 mm. Physical reach control remains untested.

**Limits.** This demonstrates recovery with a known model family, gravity, a fixed base, known sampling times and starts from rest. The simulated arm and estimator share link geometry and the other four joint zeros. The test excludes backlash, flex, moving mounts, unknown centers of mass and timing errors. The fit does not identify the actual physical arm's offsets. Section 7 tests that same estimator with play, flex and delayed readings.

## 7. Backlash, mechanical flex and timing

**Both joint zeros met ±0.25° in 6 of 200 simulated arms with all three effects.** The baseline reproduced the earlier 200/200 result. Backlash caused the largest drop when tested alone.

Each row adds the stated effect to the same baseline. The two maxima are absolute calibration errors. The final column counts how often **both** predicted link angles were within ±0.25° during 40,000 separate test readings per row.

| Added effect | Both zeros | Shoulder max | Elbow max | Both links in motion |
| --- | ---: | ---: | ---: | ---: |
| Original varied dynamics | 200/200 | 0.2193° | 0.2447° | 34,488 (86.22%) |
| 1 ms delay | 199/200 | 0.1965° | 0.2787° | 33,194 (82.99%) |
| 4 ms delay | 183/200 | 0.3001° | 0.3877° | 20,845 (52.11%) |
| 2–6 ms variable delay | 183/200 | 0.3083° | 0.3610° | 20,554 (51.39%) |
| Flex | 199/200 | 0.1872° | 0.2924° | 20,443 (51.11%) |
| Backlash | 35/200 | 0.6092° | 0.9883° | 79 (0.20%) |
| Backlash and flex | 26/200 | 0.5635° | 0.9356° | 96 (0.24%) |
| Backlash, flex and 2–6 ms delay | 6/200 | 0.7368° | 1.0799° | 21 (0.05%) |

**Why the two scores differ.** Calibration uses many readings to estimate a constant motor zero. Each moving prediction uses that correction and one noisy, possibly delayed reading. Even the rigid arm can miss on individual readings. With play alone, identical resting motor counts can correspond to link angles 1° apart depending on which side of the gap is engaged. A single fixed correction cannot resolve both. Motion history may help identify the engaged side.

The combined runs passed 5/100 and 1/100 calibrations for seeds `20261222` and `20261223` respectively. The shoulder alone passed 18/200 and the elbow 6/200. Peak moving link errors were 1.46° and 2.08° respectively. The next simulation experiment should estimate which side of the gap is engaged from the motion history and test that correction on fresh seeds.

### What changes in the simulation

The [study](robustness.py) reuses the 200 hidden arms, initial encoder values, sub-tick positions, drag, gravity tilt and ±2 ticks of noise from the varied dynamics row in section 6. Each condition uses the same draws. The [unchanged estimator](gravity_fit.py) gets 42 histories of integer motor readings per trial and assumes a 10 ms cadence. It has no access to actual timestamps, joint deflections, hidden offsets or evaluation poses.

- **Backlash.** The [private model](transmission.py) adds a coaxial hinge after each shoulder lift and elbow flex encoder. The upstream model defines an unused backlash class with ±0.5° stops, 0.01 kg·m² armature and 0.01 N·m·s/rad damping. The simulated joints start at independently chosen sides of the gap, held until release. MuJoCo solves the subsequent motion, including reversals. The stops use a 4 ms time constant and 0.99 impedance. They allow brief overshoot. The largest observed backlash angle was 0.607°.
- **Flex.** A separate coaxial torsion spring twists 0.5° per N·m at equilibrium. We assume 0.6 N·m·s/rad damping and 0.001 kg·m² armature. Each spring starts in balance with gravity at the held pose. This approximates compliance between encoder and link. It excludes bending distributed along the arm.
- **Timing.** [Sampling](timing.py) interpolates the 2 ms motor trajectory before rounding and adding noise. For the variable delay, each reading is 2–6 ms old, drawn uniformly and shared by all six joints. The fixed-delay comparisons isolate the effect of an unknown time shift. Stationary readings stay unchanged.
- **Scoring.** A calibration passes when both estimated motor zeros are within ±0.25° before rounding. Separately, two new configurations at ±45° pan each start twice, once from each side of the gap on both joints. We apply the fitted corrections to their noisy counts and compare against the simulated link angles at the nominal times. Each arm contributes 4 × 50 correlated moving samples. Contact, invalid dynamics or crossing the shared motor or link range aborts a run.

These are synthetic assumptions. The saved calibration constrains encoder ranges but does not measure play, elasticity, encoder placement or latency. No physical arm or other training session participates.
