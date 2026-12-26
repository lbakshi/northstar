# SO-101 practice playbook

Use this procedure for the simulated upright, fixed-base SO-101. It assumes the [practice interface](../sim/so101/README.md) and XYZ in millimeters from the base. The simulated procedure draws only on practice cases. For the actual arm, read [physical session lessons](#physical-session-lessons) separately. Start a new Mac or ordinary session with the [handoff](SO101-Mac-Handoff.md). You can use the lessons immediately without rerunning the curriculum.

For physical observations, follow the [hardware guide](../adapters/hardware/README.md). Keep these simulated angles, correction slopes and tolerances out of physical control.

The [reviewed v1](so101/practice-v1.md) and [frozen v2](so101/practice-v2.md) preserve exactly what workers received in the second practice round and the assessment. In a new blinded run, the coordinator supplies the [worker brief](../sim/so101/brief.md) and the approved playbook for that phase. Keep this evidence guide out of worker context.

## Decide whether to move

1. Check the simulation flag and expected arm ID. Read all six measured angles, previous targets, limits, speeds, errors, contacts and tool position. An observation may repeat the timestamp. An accepted motion must advance it.
2. Stop on rejection, unexpected contact, a missed pose, stale feedback, a missing joint or an identity mismatch. Cite the offending fields and leave recovery to the coordinator. A later clean reading can describe an unchanged old pose.
3. Write down the intended effect. Use `move` for absolute degrees and `nudge` for increments from the previous **target**. Check the resulting targets against the allowed joints and limits before sending. Inspect the returned measurements after every move.
4. Check the requested goal separately from tracking. Require a settled pose with at most 0.25° of tracking error and 1°/s speed per joint. The coordinator also checks contacts and tool height throughout motion and settling. Stop when the goal is within tolerance.

For a [wrist framing rehearsal](so101/Astra-Filming.md#framing-a-camera-view), compare proposed image shifts, choose a screened fixed-jaw movement and inspect the next exposure. The offline rehearsal verified one simulated move and a newer image. A predicted improvement, a nominal obstacle check or reaching a target alone cannot verify framing. Keep private replay and simulated timing separate from physical evidence.

In the synthetic [obstacle recovery](so101/Astra-Filming.md#backing-away-from-a-loose-strand) check, the simulated observer reported a larger gap after withdrawal and a full view after a different turn. Smaller or unchanged gaps, suspected contact and lost strand evidence prevented further motion. These fixtures exercise decisions with supplied visual reports. They do not validate real strand detection.

In the [attended check](../ledger.md#attended-strand-check), two stationary exposures left separation unresolved. The subsequent shadow recheck uses the same pixels at two brightness levels. In rehearsal, check that an ambiguous result or possible contact still holds. A brighter image alone cannot verify separation.

For [strand depth](so101/Astra-Filming.md#reading-a-strand-distance), rehearse with a known fixed endpoint and multiple measured camera poses. The synthetic checks recovered its range, rejected weak angles and conflicting layers, and kept a visually matched return visit historical. In the stationary test, unresolved separation still prevented any movement despite a distance estimate. A plausible endpoint distance says nothing about the closest part of a loop.

## Correct from feedback

| Task | What worked in practice | Where it can mislead |
| --- | --- | --- |
| Joint or pose | Compare all six angles with the intended vector. Direct targets settled in one move on all 12 practice examples across A, B and C. | Endpoint errors do not measure peak overshoot. In R02 an accepted in-range target missed by more than 10° and caused self-contact. |
| Tool XYZ | At forward reach, positive pan moved Y negative and negative pan moved Y positive. A and C observed the direction in J01 and P02. B reproduced it in X06. Recompute Euclidean distance after each correction. | Pan alone cannot predict Y. In J05, B changed wrist roll with pan at zero and Y shifted 4.56 mm. This is almost the entire 5 mm position tolerance. |
| Height | Keep the other five targets fixed. Estimate change in Z per degree from a measured lift-only step. Divide remaining height error by that local slope and measure again. | Decreasing lift raised Z in these examples. The slope varied, and reach changed too. Stop extrapolating if the slope approaches zero or changes sign. |
| Faults | A stopped after rejection in R01. C independently stopped on a rejected mixed command in R06 despite a clean confirmation. | In C's R03 an actual angle was missing. In B's R05 time had not advanced. Both showed `reached` despite unusable feedback. |

### How much does lift change height?

| Worker and case | Lift target change | Tool Z before → after | Mean slope | Final absolute error |
| --- | ---: | ---: | ---: | ---: |
| B · V01 | −8.4° then −0.54° | 230.372 → 273.359 → 276.017 mm | −5.12 then −4.92 mm/° | 0.017 mm |
| C · V02 | +9° then +1.1° | 256.595 → 209.830 → 203.934 mm | −5.20 then −5.36 mm/° | 0.066 mm |
| A · V06 | +11° | 259.899 → 205.290 mm | −4.96 mm/° | 0.290 mm |

A reproduced B and C's observation from a new start. The first attempts on V01 and V02 fell outside the 2 mm band at 2.641 and 5.830 mm from the goal. The next readings supported a smaller correction. These slopes describe the tested poses only.

**Tentative observations.** In J06 the jaw rotated 28° while the tool site shifted about 0.33 mm. Check the hinge reading directly. In X01 a small elbow adjustment changed height by about 5.1 mm per degree. Neither example establishes a universal conversion. A combined change cannot isolate the effect of one joint.

## Goal-based wrist rehearsal

Use the [Astra filming guide](so101/Astra-Filming.md#rehearse-from-joshuas-mac) to inspect a scene from a goal. Select each next action from the current wrist image and measured joint feedback. Keep outcome memory separate from physical experience. In the two-view cap rehearsal, the model selected different shoulder changes on two runs, each tracked and followed by a fresh view identifying the red cap. Both image pairs still lacked adequate parallax for depth. Never reuse those changes as instructions. When given a tree goal with no visible tree or clear route in the hidden scene, the model stopped. That is evidence of one appropriate refusal, without grasp or placement evidence.

## Simulated obstacle routes

From public **SO-101 → Practice**, use **Open local simulator** on the computer running the isolated server. Verify **SIMULATION ONLY**, a disabled Live option and the **Check path** control. The public tab retains its own pose sliders. No setting carries over. If the local service is unavailable, the public pose preview still works and supplies no path evidence.

Use [Skydive Practice](../adapters/skydive/README.md#practice-with-the-digital-twin) to compare a target pose, the rejected direct path and the measured motion that actually ran. A pose preview alone says nothing about the intervening path. The camera visualization follows the gripper. Use **Astra image** for the actual time-stamped decision frame. In the partial-view example, the first leg completed but the second remained unexecuted. Missing visual evidence leaves clearance unknown.

Match the JPEG, relative map and proposed observation by capture time. Rewinding past the 602 ms recheck should remove the second view's depth and proposal. The detour reached its goal with 4,874 supported patches at recheck. The partially hidden marker still stopped the arm with 13,020 patches. Patch count cannot establish clearance. The rendered suggestion to look around the jaw supplies no fresh evidence. Keep the interrupted leg stopped.

In the [separate upright bench](../sim/so101/planning/README.md), check every link through the path and verify each measured waypoint. In the crossing example both endpoints were clear but the lower arm crossed the post. The two-leg route settled without contact. The empty scene needed only one leg. A blocked goal produced no motion. Sampling, contact margins and the assumed alignment apply only to this simulation. Ordinary practice still loads the original arm without a table.

In the [simulated wrist comparison](../sim/so101/planning/README.md#watch-the-wrist-guide-a-move), the known red cap stayed visible through one detour. Moving it 8 mm toward the jaw caused partial occlusion at the intermediate pose. The arm stopped before the next leg. Another layout allowed a direct move. A deliberately substituted image from the clear layout led to simulated contact. These cases depend on known dimensions and synthetic calibration. The ordinary joint practice and frozen guidance are unchanged.

For a separate [wrist observation proposal](so101/Wrist-Viewpoints.md), use the settled angles and JPEG from the same simulation time. Keep the task stopped. In `wrist-occluded` the remaining outline still bounded the previously measured cap. The proposed observation saw it fully at 1152 ms in a separate rollout. A hidden start, a partial sighting without a prior, and a post outside the earlier uncertainty bound gave no observation route. A relative map can suggest where to look. It cannot establish metric clearance. See [the comparison and its limits](../ledger.md#so-101-viewpoint-results).

## Synthetic overhead alignment

In the [separate image-plane exercise](../sim/so101/box_alignment.py), use the new landmark measurement after each simulated wrist step. With a one-count deadband, an initial ±3.1° angular error fell in magnitude to 1.254° and then 0.112°. The script stopped after one step on a repeated frame, reversed direction or stalled motor. A displaced lid needs a different approach. The exercise assumes a centered box and a fixed overhead view. It does not test the real camera, joint axes, closure or lift.

## Applying the lessons to hardware

Follow [Autonomous operation](../AGENTS.md#autonomous-operation). Measure which joint directions, jaw opening and tool pose agree with the camera. Isolate an actuator when learning its effect, then coordinate actuators as the task requires. Track position, speed and clearance during the action and check the [stop response](../ledger.md#so-101-next-checks) against actual travel. Simulation angles are never physical commands.

For further simulation practice, sample new starting poses near a change of slope. Track peak joint excursions and compare first attempts with corrections on fresh cases. Keep unseen goals out of shared lessons.

## Offline startup and tracking checks

The [stationary reader](../adapters/hardware/README.md#stationary-observations) can read all six inactive zero goals on the synthetic bus. Start from fresh measured feedback. An unset goal gives no tracking evidence. Never use the historical jaw counts below as a new command.

In [gripper simulations](../adapters/hardware/so101_control.py), a short delay recovered after measured progress and rest. Longer delays stopped the trial. Target reversals at segment boundaries disappeared in both directions with zero to two counts of simulated deadband. A frozen jaw or a persistent three-count miss still fails. These tests cannot diagnose friction, contact or power on the real jaw.

The [measured Mac startup demo](../adapters/hardware/so101_motion.py) reached a simulated gripper interruption with five untouched idle motors. An unset ordinary goal still blocked motion. Missing torque feedback or a lost first goal acknowledgement stopped the measured trial without a second position command. A missing servo reply during initial checks blocked all writes. A stationary observation cannot stand in for a measured stop or fresh approval. These packet tests say nothing about physical clearance or actual torque.

The separate [load-axis rehearsal](../sim/so101/safety/README.md#scripted-comparisons) still found acceptable encoders with unacceptable link error, and both simulated power losses caused table contact. These results do not establish physical stopping performance.

Check the held joints when interpreting a miss. In the [joint accuracy experiment](../sim/so101/safety/README.md#joint-accuracy-experiment), seven of 18 missed pairs had an accurate moving joint. The elbow was off target in all 18. Two extra simulated adjustments recovered those pairs only under matching assumptions about mechanical play. The wrong assumption spoiled all 12 previously passing pairs. Identical startup counts can hide different link angles. Keep link accuracy unverified without independent evidence of the mechanism. These adjustments belong only to the offline study.

## Fixed wrist framing replay

The [printed tree](../sim/so101/planning/tree_target.py) starts with 77.002% of its sampled silhouette in frame. The target plane is used for rendering, collision checks and independent scoring. Astra gets wrist images, measured feedback and simulated path results. Keep the exact crop and plane distance out of decision inputs.

Run `sim/so101/Saved/venv/bin/python -B -m unittest tests.simulation.test_tree_target tests.simulation.test_paired_depth` for the fixture and measured stereo. Random textures at 180, 230 and 320 mm supported depth. Repeating print produced plausible false matches with a local patch check alone. The estimator now checks for repeating edges across each image too. A blank, ambiguous or stale pair gives no depth. See the [stereo check](../ledger.md#practice-stereo-check).

The [signed-in tree check](../tests/integration/skydive/README.md#test-autonomous-tree-framing) tests Astra’s decisions separately from the geometry score. Originally the model held at 77% despite a viable planner route. Now the simulator tests up to six shortlisted paths from the current dynamic state through settling. It checks the whole modeled arm, camera housing, bench and target plane. Each result applies only to that simulated observation and exact option. A changed path, cancellation or stale start invalidates the preview. The hardware permission remains false.

In [two rehearsals](../ledger.md#autonomous-practice-tree-result), the model chose three moves. After the first, the 8.61 mm baseline was too small for the task map. After the second, measured-pose stereo found 86 matches even though the image-only tracker lacked parallax. The final pair yielded 87 matches with 0.97 mm median absolute distance to the simulated plane. This scene lacks real needles, cables, loose strands and mount error. It cannot validate a physical sweep or estimate depth through occlusion.

Run `sim/so101/Saved/venv/bin/python -B -m unittest discover -s tests/simulation -p 'test_framing*.py'` for the [partial-view comparison](so101/Astra-Filming.md#framing-a-camera-view). With a synthetic textured tree, start at 89.8% visible and compare 72.2% and 98.6% visible. All three views clip the same two edges. The first alternative should lower the rank of the previous direction. The second should become the new reference. A single clipped edge at 80.8% is also a loss. Only the fixture knows the hidden silhouette.

Check that enlarging the visible region alone earns no gain. A stationary image shift, competing feature motions and weak texture should leave the comparison unknown. A retreat can briefly worsen the framing. Keep the strand checks independent of the coverage estimate. See the [offline results](../ledger.md#partial-view-comparison) for the test limits.

Run `sim/so101/Saved/venv/bin/python -B -m unittest tests.simulation.test_framing_session tests.simulation.test_strand_depth tests.simulation.test_camera_recovery` without hardware. The projected silhouette check starts cropped at the top and left and measures the new projection after each simulated response. The nominal test reached all edges in three moves using the first ranked proposal. That fixture supplies the silhouette and assumes exact joint tracking. It does not measure real camera calibration, model decisions or available tree coverage.

The [fixed wrist replay](../ledger.md#fixed-wrist-replay) distinguishes a common projection offset from a strand moving on its own. Try an independently moved feature, split landmark support, a new obstacle during planning and an unchanged gap after a retreat. A recheck must use a fresh exposure. A magnified crop from that exposure cannot triangulate another view.

## Physical session lessons

These dated observations apply to the original Northstar follower. Use them to decide what to verify next. They cannot change the [restart checks](../ledger.md#so-101-next-checks), authorize movement or establish a safe starting pose. Keep failures alongside completed observations. Follow the [hardware guide](../adapters/hardware/README.md) for setup and the [bench lessons](../ledger.md#so-101-bench-lessons) for the earlier evidence.

The separate [supervised controller](../adapters/hardware/so101_motion.py) also records end-joint attempts here. Its interruption test measures encoder travel after goal updates cease. Measure actual stopping, speed and clearance for the tested setup. A simulated outcome never counts as a physical lesson.

Each [stationary training session](../adapters/hardware/README.md#automatic-training-records) appends an entry here and in the ledger. Read the linked evidence and any later corrections together. A complete read means three sequential sweeps. A stopped read can contain fewer samples. A signed goal gap is the stored goal minus the measured median in encoder counts. Verify findings against fresh evidence. The operator and Astra own the next check.

### Fixed camera framing

The [attended framing check](../ledger.md#fixed-wrist-physical-check) recovered the old endpoint but could not separate a nearby segment from the jaw in the current view. A later image shifted relative to the earlier one at unchanged encoder readings. Check the jaw edges as well as background landmarks. Repeating an exposure at the same pose cannot validate old depth. Do not convert an apparent image shift directly into a joint correction.

### Pi gripper tracking review

A one-count increase would have exceeded the five-count lag allowance on five of 31 recorded outward samples. The first group showed subsequent encoder progress. The trace ended before the second group could establish recovery. Both configured servo dead zones were one count. A larger mechanical deadband remains unproven. Use the [pacing checks](../adapters/hardware/so101_control.py) as an offline diagnostic until qualified on the supported arm. No stop qualification or pickup resulted from this review.

### Pi attended synchronization and interrupted step

Two approved zero-travel recoveries matched the gripper target to the measured position without measured displacement. Both verified release. Between them the updated ramp advanced six counts. At interruption the encoder stayed at 1384 for 447 ms of feedback, three counts below the goal, and stayed there for 205 ms of release checks. The motion and speed flags cleared after the first two stop samples. This fails the two-count settling criterion. Keep the failed trial separate from subsequent synchronization. Never use a recovery as stop evidence. See [Pi synchronization results](../ledger.md#pi-sync-results).

### Residual speed at the duck bench

The final two increments of the six-count trial were preceded by raw speed 50. The earlier sample had a clear moving flag. The Pi now waits on either speed or the moving flag before another increment, stopping if rest is absent for 100 ms. Retain the original wall deadline, tracking limits and stop criteria. Verify on a restrained, unloaded interruption before relying on this change. See [the review](../ledger.md#duck-feedback-review).

### Restrained jaw result on 8af3f64

One interrupted six-count move held at 1390 through release with a two-count residual. Use a fresh measurement for the next plan. This result covers the jaw alone. It gives no measurement of shoulder or elbow stopping under load.

### Delayed jaw feedback on the replacement adapter

The older Pi build reached a five-count lead before two counts arrived in 11.86 ms. The rate guard tripped. The first release sample still reported speed 50 with torque off. Later stationary reads cannot qualify that stop. Keep the rate check and cap proposed gripper ramp lead at three counts, including after any wait. A two-count jump can still trip the guard. Check the deployed revision before relying on the pacing rule. See [Pi feedback handoff](../ledger.md#pi-delayed-gripper-feedback).

### Wrist startup and passive gripper readings

[ID 4 hold and passive gripper transient](../ledger.md#id-4-hold-and-passive-gripper-transient) showed setup can consume the feedback window. Recheck stationary feedback after configuration. A passive gripper temperature jump stopped the wrist before travel. Similar readings occurred with all torque off. Keep the fault check. A stationary release cannot establish stopping travel.

### Wrist response at the planter

[Wrist interruption and temperature pairs](../ledger.md#wrist-interruption-and-temperature-pairs) records a stationary two-count offset and one successful interruption with three counts of lead. One count of stopping travel applies only to that run. The subsequent scan halted before travel on passive wrist-roll telemetry. Preserve fault checks and resolve the repeated passive spikes before further motion.

### Downward scan and release

[Downward scan at the planter](../ledger.md#downward-scan-at-the-planter) shows why a normal scan needs a settled endpoint. A successful one-count interruption did not predict three counts of coast on a later release. Check passive position and speed after every release. Never credit a stationary endpoint as an interrupted motion.

### Stationary pan scan

[Duck located in wrist view](../ledger.md#duck-located-in-wrist-view) documents the white bird separately from the striped orange figure. Track across jaw occlusion. A centered image alone does not establish reach or contact. Residual scan lead can be reduced toward stable feedback after measured progress. Keep the actual position as the observation.

### Aperture and loaded-axis startup

[Duck aperture and stationary engagement](../ledger.md#duck-aperture-and-stationary-engagement) confirms increasing counts opened this jaw. Cross-check a pan fit using a different axis. A 17-pixel miss on roll invalidated the initial depth. Separate shoulder and elbow engagements at passive rest did not establish a loaded stop. Never apply the isolated scan release sequence to a suspended load.

### Combined rest engagement

[Combined rest engagement](../ledger.md#combined-rest-engagement) verified startup on all six joints at a measured passive pose. The stationary check can release only because it never requests travel. Do not use that cleanup for a descent.

### Empty approach

[Supported approach toward the duck](../ledger.md#supported-approach-toward-the-duck) recorded positive elbow and shoulder movement. A two-count command produced four counts of elbow travel. A return target did not restore pose. Check actual encoders, duty and wrist view. During a fault stop progression and retain support. The empty approach is not a payload transport or release procedure.

### Duck lift evidence

[Wrist camera duck pickup](../ledger.md#wrist-camera-duck-pickup) demonstrated a held lift with coordinated elbow and wrist movement. Compare the object against both jaws and stationary background across multiple frames. Resistance alone was inconclusive because the elbow also stalled at its software torque cap. Small goal offsets can carry load. Keep support through set-down, confirm the jaws are empty and check for motion after release. The one-session geometry fit, duty limits and recorded poses are historical observations.

### Coordinated pulse evidence

[Two and three joint pulses](../ledger.md#coordinated-pulse-timing) ended up to four counts short despite full target progression. Compare the measured vector and camera against the prediction before the next pulse. Invalidate stale views even when encoder counts agree. Use the [Pi workflow](../adapters/hardware/README.md#coordinated-pulses) for empty travel.
