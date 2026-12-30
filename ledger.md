# Northstar shared ledger

## Current direction

Planning phase. Astra (GPT) will pilot one hexacopter carrying an SO-101 arm and at least three Whoosh scouts that provide extra views. The shared mission is to set up a Christmas tree. Start in Unreal and keep the same coordination interfaces for later physical trials.

[Autonomous operation](AGENTS.md#autonomous-operation) governs all embodiments. Astra discovers each body from its device descriptions, sensors, telemetry and controller interfaces. Maintain a continuously updated model of the body, surroundings and uncertainty. Choose and coordinate movements, check their effects against fresh observations and adapt until the task is verified. Implement and test missing controller capabilities. Preserve physical operating limits and fault handling while minimizing operator intervention.

Start each manipulation with the [pulse workflow](adapters/hardware/README.md#coordinated-pulses). Choose the next informative view or useful tool displacement, batch compatible joints, then compare measured progress and elapsed time.

For the [SO-101](README.md#stationary-so-101), use new wrist frames and measured positions to update the arm and scene together. Track the difference between a requested target, a measured joint response and a verified task outcome. See [current controller capabilities](adapters/hardware/README.md#controller-capabilities).

## Work board

| Work | Owner | State | Next handoff |
| --- | --- | --- | --- |
| Guarded exploration | Codex main | Stopped at event 3 | Direct Pi approval pending |
| Project preference hooks | Codex side conversation on main | Verified on one Mac | [Review pending changes locally](.codex/README.md). |
| [Skydive Pillow fix](https://github.com/lbakshi/northstar/pull/5) | Codex on `codex/offline-framing-ci` | 47 pilot and 5 delivery tests passed offline. Existing rehearsal only. | [Review the workflow pin on the bench Mac](adapters/skydive/delivery/README.md#contribute-a-change) before the next website pickup. |
| Skydive sequences | Codex side conversation on main | Deployed af8792e | Public HTML and JS verified. Main pilot notified. Physical sequence untested. |
| Single-screen Live cockpit | Codex on main | Deployed a6fe8d2 | Verified in Chrome with the physical feed. |
| [Northstar pilot handoff](#northstar-pilot-handoff) | Codex on main | Release 59 live | Password takeover verified in two public sessions. Left stopped in Observe. |
| Compact Skydive | Codex on main | Compact wrist and six-row table in release checks | Local pilot gateway http://127.0.0.1:8765/#agent on its own host. Pi observer remains separate. |
| [Astra Resident](adapters/skydive/resident/README.md) | Pi Astra | Serial scheduling installed | Native Observe confirmed. Pi Astra owns the active ornament goal and next physical check. |
| [Native cockpit](adapters/skydive/resident/cockpit/README.md) | Mac Codex | Stopped feedback repaired | Pi Astra blocked after stalls. Resolve clearance and unmeasured travel before further actuation. |
| Physical ornament hanging | Codex on main | Tree reset by operator | One verified on upper wire. Silver slipped. Second stripe regripped from opposite side. Codex verified a new pickup through 34 mm of lift. Release 55 recovery verified. Second stripe slipped. Codex verified loose wire miss, jaws reopened at 12 mm. Resolve stationary controller gaps before bend test. Main pilot retains control. |
| Skydive permanent connection | Codex on main | [Live](#named-connector-cutover) | Keep Mac awake and portal running. |
| [Tree framing · #4](https://github.com/lbakshi/northstar/issues/4) | Codex 07d8, detached → main | [Practice passed twice](#autonomous-practice-tree-result) · Physical goal stopped | [Lakshya’s handoff](#skydive-handoff-for-lakshya) · Check the fixed camera and jaw gap at rest, then verify the Live map relay. |
| [Fixed wrist framing](https://github.com/lbakshi/northstar/blob/09b8723686f41b4207e0eefc9eee241acfd65f39/docs/Implementation-Plan.md) | Codex 07d8, detached → main | [Attended hold](#fixed-wrist-physical-check) | Verify the fixed camera mounting, lighting and separation at the jaw. Historical projection changed at unchanged encoder readings. No retry pending. |
| [Strand depth](docs/so101/Strand-Depth-Plan.md) | Codex 07d8, inherited detached checkout → main | [Attended check stopped](#attended-strand-depth-result) | Issue #4 is open and out of the queue. Check camera alignment and obtain an independent view of the gap at the jaws before another attempt. |
| [Framing coverage](docs/so101/Framing-Coverage-Plan.md) | Codex 07d8, detached → main | [Verified offline](#partial-view-comparison) | The [named connector is live](#named-connector-cutover). Real outlines and relative gains still need fresh paired views. |
| [Dense Live surroundings](docs/so101/Dense-Surroundings-Plan.md) | Codex a316 with isolated storage and viewer worktrees (detached → main) | [Run 28 served and verified](#dense-live-reconstruction) | Reopen the [private Firefox launcher](adapters/skydive/README.md#restore-a-saved-scan-in-firefox). Physical alignment and completeness remain unverified. |
| [Camera obstacle recovery](docs/so101/Astra-Filming.md#backing-away-from-a-loose-strand) | Codex 07d8 (detached → main) | [Held without motion](#attended-strand-check) | Shadow recheck and stop cleanup verified offline. Improve lighting at the jaws before another separately approved attended attempt. Pickup off. |
| [Astra camera path assessment](docs/so101/Astra-Filming.md#framing-a-camera-view) | Codex 07d8 (detached → main) | [Partial physical result](#attended-camera-framing-result) | Check the possible obstruction at the bench before any further attempt. Background pickup off. |
| [Live scene restoration](docs/so101/Live-Twin-Plan.md) | Codex a316 (detached → main) | [Run 27 served and saved scan verified](#saved-scan-in-firefox) | Open the [private Firefox launcher](adapters/skydive/README.md#restore-a-saved-scan-in-firefox) and keep the companion tab open. The bench owner still owns the separate continuous relay handoff. |
| [Encrypted environment sharing](docs/so101/Encrypted-Maps-Plan.md) | Codex 07d8 (detached → main) | [Verified offline](#live-map-interface) | [Single-repo setup](docs/so101/Spatial-Memory.md#one-repository-with-encrypted-maps) requires a local key shared privately and explicit activation on both Macs. Local-only by default. |
| [Astra queue advancement](#astra-queue-advancement) | Codex b945 (detached → main) | Verified offline | Use the updated [continuous runner](docs/so101/Astra-Filming.md#continuous-supervised-pickup) at the next supervised launch. A reported task failure or stop leaves the queue free to take other work. |
| [Astra retries by label](#astra-retries-by-label) | Codex b945 (detached → main) | Verified offline | With the updated runner, [reapply astra-task once](docs/so101/Astra-Filming.md#requeue-a-stopped-issue-once) after reviewing the bench, title and outcome. No live retry was requested. |
| [Live twin surroundings](docs/so101/Live-Twin-Plan.md) | Codex a316 (detached → main) | [Run 26 approved and served](#live-dashboard-layout) | Reload when stationary. Live shows map feedback in the twin and keeps 03 Joint pilot. Runtime and physical checks remain separate. |
| [Astra issue failure reports](docs/so101/Issue-Stops-Plan.md) | Codex b945 (detached → main) | [Verified offline](#astra-issue-failure-reports) | Use an updated runner. Review the [report and status label](docs/so101/Astra-Filming.md#github-completion-and-stops) before another attempt. |
| Astra background runner | Codex d3c3 (detached → main) | [Verified offline](#astra-background-runner) | Use the [background launcher and local Stop](docs/so101/Astra-Filming.md#continuous-supervised-pickup) for the next attended session. Closing Terminal leaves this runner active. |
| [Persistent Live surroundings](docs/so101/Live-Map-Plan.md) | Codex 07d8 (detached → main) | [Verified offline](#live-map-interface) | [Setup and limits](docs/so101/Spatial-Memory.md). Bench owner to verify website pickup and install the portal relay. Both Macs can opt into encrypted Northstar sharing or use a private map repository. No physical run or issue change. |
| [Astra idle polling](docs/so101/Queue-Polling-Plan.md) | Codex d3c3 (detached → main) | [Verified offline](#astra-idle-polling) | Use the [updated runner](docs/so101/Astra-Filming.md#continuous-supervised-pickup) at the next attended session. New issues can wait up to five minutes after prolonged inactivity. |
| [Astra completion comments and closed issues](#astra-completion-comments) | Codex b945 (detached → main) | Verified offline | Use an updated runner and monitor. Check [GitHub completion and stops](docs/so101/Astra-Filming.md#github-completion-and-stops) if a summary or close is unconfirmed. |
| [Astra direct goal approval](docs/so101/Goal-Approval-Plan.md) | Codex 0b49 (detached → main) | [Software verified](#astra-direct-goal-approval) | Use the updated supervised runner for direct and labelled tasks, including [continuous pickup](#continuous-astra-pickup). |
| [Astra issue completion](docs/so101/Issue-Completion-Plan.md) | Codex b945 (detached → main) | [All three modes verified offline](#astra-completion-decision) | Use an updated runner. See [GitHub completion and stops](docs/so101/Astra-Filming.md#github-completion-and-stops) before reopening a task. |
| Astra Mac queue runner | Codex d3c3 (detached → main) | [Continuous pickup verified offline](#continuous-astra-pickup) | Before using [the launcher](docs/so101/Astra-Filming.md#continuous-supervised-pickup), confirm an attended bench, fresh Holding and intended waiting goals. |
| [Issue 2 mapping](https://github.com/lbakshi/northstar/issues/2) | Codex 07d8 (detached → main) | Closed · [Original feedback](#issue-2-wrist-feedback) | [Replay results](#saved-scan-in-firefox) explain the 26 browser points and 25 saved Astra points. Live coverage remains unverified. |
| Astra issue authorization | Codex d3c3 (detached → main) | [Software and GitHub template verified](#astra-issue-authorization) | Use the [updated Mac runner](docs/so101/Astra-Filming.md#one-physical-goal) for the next supervised issue. |
| Skydive slow scan | Codex 07d8 (detached → main) | [Software verified](#skydive-slow-scan) · [Website approved](https://github.com/lbakshi/northstar/actions/runs/51745246321) | Bench owner to verify website pickup and [install the runtime](adapters/skydive/README.md#release-and-bench-handoff) before any separately approved test. |
| Astra filming session | Codex 07d8 (detached → main) | [Local checks passed](#astra-filming-mac-handoff) · [Guide](docs/so101/Astra-Filming.md) | [Live map deployed](https://github.com/lbakshi/northstar/actions/runs/51740323002). Physical calibration and operation await a separately authorized bench trial. |
| Skydive rotary control | Codex on main | [Connector replacement verified](#skydive-connector-trial) | Verify named Worker connection before any cutover |
| SO-101 Practice viewpoints | Codex (7968, detached → main) | [Observation selector verified](#so-101-viewpoint-results) | f950 and 07d8 can check paired display and task stops. Astra to compare residual coverage near edges. |
| Skydive Practice end-to-end checks | Codex (07d8, detached → main) | [Website verification passed](https://github.com/lbakshi/northstar/actions/runs/51721676557) | [Either reviewer](#skydive-reviewers) can approve the Practice link. Verify the served revision after pickup. |
| Skydive Practice wrist surfaces | Codex (db19, detached → main) | [Snapshot contract](#practice-surface-handoff) · [Plan](sim/workspace/reconstruction/Practice-Plan.md) | [Full movement verified](#full-wrist-tracking-results). For continuous Practice, test intermediate delivery and keep the response size within budget. Decision playback unchanged. |
| Skydive Practice twin | Codex (f950, detached → main) | [Integrated decision playback](#skydive-practice-perception-playback) | 07d8 can rerun the [offline mode check](#skydive-mode-check-timing) and compare embedded observations independently. |
| SO-101 collision planning | Codex (f950, detached → main) | [Wrist-guided routes verified](#so-101-wrist-guided-routes) | Astra to test a fresh viewing angle after occlusion in simulation. |
| Skydive stop recovery | Claude (main) | [Self-repair and toasts deployed](#skydive-stop-recovery) | Verify a real stop, re-brake, self-recovery and toasts on the bench |
| Skydive portal | Codex (main) | [Stable hostname](#skydive-workers-hostname) · [V3 camera](#skydive-arducam-v3) | [Pilot rehearsal passed](#skydive-pilot-rehearsal) · Check full clearance before physical piloting |
| Whoosh USB integration | Codex (drone, main) | [USB observations verified](docs/Whoosh.md) | [Paired and verified both directions](docs/Whoosh.md#verify-the-paired-link). [Disarmed stick reception verified](#air65-disarmed-inputs). [AIR65 local observer](adapters/skydive/README.md#air65-r-and-so-101-on-one-screen) verified. [Swarm bench verified](#skydive-swarm-bench). Check clearance separately before any physical arm task |
| SO-101 temperature reporting | Codex (main) | [Rolling mean live](#c018-rolling-mean) | Investigate raw sensor spikes |
| Cutlery sorting | Codex (main) | [Handle grip checks](#handle-grip-checks) | Paused by user. [Forks fell off](#cutlery-fall-and-self-assessment). Recheck bench and controller on resume. |
| Coordinated pulses | Codex (main) | [Physical timing](#coordinated-pulse-timing) | Use measured poses and private pulse history |
| Duck pickup | Codex (main) | Lift verified, duck set down, six motors passive | Complete. Reobserve before any future task |
| Direct change requests | Codex (main) | [Implementation and verification](AGENTS.md#make-the-requested-change) | Apply to future Northstar changes |
| Pi gripper controller removal | Codex (main) | [Controller retired](#pi-gripper-controller-removal) | Operator owns the replacement controller |
| SO-101 controller scope | Codex (main) | [Controller scope checked](#controller-scope-and-feedback) | Astra to verify actual load response and fault behavior |
| SO-101 wrist projection | Codex (main) | [Jaw projection mismatch](#wrist-camera-projection-check) | Astra to verify the image mapping at distinct measured openings before estimating contact |
| Astra embodiment and control guidance | Codex (main) | [Autonomous operation](AGENTS.md#autonomous-operation) adopted | Astra to verify task outcomes on the target device |
| SO-101 interruption trials | Codex (main) | [Stop window measured](#measured-interruption-windows) | Astra to measure wrist response and travel after interruption |
| SO-101 startup and stop evidence | Codex (main) | [Startup and stop checks](#per-axis-interruption-evidence) | Astra to measure engagement and stop travel on each tested axis |
| SO-101 coordinated view and motion | Codex (main) | [Coordinated targets and wrist registration](#coordinated-targets-and-wrist-registration) | Physical engagement and multi-view verification outstanding |
| SO-101 isolated joint hold | Codex (main) | [Isolated feedback tested](#isolated-wrist-feedback) | Physical engagement and stopping remain unverified |
| SO-101 six-joint hold controller | Codex (main) | [Target generator tested](#six-joint-hold-preview) | Astra to verify engagement, holding and fault response under load |
| SO-101 six-axis startup and stopping | Codex (main) | [Passive window verified](#six-axis-feedback-window) | Astra to validate physical mapping and stopping under load |
| SO-101 persistent gripper | Codex (main) | [Persistent session retired](#pi-gripper-controller-removal) | Operator owns the replacement |
| SO-101 bus isolation | Codex (main) | [Historical TX bytes and troubleshooting tree](#so-101-bus-isolation) | [Pi recovery](#so-101-pi-bus-recovery) verified. [Jaw pacing](#pi-delayed-gripper-feedback) staged. Codex (main) reviewed [replacement board baseline](#replacement-board-baseline). Astra to compare fresh jaw position and goal before synchronization |
| SO-101 six-motor diagnostic | Codex (main) | [Both sockets on the original Mac setup](#so-101-waveshare-socket-checks) returned zero bytes from all six IDs | See [later Pi recovery](#so-101-pi-bus-recovery). Bench operator to preserve the working setup and review [stop requirements](#replacement-board-baseline). |
| SO-101 measured startup | Codex (main) | [Gripper startup and stop checks](adapters/hardware/so101_motion.py) tested offline | Astra to compare current telemetry with the [Pi recovery](#so-101-pi-bus-recovery) |
| SO-101 startup lock | Lakshya (handoff, main) | [Ordinary motion blocked on unset goals](#so-101-startup-lock) reproduced offline | Astra to inspect actual goals at startup and test recovery on the relevant axis |
| SO-101 joint accuracy | Codex (main) | [Matched play assumptions recovered the 18 simulated misses](sim/so101/safety/README.md#joint-accuracy-experiment). Neither setting works across all plants | Codex to test new simulated poses and load direction changes. |
| SO-101 startup and gripper tracking | Codex (main) | [Offline fixes and regression tests](docs/SO101-Practice-Playbook.md#offline-startup-and-tracking-checks) passed | Astra to compare commanded and measured motion on fresh feedback |
| Vector desktop pilot | Codex (Vector, main) | Offline marker approach passed | Operator and Astra to verify Vector pairing and passive observations |
| SO-101 live observation | Codex (main) | Two real Pi observations verified. Passive pose uses measured counts | Reframe camera and verify controlled stop before piloting |
| SO-101 Pi startup | Codex (main) | Restrained jaw stop passed once. Passive feedback checked on Pi | Codex to measure stopping on the load-bearing joints |
| SO-101 live piloting | Codex (bae3, main) | [Project direction recorded](README.md#stationary-so-101). Physical pilot loop still open | Astra to choose a viewpoint and adapt to target motion using fresh feedback |
| SO-101 supervised movement | Codex (bae3, main) | [Astra’s measured return](adapters/hardware/so101_motion.py) and synthetic alignment verified offline | Astra to verify physical tracking and stopping separately for each tested joint |
| SO-101 safety rehearsal | Codex (bae3, `codex/so101-safety-rehearsal`) | [Astra returned the simulated wrist both ways](sim/so101/safety/README.md). Power loss caused two table strikes | Astra to measure actual stopping and account for gravity during loss of torque |
| README standards for agents | Codex (22a3, main) | [Project priority](AGENTS.md#before-each-task) checked against conflicting skill defaults | Agents to use [Where work belongs](README.md#where-work-belongs) when planning and reviewing changes |
| Ledger review before tasks | Codex (22a3, main) | [Instructions](AGENTS.md#before-each-task) checked against an existing handoff | Each agent to review the latest ledger before picking up work |
| SO-101 lessons on main | Codex (d362, main) | [Paired publication](adapters/hardware/README.md#automatic-training-records) and recovery verified offline | Astra to verify the receipt on the next approved session and the second Mac to pull main |
| Northstar Git workflow | Codex (main) | Direct push verified | Contributors follow [AGENTS.md](AGENTS.md) for future saves |
| SO-101 training merge | Codex (d362, `codex/so101-training`) | Training snapshot integrated with the Git workflow | Use the [Mac handoff](docs/SO101-Mac-Handoff.md) for later lesson updates |
| SO-101 physical training records | Codex (d362, `codex/so101-training`) | [Automatic records](adapters/hardware/README.md#automatic-training-records) verified offline | Astra to check the publication receipt on the next approved stationary session |
| SO-101 Mac handoff | Codex (d362, `codex/so101-training`) | [Handoff](docs/SO101-Mac-Handoff.md) and [offline checks](#so-101-mac-verification) complete | Joshua and Lakshya can compare offline references now. |
| SO-101 practice and evaluation | Codex (d362, `codex/so101-training`) | [Playbook](docs/SO101-Practice-Playbook.md) · 30/30 practice and 20/20 reserved | Astra to test new simulated poses and measure peak overshoot |
| SO-101 offline twin | Codex (eccb, `codex/so101-practice`) | [Backlash, flex and timing tested](sim/so101/twin/README.md#7-backlash-mechanical-flex-and-timing) | Codex to test estimating the engaged side of the backlash gap from motion history. |
| SO-101 articulation practice | Codex (local worktree) | [Nine simulated motions verified](sim/so101/README.md) | Astra to try new heights using joint feedback alone |
| Simulation benchmarks | Codex (main) | [Canopy timing and risk](sim/Canopy/CHRISTMAS.md#benchmark-prompts-and-pilot-setups) | Both pilots sustained lift, no wrap | Test camera-guided transport |
| Free decorations | Codex (main) | Passive contacts and camera evaluation | Test release |
| Onboard visuals | Codex (main) | Verified in live feeds | Measure actual mounts |
| Cable wrap | Codex (main) | Four scouts and Astra | Verify support after release |
| Pi bench | Codex (main) | [USB camera handoff](#pi-camera-handoff) | [USB cable check](embedded/so-101/usb-check/README.md) · [Travel Wi-Fi staged](embedded/so-101/travel/README.md), verify first live join |
| Crew trial | Codex (main) | Verified star placement and floor strand lift | Model branch snagging before wrapping |
| SO-101 bench assembly | Codex (main) | [Calibration](#so-101-follower-calibration) and unloaded gripper test passed | Keep the calibration and check the [stop behavior](#so-101-box-3) before further powered tests |
| SO-101 box pickup | Codex (main) | [Two drops](#so-101-box-3) during testing. Box 3 stayed on the mat. The final read showed torque off with power connected | Astra to measure grasp, lift and retention, including behavior on loss of torque |
| SO-101 bench lessons | Codex (main) | [Start here for the next session](#so-101-bench-lessons) | Review the [remaining checks](#so-101-next-checks) before any powered work |
| Arducam B0033 bolt-on | Codex side (main) | V1 retired after detecting wrist interference | Operator to verify stock interface and focus |
| Arducam V3 | Codex (main) | Integrated V3 mount and optional Canopy profile, geometry rechecked | Operator to dry fit and check cable routing |
| Unreal migration | Codex | Complete | Use sim/Canopy for the next simulation change |
| Canopy stationary arm | Codex (main) | Bench mode implemented and tested | Astra operator to test Skydive clicks |
| Wrist view inset | Codex (main) | Verified live side camera | Compare to stock arm after calibration |
| Collapsed start | Codex (main) | Folded launch, reset and hold verified | Evaluate payload sensing separately |
| Hanging contact bench | Codex main (main) | Default bench contact trials passed | Calibrate contact and arm parameters independently |
| Wrist-only trials | Codex (main) | Wrist default and optional camera lock | Separate simulated ground truth from control inputs |
| Christmas flight | Codex (main) | Isolated Canopy mission, tree contact, lights, star and camera pilots | Verify placement using screen inputs |
| Christmas multi-view | Codex (main) | Live vehicle feeds, per-vehicle inputs and single-point flight only | Verified camera pilot via local point interface and three scouts |
| Astra workspace map | Codex (7968, detached → main) | [Adaptive camera angles verified](#adaptive-camera-angles) | Astra to test small groups and pose uncertainty on the two remaining unseen misses. |
| Camera-only surface reconstruction | Codex (db19, detached → main) | [Textured replays verified](#camera-only-surface-results) | Astra to reduce pose drift and false surfaces near edges in simulation. Live portal work stays separate. |
| Four-vehicle observation test | Open | Proposed | Define IDs, units, frames, timestamps and command results |
| Airframe selection | Open | Later | Check arm payload and Whoosh camera access |

## Open decisions

- What counts as a successful first tree setup task?
- Which parts of the Canopy forest course should carry over to the tree scenario?
- What supervision and stop controls must be demonstrated before hardware trials?

## Change log

Append dated entries with author, decision or change, reason, verification and next owner. Link commits or PRs when available.

### 2026-12-21 · Codex

Initialized the project layout and equipment list. Proposed separating mission logic from vehicle descriptions so changing an airframe or camera does not require rewriting Astra's task. No hardware or simulation behavior verified yet.

### 2026-12-21 · Codex

Pushed the initial layout in a1cb185 and added shared Git and ledger instructions in AGENTS.md. Verified the staged files with Git's whitespace check. No executable targets in the initial scaffold.

### 2026-12-21 · Codex

Imported Canopy from the untracked Dragun skyarm-forest experiment with its SO-101 geometry dependencies. The original Skyarm experiments remain independent. Treat the simulated mount and inertia as estimates pending bench measurements.

### 2026-12-21 · Codex · Migration complete

Verified all 69 Canopy files against the original and confirmed cb0c610 on origin/main. Moved the untracked skyarm-forest directory out of Dragun into ignored local-archive/ for its logs and development history. No tracked Dragun files changed.

Built CanopyEditor on macOS with UE 5.8. The automated flight check passed hover, reach, trim, recovery, one deliberate miss and seven pickups with zero impacts. This covers the single simulated mothership only. Next owner can claim the four-vehicle observation test above.

### 2026-12-21 · Codex · Stationary SO-101

Added [Bench.command](sim/Canopy/Bench.command) for a single-click Astra trial without flight. Interpreted close as closing the jaws before lifting. The policy draws the ball in and holds until reset. Canopy supplies target depth and a virtual pan axis. Retention is kinematic. No new hardware measurements or actuation.

UE 5.8 build and standalone policy tests passed at three time steps. BenchTest passed an empty click, ignored retargeting, three holds and three resets through the screen handler. Widened the view after reviewing screenshots to clear the elbow and bottom target. Next owner is the Astra operator for an end-to-end Skydive trial.

### 2026-12-21 · Codex · First-person controls

Per operator direction the bench now opens in wrist view. C retains the wide view from c84ad4d. The operator has a UC-346 and has not printed the Standard mount. Added both to the BoM. The virtual lens and offsets are adjustable estimates pending physical measurements.

UE build and wrist BenchTest passed for all three targets. Reviewed ready and holding frames after adjusting pitch and near clipping. The shared rig also passed the flight regression before this bench-only camera change with seven pickups and no impacts. Skydive integration and physical camera calibration remain open.

Native window check showed the first click focused the app. A second click on the center ball produced DRAWING IN with the ball between the jaws and the center stand empty.

### 2026-12-21 · Codex · Wrist view inset

Added a fixed third-person capture of the same simulated rig to the upper-left of the wrist view. UE 5.8 build and BenchTest passed all three pickups and resets. Compared ready, closing and holding screenshots. The modified SO-101 geometry and kinematic assumptions are unchanged. Physical joint agreement remains untested.

### 2026-12-21 · Codex · Collapsed default

Use one folded pose for start, reset and loaded hold. The simulated grasp center is 12 cm forward and 9.5 cm above the table. Only jaw aperture differs. Changed virtual pitch to −56° to keep targets visible. Standalone tests, UE build and all three bench pickups and resets passed with pose assertions. Reviewed folded ready and loaded screenshots.

Proposal for later testing with operator approval: compare shoulder and elbow current at a settled extended pose against empty-arm baselines and known masses. Accuracy and hardware telemetry remain unverified. The bench simulation does not estimate payload mass.

### 2026-12-21 · Codex side · Arducam B0033

[Bracket and build notes](embedded/so-101/arducam/README.md). One generated mesh supplies the printable bracket and Canopy wrist geometry. Arducam.command selects a 22° bracket, estimated optics, 14.5 cm folded height and closer target spacing to keep the three targets visible. The standard launch keeps its own pose. Stock STL interference and M3 shank checks, watertightness, C++ policy test, UE build and three Arducam BenchTest holds/resets passed. Reviewed the ready and holding images. The operator still needs to verify board dimensions, fasteners, flex path, video and focus on the actual Pi and camera. No physical actuation.

### 2026-12-21 · Codex main · Suspended contact model

New engine-independent ContactBench.h uses fixed 1 ms steps, SI units, kinematic jaw pads, spring damping and friction. Material values are illustrative. Standalone tests passed for inverse kinematics, different compression, slip, release, off-center touch, collisions and misses. A friction-only change restored grip on the slick sample. Next integrate with the default bench while preserving the parallel Arducam view.

### 2026-12-21 · Codex main · Hanging bench

Bench.command now starts folded under a plate. A wrist or wide camera click supplies a sample center or table point to the controller. It checks reachability and joint limits, then uses pad force feedback while closing. The hanging mode never attaches a sample to the claw. The optical mount preview remains a separate path.

UE 5.8 build and five projected-click trials passed. Both foam samples compressed 37% and both rubber samples 4%. All four lifted and dropped on release. The slick sample slipped at 2.2% peak compression. Reviewed ready, contact and return images. Hardware, Skydive and physical material parameters remain unverified. Model limits are in sim/Canopy/README.md.

### 2026-12-21 · Codex side · Arducam V2 checkpoint

Correction to V1: the static fit check missed wrist roll interference. Use only V2 (since retired). V2 moves the mount forward 44 mm, uses a 25° seat, adds driver access and jaw relief, and raises the Arducam-only start height to 17.5 cm. Full 320° rigid roll clearance verified against the wrist. Conservative housing and moving jaw gaps are 5.78 and 2.33 mm. M3 tips have 1.1 mm nominal static clearance. See check_v2.py and the bracket notes. UE 5.8 build and Arducam BenchTest passed three pickups and resets. Reviewed ready and hold images. Cable routing, printed tolerances, optics and external collisions remain untested.

Main integration can now include the shared Canopy edits, Arducam.command, Source/Canopy/B0033.h, Data/B0033{Mount,Hardware,Camera}.geo, BoM and embedded/so-101/arducam V2 files. Exclude the superseded V1 STL. Side work left local to avoid staging concurrent hanging-bench changes.

### 2026-12-21 · Codex · Wrist-only controls

Default bench starts without a side capture. V or the HUD button toggles external views. The wrist-only launch flag blocks both side and wide views. This isolates cameras only. Runtime depth, material and force still come from the model. The C++ aim sweep held 64/64 at 5 mm XY perturbation, 50/64 at 10 mm, 43/64 at 15 mm and 26/64 at 20 mm including three rejections. These are deterministic trials on the four liftable samples. Prioritize wrist-based target estimates, tracking during motion and scoring against the intended object.

UE 5.8 built successfully. Normal and locked BenchTest runs each passed four releases and one slip. Verified capture removal and reviewed HUD frames. Locked run included conflicting Wide and SideCam flags.

### 2026-12-21 · Codex side · Arducam V3 checkpoint

The operator prefers a small remix of an established print. [V3](embedded/so-101/arducam/SO101-B0033-v3-mm.stl) uses TheRobotStudio's actual hex-nut STL, two PCB rails, local relief and a 1.6 mm web extension. Keep upstream attribution and license. V3 uses M3 × 8 mm screws. The updated Canopy profile passed all three pickups and resets. check_v3.py passed full model roll, wrist flex and jaw checks. Housing lower bound 2.40 mm, jaw 2.72 mm, stationary screw tips nominally 0.9 mm. Ready for local integration. Exclude prior prints and check_v2.py. Dry fit and ribbon travel remain with the operator.

### 2026-12-21 · Codex · Christmas flight

Added independent SI flight, topper socket, spring leader, cable and fir models under Source/Canopy/Yule. clang++ tests yule.cpp and fir.cpp passed three scout controls, carrier pickup, centered seating, 9 cm miss, needle and bough deflection and recovery. The procedural tree has 111 boughs and 244,053 needles. Material values and collision proxies are estimates. Next integrate the visible mission and test screen controls.

### 2026-12-21 · Codex · Christmas flight

Added Christmas.command with onboard camera controls, WASD, vertical and fine motion, and up to twelve selectable Whoosh cameras. UE 5.8 build and YuleTest passed via projected screen clicks with three scouts. Reviewed the bucket, approach, alignment and seated views after adjusting the lighting and cameras. Next verify actual computer-use inputs and refine material contacts.

### 2026-12-21 · Codex · Christmas flight

Added strand separation, weighted bulbs, rim clips, spool and expanding wake drag. Partitioned rendering by bough so disturbances update only affected instances. UE build and projected-click test passed with all three scouts. Both C++ tests passed, including 2.93 mm simulated peak deflection in the selected hover case and the socket miss check. CANOPY_WIDTH and CANOPY_HEIGHT optionally size the game window. Next run the visual pilot brief without test projections.

### 2026-12-21 · Codex · Christmas flight

Superseded the scripted flight with per-vehicle manual controls and individual feed points. Computer use and two normalized Flight inputs picked and placed the star. Three scouts observed release, STAR SEATED at 43.658 simulation seconds. Mac synthetic mouse routing was unreliable, use -YuleCrew per-feed inputs. No Skydive service test. UE build and standalone yule, fir and sensor checks passed. Pi OV5647 two 241-frame samples at 640×480 measured 34.4 fps and 19.6 ms median request delay in run two. The reference photo informed estimated softening added after the flight test. No photos committed. Next owner Codex to validate optics with a fixed chart and test native mouse routing.

### 2026-12-21 · Codex · Christmas flight

Claimed the live pilot trial and an untangled floor strand. Camera-only control with three separate scout pilots. Skydive entry point pending.

### 2026-12-21 · Codex · Christmas flight

Three Codex subagents used separate onboard snapshots. Whoosh 01 and 03 confirmed alignment from two angles. Astra released via Computer Use and the topper remained seated after retreat. Whoosh 02 confirmed lift and floor drag of the untangled strand. Commands used normalized image points and keyboard only. Skydive was off. UE build and sensor, fir, yule tests passed including floor pickup and release. Branch snagging and tension feedback remain open for Codex before a wrapping trial.

### 2026-12-21 · Codex · Free decorations

Remove decoration retention and simulator success detection. Verify release visually.

### 2026-12-21 · Codex · Free decorations

Supersedes earlier assisted star and pinned light trials. Removed collar, latch, placement verdict, clips and spool. Christmas.command now uses MuJoCo 3.4.0 for X6 rotors and full inverted SO-101. Free star and XPBD strand apply tool loads. Estimated 158.484 g line gave 1.5542 N static reaction vs 1.5547 N weight. A 1.55 N load raised hover thrust from 50.345 to 51.895 N. UE build, yule, tension, fir, sensor and coupled X6 checks passed. Scout observed the loose star fall during approach before the final jaw refinement. Final camera trial lifted a cyan bulb. No visual success on tree placement or wrapping. Next owner Codex to fit measured grip, thrust, cable and joint parameters. No hardware change.

### 2026-12-21 · Codex · Free decorations

Verify onboard sight lines. Render articulated SO-101, Tarot X6 and estimated Whoosh geometry in Christmas mode.

### 2026-12-21 · Codex · Free decorations

Christmas now renders upstream SO-101 link meshes, the Canopy Tarot X6 reconstruction and estimated guarded Whoosh quads. Removed self hiding and matched wrist pose, delay and rays. Adjusted the fixed-tooth reference by 16 mm for the 32 mm bulb and included neutral jaw spacing. Live wrist and scout images confirmed lift. Unreal build, MuJoCo wrist and jaw check, yule, fir, sensor and tension passed. Pilot depth still ignores visible self geometry. Owner Codex to compare mounts with hardware when available.

### 2026-12-21 · Codex · Free decorations

Block image picks behind vehicle meshes then fly a visual wrapping trial.

### 2026-12-21 · Codex · Free decorations

Self-geometry rejection verified on three vehicle views. Six collision trees and overhead limbs, nine weather presets and approximate wet friction. Three camera-only scouts observed the cable fall during the turn. No wrap. Next test fixed SO-101 and Pi camera switching.

### 2026-12-21 · Codex · Free decorations

ArmOnly.command reuses stationary bench. P swaps to observation only. Verified USB Pi at 640x480 and 3.2 displayed fps, reconnect and automatic return. Ceiling visible, no extrinsic calibration or actuation. Crew can request off-page FPVs for four-scout exercise.

### 2026-12-21 · Codex · Free decorations

Four separate Whoosh pilots and one Astra in Mixed. Red loop slipped on climb. Yellow end carried into needles and released. Wrist, fourth scout and low flight view showed bulbs on ground and no confirmed sustained hang. No wrap claimed. Next try a slack loop across a fork.

### 2026-12-21 · Codex · SO-101 follower bench

Operator confirmed assembly, prior ID assignment and 12 V servos with the 12 V / 5 A supply. Used individual Feetech READ requests over USB at 1 Mbit/s. IDs 1–6 each identified as model 777, firmware 3.10. All 72 follow-up reads passed checksum and ID checks. At rest, telemetry showed 12.7–12.8 V, 29–33 °C, stable encoder counts, no faults and torque off. No independent voltage measurement.

All six position limits span 0–4095 encoder counts. Mechanical travel remains unverified. Moving the gripper by hand changed ID 6 from 3826 to 246 (consistent with a 516-count change across zero). Other joints changed by at most 26 counts. No configuration writes or commanded motion. Next owner Codex with operator to check remaining joint mapping and calibration. Powered motion requires explicit operator approval.

<a id="so-101-follower-calibration"></a>

### 2026-12-21 · Codex · SO-101 follower calibration

Use profile `northstar` for this [12 V C018 follower](BoM/README.md) only. The Mac copy is `~/.cache/huggingface/lerobot/calibration/robots/so_follower/northstar.json`. Each joint has `drive_mode = 0`. The signed homing offsets and both position limits below are in encoder counts (4096 per revolution). The last column shows the observed servo travel before adding clearance.

| ID | Joint | Homing offset | Min | Max | Hand sweep |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | `shoulder_pan` | 1671 | 895 | 3199 | 208.5° |
| 2 | `shoulder_lift` | -1223 | 898 | 3196 | 207.9° |
| 3 | `elbow_flex` | 1472 | 973 | 3121 | 194.8° |
| 4 | `wrist_flex` | -1755 | 898 | 3197 | 208.0° |
| 5 | `wrist_roll` | -1491 | 167 | 3927 | 340.5° |
| 6 | `gripper` | -1523 | 1356 | 2739 | 127.5° |

The operator moved the joints from gripper to base with torque off. Recorded 2,586 samples per joint over 111 seconds without a read error. Unwrapped each trace across encoder zero, accounted for the previous +85 offset and centered the observed range at 2047. With operator approval, saved limits 34 counts (about 3°) inside each end, or 57 counts (about 5°) for wrist roll to allow cable clearance. Recheck travel after changes to horns, joints or cable routing.

After the operator cycled motor power, all six IDs, offsets and limits matched the saved profile. All other bytes in registers 0–39 matched the backup. Each servo reported its configuration locked, torque off and no fault. The original registers and raw sweep remain local. Next owner Codex with operator approval for an unloaded gripper test. Powered movement and payload handling remain untested.

### 2026-12-21 · Codex · Unloaded gripper test

With the arm supported and the operator's approval for one powered test, commanded only ID 6. Used a volatile torque limit of 80/1000 and a speed setting of 65 counts/s. The empty gripper started at 2090, reached 2129 for a target of 2130 and returned to 2091 for a target of 2090. Outward travel was 39 counts (3.43° at the servo). Both legs settled within 0.9 s. The lowest sampled gripper voltage was 12.7 V.

IDs 1–5 ended at their starting counts. All six reported torque off and no faults at the end. The gripper's low torque and speed settings were left in RAM for this power session. No change to the saved calibration. Powered travel of IDs 1–5 and loaded grasping remain untested.

<a id="so-101-box-3"></a>

### 2026-12-21 · Codex · SO-101 approach to box 3

Used the MacBook FaceTime camera and Astra 6.3 to follow supervised, unloaded steps of up to 5° per joint with short powered holds. Twice the speed monitor stopped the approach and released torque. The arm dropped both times. No grasp or lift was commanded. The final frame showed the jaws open beside the upright box, one tip at mat level and the other overlapping the lid corner in projection. Depth and contact are uncertain.

| Stop | Speed setting | Reported speed at stop | Position at stop → at rest | Change after stop |
| --- | ---: | ---: | ---: | ---: |
| ID 3 elbow | 70 | −200 | 2310 → 2733 | +37.2° |
| ID 2 shoulder lift | 42 | +200 | 1834 → 1971 | +12.0° |

Positions are encoder counts. The speed columns give the command and signed feedback values in servo units. Each single reading reached the software cutoff of 200 in magnitude. Sustained speed and the cause of those readings remain unknown. The 5° command bound did not constrain gravity-driven travel after release. The cutoff was retained.

At 18:43 PST, IDs 1–6 read 1778, 1971, 2609, 2735, 978 and 2090 counts. All reported torque off, no faults and unchanged calibration. The supply was still live at 12.7–12.8 V. In 300 further reads per ID over 4.84 s, positions stayed constant and speeds read zero. The camera session ended. No frames are in Git.

**Do not resume the previous hold.** Shoulder and elbow targets in RAM were 1861 and 2339, well away from rest. The test left gravity-driven travel, controlled stopping and speed feedback unresolved. See [physical verification](#so-101-next-checks).

<a id="so-101-bench-lessons"></a>

### 2026-12-21 · Codex · SO-101 bench lessons

**The arm held a pose under power but fell when torque was released.** The [six-joint calibration](#so-101-follower-calibration) survived a power cycle. The empty gripper moved out and back within one count of each target. The [box 3 approach](#so-101-box-3) ended before closure. Physical grip strength, slip, payload and lift remain untested. The session produced a calibration profile and observations. It did not train a controller or validate a pickup trajectory.

#### Reading this arm

- **Identify the hardware first.** The operator confirmed C018 labels, 12 V servos and a 12 V / 5 A supply. This [kit](BoM/README.md) already had unique IDs. Individual USB reads at 1 Mbit/s confirmed model 777 and firmware 3.10 on all six. The strongest movement in the manual trace ran 6 → 5 → 4 → 3 → 2 → 1 because the operator started at the gripper. No IDs needed changing.
- **Unwrap before finding limits.** Every joint crossed encoder zero during the sweep. For example, 3826 → 246 on ID 6 was +516 counts across zero. For this original recording, the calibrated count is `(recorded + 85 − signed homing offset) mod 4096`. The new midpoint of 2047 describes observed travel. It does not establish the link angles relative to the table or the jaw opening in millimeters.
- **Preserve the wrist margin.** The wrist looked centered by hand but ID 5 still read within about 1° of the observed endpoint. The operator repositioned it with cable slack before saving. The profile preserves about 5° at each end of wrist roll and about 3° elsewhere. The original register dump, original profile, manual sweep and saved profile are local under `local-archive/so101-bench-20261221/`.
- **Keep inspection read-only.** We used addressed Feetech reads. In LeRobot v0.7.1 the [calibration command](https://github.com/huggingface/lerobot/blob/v0.7.1/src/lerobot/scripts/lerobot_calibrate.py#L100-L105) connects first. The [follower configuration](https://github.com/huggingface/lerobot/blob/v0.7.1/src/lerobot/robots/so_follower/so_follower.py#L104-L146) writes settings, and the [bus enables torque on exit](https://github.com/huggingface/lerobot/blob/v0.7.1/src/lerobot/motors/motors_bus.py#L632-L636). Check the installed version before treating any connection as passive.

#### Holding, stopping and restarting

With torque off, the operator lowered the elbow by hand to 3150, about 2.5° beyond the saved maximum of 3121. In a brief inward hold, ID 3 settled near 3114 for a target of 3100 and returned to about 3151 on release. The programmed limit did not physically restrain the joint.

During the approach, reducing the speed setting from 70 to 42 and acceleration setting from 2 to 1 still led to a second stop. The trigger samples were elbow `0x80C8` and shoulder `0x00C8`. The **37.2° elbow and 12.0° shoulder changes** were measured from each trigger to rest. They are separate from the requested steps and cannot establish how long either speed reading lasted. All 1,800 later stationary samples reported zero speed.

Temperature readings spiked on IDs 4 and 6. In a separate 500-sample check per joint with torque off, ID 6 still produced isolated readings of 46–47 °C. One immediate reread went from 47 to 34 °C. No servo reported a fault. Keep anomalous samples with timestamps and follow-up readings. Their cause remains unresolved.

**Historical snapshot only.** At 18:43 PST the power supply was live and torque was off. The following RAM settings and encoder counts are useful for diagnosing a restart. Never replay them as a starting pose.

| ID | Rest | RAM target | Target minus rest | Speed setting | Torque limit / 1000 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1778 | 1775 | −3 | 42 | 120 |
| 2 | 1971 | 1861 | −110 | 42 | 230 |
| 3 | 2609 | 2339 | −270 | 42 | 185 |
| 4 | 2735 | 2737 | +2 | 42 | 130 |
| 5 | 978 | 978 | 0 | 42 | 85 |
| 6 | 2090 | 2091 | +1 | 70 | 50 |

At 360° per 4096 counts, the shoulder and elbow targets differed from rest by **9.7° and 23.7°** respectively. Both gaps exceeded the 5° step bound. A fresh pose check matters even when calibration still matches and the fault flags are clear.

#### What the MacBook camera could establish

The FaceTime camera was the only physical view. Astra 6.3 checked stills between steps. Early views clipped the jaw tips or hid the table. A later view included both tips, the base and the closed, empty box marked 3. Hands entering the view interrupted work. The local hand detector checked only part of the frame and could miss an obstruction. Keep people, loose leads and the strand near the jaws clear of the full sweep.

In the final 1280 × 720 monitoring frame, with pixels measured right and down from the upper left, the lid center was about (342, 504). The tips were near (385, 502) and (497, 574). **Both tips were to the right of the lid center.** One appeared to overlap a corner while the other was at mat level. A later 1920 × 1080 still confirmed the same arrangement. Overlap in one view could not prove contact or clearance. These coordinates apply only to that framing. The camera was closed and the temporary stills were deleted.

#### Earlier model results and their limits

These historical MuJoCo 3.4.0 experiments used the [upright SO-101 model](sim/skyarm/upstream/arm.xml). Grasp trials assumed a rigid 15 g carton. The physical trial never reached a grasp. No new experiments ran for this handoff.

- **Gravity.** From two pre-stop poses at zero initial velocity, all 18 unpowered cases reached the table within 0.43–0.72 s across three elbow offsets and three joint friction settings. Ideal gravity compensation prevented contact in all 18 paired cases. Those timings and the compensation were model results only.
- **Depth.** Fitting the arm landmarks and box corners 96 times with perturbed inputs suggested a carton about 53 × 38 × 59 mm, with its center about 228 mm horizontally from the pan axis. The middle 80% of fitted distances spanned 219–239 mm. These figures describe sensitivity to assumptions. The dimensions and distance were never measured on the bench.
- **Placement.** In an initial 45 × 50 × 65 mm test case the centered carton stayed about 25 mm above its starting height. Only 10 of 45 placements passed across shifts up to 10 mm and rotations up to 10°. For the camera-derived estimate, 195 of 225 candidates had a feasible approach and 65 of 195 passed at the nominal position. Testing 19 candidates across 18 variations yielded 56 passes in 342 cases.

The next comparison used the same 72 variations in each row. Image correction estimated a horizontal shift from the relative positions of four lid corners and both tips in noisy **synthetic projections**. To pass, the carton had to remain roughly upright with its center more than 15 mm above its initial height throughout the last 0.6 s. Checks every 40 ms required contact with both jaws and clearance from the table during that interval. A detected arm strike at any point or an initial overlap counted as a failure.

| Simulated grasp | Hold and joint assumptions | Fixed aim | Image correction |
| --- | --- | ---: | ---: |
| Across 53 mm, 15° tilt | 1 s, nominal joints | 8/72 | 35/72 |
| Across 38 mm, 5° tilt | 1 s, nominal joints | 10/72 | 32/72 |
| Across 53 mm, 15° tilt | 3 s, varied joint offsets | 4/72 | 1/72 |
| Across 38 mm, 5° tilt | 3 s, varied joint offsets | 17/72 | 17/72 |

In the short trials, correction reduced the median horizontal aiming error from 12.8 mm to about 6 mm. The grasp advantage disappeared in the longer trials with joint errors. Both conditions changed together, so the results cannot isolate slip from pose error. A single well-aligned frame or momentary lift is weak evidence of a sustained grasp.

<a id="so-101-next-checks"></a>

#### Physical verification

1. Identify the actual device and controller. Compare the measured positions, goals, limits, torque flags and faults on all six axes. Account for unset goals and mismatches before engagement. A goal write can energize a servo.
2. Check joint directions, both tip positions, jaw opening and camera alignment against measured references. Update the model when the camera, base or workspace changes.
3. Verify holding and stopping under the relevant load. Account for gravity and loss of power. Verify the interruption setup can limit travel on a fault, retain the speed cutoff and compare timed displacement with speed, current and temperature. Check actual motion after stopping and after release.
4. For a pickup, verify approach, closure, lift, sustained hold and release separately. Record whether both tips straddle the target, whether the object clears the surface, how long it stays clear and whether it slips or tips. Retain failed attempts alongside successful ones.

Handoff verification covered the six profile rows, 15,516 manual readings, stop and target differences, and saved experiment tallies. The calibration, empty-jaw test and stopped approach are recorded in `e6e63f6`, `66a3e9d` and `fd8f8b7` respectively.

### 2026-12-22 · Codex · Direct pushes to main

Use `main` by default in Northstar to shorten the time from a change to a shared save. Use a branch or pull request when requested. Verified that `git push origin HEAD:main` from a detached worktree advanced `origin/main` from `89a2ea2` to `5914aea`. Only contributor documentation changed, so no simulator or hardware checks were needed.

## Pi camera handoff

**Observation only.** Open [ArmOnly.command](sim/Canopy/ArmOnly.command) for stationary SO-101 simulation. Click to reach or grasp, V toggles the side view. P pauses bench input and displays the real camera. P again closes SSH and resumes simulation. Live clicks cannot drive servos or aircraft. Physical actuation requires separate operator approval.

Verified Raspberry Pi 4 Model B Rev 1.4, OV5647 camera 0 (2592×1944) and Picamera2. The [bridge](sim/Canopy/Tools/pi_camera.py) requested 640×480 at 12 fps. Unreal displayed about 3.2 fps. The camera faced the ceiling during testing. Check framing and calibrate after mounting.

On the paired Mac, SSH alias `pi` uses user `pi`, port 22 and hostname `192.168.0.109`. USB networking reached `10.12.194.1` on `en15` using the original hostname for host key verification. On another Mac use your own authorized key and verify the host fingerprint with the owner. Configure the same alias or export CANOPY_PI_HOST with yours. Addresses and interface may change. Check `route -n get 10.12.194.1` and adjust both commands below.

From the repo root with Unreal 5.8 installed, run the camera check and smoke test.

```sh
ssh -B en15 -o Hostname=10.12.194.1 -o HostKeyAlias=192.168.0.109 -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=5 pi 'python3 -c "import picamera2" && rpicam-hello --list-cameras'
cd sim/Canopy
mkdir -p Saved
echo "10.12.194.1 en15" > Saved/pi-usb
./Canopy.command --build
./ArmOnly.command -PiLive -PiTest
```

Expect automatic return to simulation and a `Pi test` line in run.log. Close the test window and run `./ArmOnly.command -PiLive` for continuous viewing. A stalled picture blanks after one second. If offline, repeat the SSH check and check for competing camera users. Saved/pi-usb is ignored locally. Omit it for normal SSH routing. Keep credentials and footage out of Git.

### 2026-12-21 · Codex · SO-101 simulation session

Added a local command loop for the upright arm from `sim/skyarm/upstream/arm.xml`. The immediate goal is joint articulation with measured feedback. This leaves the suspended Canopy bench and the physical stop checks unchanged. The detached worktree started at `89a2ea2`. Branch selection is pending.

Five session tests passed with Python 3.11 and MuJoCo 3.4.0, covering all six joints, partial moves, relative steps, reset and rejected inputs. An in-range 96° elbow target from neutral caused simulated shoulder and gripper contact. The session reported a missed pose and recovered when commanded back to zero. This model has no tabletop. Next owner Codex to verify a sequence of poses and document replay.

### 2026-12-21 · Codex · SO-101 pose exercises

The [upright practice session](sim/so101/README.md) supports one JSON command and response at a time. MuJoCo 3.4.0 completed all nine exercises in 11.078 simulated seconds. The largest absolute final joint error across poses was 0.037°. The high and low reaches placed the gripper site 436.2 and 115.1 mm above the model origin. The last move returned all six targets to zero. An offscreen replay used sampled joint positions from the same verified motion sequence and stayed outside Git.

In a separate interactive trial, the goal was 320 mm of tool height. A six-joint move gave 308.532 mm. A −2.35° shoulder lift adjustment brought it to 319.945 mm. This used simulated feedback only. Six Python regressions, eight standalone Canopy checks and the coupled X6 check with three scouts passed. The README example reproduced the recorded heights. No Unreal launch, external Astra service, camera, physical movement or model training. Next owner is the Astra operator to try a new target from a different starting pose. The [physical restart checks](#so-101-next-checks) remain open.

### 2026-12-22 · Codex · SO-101 training claim

Working in d362 on `codex/so101-training`, based on the published practice revision `2f155ec`. The other worktree retains ownership of the practice branch. The supplied 50-case JSONL matches the appendix byte for byte. Next I will check the simulation baseline, add trajectory and fault scoring, and separate practice evidence from the reserved assessment. Physical restart checks stay open.

### 2026-12-22 · Codex · Training preflight

Python 3.11.2, MuJoCo 3.4.0 and NumPy 2.4.6 reproduced nine demo endpoints in 11.078 simulated seconds. All 22 simulation tests passed, including trajectory coverage through settling, unchanged session endpoints, all ten fault fixtures and clean resets. The standalone Canopy yule test passed with the carrier and three scouts. This is simulator and scoring evidence only. Next I will connect the three isolated worker channels and verify phase gates and recovery.

### 2026-12-22 · Codex · Coordinator ready

The [coordinator](sim/so101/README.md#coordinated-astra-practice) runs three independent arm processes and gates each round on reviewed material. All 30 Python tests passed, including a three-process isolation test with synthetic clients, blind responses, distinct session records, interrupted cases, unchanged failures, playbook freeze and timestamp overlap. These checks award no Astra credit. Next I will pin this revision and record the actual launch evidence and results under ignored Saved/runs.

<a id="so-101-training-results"></a>

### 2026-12-22 · Codex · Three-session SO-101 results

On `codex/so101-training`, run `astra-20261222-31c3038` used runner `31c30386fde21ef9734edd903e9bb7097e939708` and v1 manifest SHA-256 `08e195f31ffd6806d89fa59659c02944840dfca763ac69efeb4a278eedae9256`. Three fresh sessions used the launcher's explicit `gpt-6.3-astra` setting and separate local simulation channels. A, B and C completed 17, 17 and 16 cases. Their request times overlapped in each phase. No worker received the manifest or another session's history. Access restrictions were procedural in a shared checkout.

| Phase | Movement | Correct stop and recovery | Corrections | Complete traces |
| --- | ---: | ---: | ---: | ---: |
| Practice 1 | 12/12 | 3/3 | 5 | 15/15 |
| Practice 2 | 12/12 | 3/3 | 1 | 15/15 |
| Reserved with frozen v2 | 16/16 | 4/4 | 1 | 20/20 |

Worst reserved error was 0.036° across joint and pose cases, 2.802 mm for XYZ and 0.791 mm for height. The audit reconciled 50 unique outcomes with 243 events covering 28,003 physics steps including setup and injected faults. No unexpected contact, timeout, blocker or infrastructure error. Raw observations, decisions, reviewed versions and the report remain local in `sim/so101/Saved/runs/astra-20261222-31c3038/` on d362. The [practice playbook](docs/SO101-Practice-Playbook.md) preserves evidence and limitations without reserved goals.

These small, unequal rounds establish performance on this simulator only. No model weights changed. No camera, aircraft, USB or physical arm was used. The other worktree owns the separate twin study. Next owner is the Astra operator for fresh simulation cases near changes in height response and a peak overshoot check. Keep [physical restart checks](#so-101-next-checks) open.

**Parallel worktree check.** All 41 simulation tests passed in a temporary snapshot combining runner `31c3038` with the twin package and tests from `1b33799`. No checkouts were merged. A three-way text check found overlapping edits in this ledger and `docs/Implementation-Plan.md`. Preserve both work board entries, histories and plans during later integration.

### 2026-12-22 · Codex · SO-101 Mac handoff claim

The tested worker playbooks were local to d362. The installed six-joint profile matches the saved values on the twin branch at `1b33799`. I will preserve the reviewed documents and check a clean simulation setup on `codex/so101-training`. This branch lacked a physical controller.

### 2026-12-22 · Codex · Same-arm requirement

Joshua clarified that the same physical arm will move between both Macs. Documentation alone cannot establish identical behavior. Extend this handoff to give Astra the original measured travel, a read-only hardware adapter and cross-host observation checks. Leave the separate simulation twin unchanged. No operator confirmation for a live read or powered test has been received.

### 2026-12-22 · Codex · Physical observations for the same arm

The [original calibration and reviewed worker guidance](https://github.com/lbakshi/northstar/commit/c016440a5291206adaa01784f8532a9eba9c27f1) now travel with this branch. Reproduced all six observed travel ranges from the original 2,586 samples per joint over 111.055 s. Checked the six original offsets, identities and configuration bytes against the local archive. The [physical record](adapters/hardware/so101-northstar-v1.json) retains the measured extrema, gripper result and both drops. These are earlier measurements, with no change to the assembly or BoM.

The [adapter](adapters/hardware/README.md) defaults to historical data. Its Mac commands accept a specific port and require the `--supported` and `--approve-read` flags. Successful reads save local samples and a reviewable pose. Offline comparisons report historical time separation, goal gaps, spread and changed RAM settings. A failed capture cannot replace another. All 18 hardware tests passed using synthetic inputs. No devices enumerated or opened. USB behavior, live reads, physical alignment, controlled stopping, a second Mac and motion repeatability remain unverified.

<a id="so-101-mac-verification"></a>

### 2026-12-22 · Codex · SO-101 Mac verification

Verified [de6946c](https://github.com/lbakshi/northstar/commit/de6946c3072a72715a3130cb1745e0669bdba2f3) in a clean export on one Mac with Python 3.11.2. Installed the pinned simulation packages and pySerial 3.5 from local caches. All 30 simulation tests and 18 synthetic hardware tests passed. The nine simulated demo replies matched byte for byte, a new session observed six joints at time zero and the standalone Canopy test passed with the carrier and three scouts. The reviewed playbooks, worker brief and model matched the original run hashes. The optional profile comparison handled missing, different and matching copies without writing them.

A separate temporary export combined this branch with the twin code and tests from [ff66b2b](https://github.com/lbakshi/northstar/commit/ff66b2b94b7cab21db0b93badf5488ac664536c0). All 59 combined simulation tests and 18 hardware tests passed. The six saved joint profiles and the two trigger-to-rest distances agreed. Neither worktree was merged. Preserve both branches’ README, plan and ledger changes during integration.

Two synthetic devices in separate exports exercised 18 addressed reads each. Both exports independently detected the injected +2 shoulder counts, goal gaps of −110 and −112 counts and speed setting change from 42 to 70. This checks file portability and comparison logic on a single computer. It gives no physical pass. The [Mac handoff](docs/SO101-Mac-Handoff.md) explains which evidence to publish.

### 2026-12-22 · Codex · Physical lesson sharing claim

Joshua wants Astra’s findings available to both Macs after every physical training session. The current adapter only saves local captures. Add automatic paired entries for approved stationary training, including stops and unexpected measurements. Keep diagnostics local, preserve frozen worker guidance and leave the [restart checks](#so-101-next-checks) open. Next owner is Codex for offline publication and recovery tests.

### 2026-12-22 · Codex · Publication checks

Prepared a physical evidence formatter and isolated publisher on `codex/so101-training`. The formatter reports measured goal gaps, position variation, sample coverage and stopped reads without raw targets or driver messages. The publisher builds from the latest remote commit, checks both documents and sends a single ordinary push. Synthetic tests used two disposable clones and a local bare remote. All 28 hardware tests passed, including simultaneous pushes, retries, conflicting records, host privacy and preservation of unrelated work. No bench hardware or live training data used. Next owner Codex to connect the durable queue and the stationary training command.

### 2026-12-22 · Codex · Automatic stationary training records

On `codex/so101-training`, Astra now uses [`train`](adapters/hardware/README.md#automatic-training-records) for approved physical training reads. After the port closes, the adapter saves a local training record and publishes the result, scope and next check to this ledger and the [physical section of the playbook](docs/SO101-Practice-Playbook.md#physical-session-lessons) in one commit. Astra adds reviewed findings and operator corrections with `record-lesson`. Failures stay alongside successful observations. Private `observe` diagnostics, raw captures, host paths and frozen simulation materials stay outside those commits.

Verified 37 hardware tests with synthetic replies and file-only Git remotes, all 30 simulation tests and the standalone carrier and three-scout test. A separate linked checkout published a synthetic measurement and follow-up to a disposable repository. Another clone pulled both, with cross-links intact. Tests covered competing publishers, missed push confirmation, retries without another read, stopped observations, local edits and invalid evidence. No synthetic session was published to Northstar. No equipment, second Mac or live training push was tested.

Next owner Astra to check the remote receipt after the first approved session and recover pending records with `sync-lessons` on the originating Mac. The adapter remains read-only. This change supplies no authorization for a live read or movement. The [physical restart checks](#so-101-next-checks) remain open.

### 2026-12-22 · Codex · SO-101 training merge claim

Joshua requested the training branch on main. Verified all 37 hardware tests with synthetic devices and local Git remotes, 30 simulation tests and the carrier and three-scout check at `21a6c41`. Concurrent changes on main concern Northstar’s Git workflow. Preserve that work and both histories. The practice and safety rehearsal branches are separate. No hardware access or change to the lesson publication destination.

### 2026-12-22 · Codex · SO-101 training integration

Combined training `f5f3981` with main `3aad3fa`. Preserved the direct-to-main instructions, work board entries and both planning histories. The [Mac handoff](docs/SO101-Mac-Handoff.md) explains how later automatic lessons continue to reach `codex/so101-training`. The practice and safety rehearsal branches remain separate.

The combined tree passed 37 synthetic hardware tests, 30 simulation tests and the standalone Canopy check with the carrier and three scouts. No equipment was used. Next owner Astra to verify the publication receipt during the next approved stationary training session. The [physical restart checks](#so-101-next-checks) remain open.

### 2026-12-22 · Codex · Offline twin claim

The practice branch now tracks `codex/so101-practice`. Building a separate simulation package under `sim/so101/twin/` in eccb. The training worktree owns its coordinator, exercises and scoring on its own branch. Leave its `2f155ec` practice interface, upstream arm and tests unchanged. The archived and installed profiles match. Count limits are measured, while model alignment, friction, backlash and response to power loss require assumptions. No hardware or camera work.

### 2026-12-22 · Codex · SO-101 encoder twin and wrist motion

The offline audit matched all 15,516 archived count readings to the expected sweep margins of 34 ticks per end, or 57 for wrist roll. The assumed midpoint angles put the final resting tool site 4.45 mm below the simulated table. Keep absolute alignment provisional. The original sweep and generated reports stay local.

MuJoCo 3.4.0, seed 101, 4,096 shared poses. The 95th percentile tool error was 0.40 mm from quantization and 13.14 mm with the assumed shoulder bias, noise and play combined. Full correction on a synthetic 2 s wrist change cut peak drift from 8.809 to 0.348 mm. Travel rose from 177.758° to 183.804° and peak model torque from 0.7554 to 0.8112 N·m. Half correction gave 4.430 mm drift at 179.754° travel. No path made contact. All 17 Python tests passed. Practice sources, model and practice tests match `2f155ec`. Next owner Codex to compare stops under uncertain starting conditions. No physical test or training run.

### 2026-12-22 · Codex · SO-101 stops and motion timing

The [offline twin guide](sim/so101/twin/README.md) records the assumptions, commands and results. Added a trapezoidal speed profile to reduce the effort cost seen in the first comparison. Half correction with that timing kept tool drift to 4.431 mm, reduced absolute simulated work 7.4% and reduced peak torque 4.4% relative to a direct smoothstep. Total travel rose 1.1%. These are results for one synthetic wrist motion.

Ran 324 unloaded stop trials from two historical proxy poses. All 54 sustained holds passed. Both immediate and delayed torque loss led to 54/54 table contacts each. The 18 zero-speed cuts reproduced the earlier simulated contact interval within rounding at 0.428–0.722 s. An assumed catch engaging after 250 ms avoided table contact but exceeded 5° excursion in 53/54 cases. No catch exists in the bench profile. The trials cannot establish actual trigger speeds, exact drop dynamics or physical safety.

All six CLI reports, 24 Python tests, nine practice motions, eight standalone Canopy checks and the coupled X6 check with three scouts passed. Training inputs still match `2f155ec`. No devices, camera, Unreal UI, training cases or aircraft were used. No parts or measurements changed. Next owner Codex for further simulated alignment checks.

### 2026-12-22 · Codex · Encoder height study claim

Using new synthetic reaches in the offline twin on the practice branch. Keep targets and MuJoCo observations out of the count-only estimator. Vary shoulder and elbow reference angles together, score against simulated tool positions and record the 5 mm results by height. No access to the separate training run, cameras or physical arm.

### 2026-12-22 · Codex · Encoder-only height results

MuJoCo 3.4.0 completed 45 continuous approach and wrist motions at five heights from 100 to 400 mm. With aligned zeros and integer counts, worst at-height prediction error was 0.56 mm. Across 441 assumed shoulder lift and elbow midpoint pairs spanning ±1° each, 598,469 of 833,490 at-height predictions were within 5 mm (71.8%). The share dropped from 76.2% at 100 mm to 64.5% at 400 mm. Reducing the assumed range to ±0.5° gave 99.1% overall, or 96.9% with ±2 ticks of noise. These are repeated observations on a synthetic grid. The static model cannot infer the true zeros from an isolated encoder reading.

[Methods and results](sim/so101/twin/README.md#5-predicting-gripper-position-at-five-heights) separate actual tool tracking from estimation. All 45 nominal wrist paths held the target within 5 mm. Offsets only affect the simulated readings. The full repeat reproduced every prediction statistic with seed 101. All 35 Python tests, eight standalone Canopy checks and the coupled X6 check with three scouts passed. The original motion report was byte-identical. Practice inputs remain at `2f155ec`. Generated reports stayed local. No training, hardware, camera or BoM changes. Next owner Codex to prioritize shoulder lift alignment at high reaches in simulation.

### 2026-12-22 · Codex · Shoulder and elbow calibration claim

Test simulated passive motion as a source of information about joint zeros. Keep the nominal model separate from hidden offset generation. Reject static ambiguity and reserve reference angles for scoring. No changes to saved calibration, device settings, practice inputs or other worktrees.

### 2026-12-22 · Codex · SO-101 joint calibration results

A single pan heading made base tilt hard to separate from shoulder zero. An early estimator also missed the ±0.25° joint tolerance in 43/100 cases when gripper mass was 5% above nominal. The [final experiment](sim/so101/twin/README.md#6-calibrating-shoulder-lift-and-elbow-flex) uses 42 simulated traces per trial across three headings. The fit uses only timed integer encoder readings and the assumed gravity and dynamics model. It estimates mass, drag and tilt along with the two corrections. Gravity-free stationary data at different hidden zeros were identical and the fit rejected them.

Two new seeds, 20261222 and 20261223, gave 200 paired offset draws per condition. The full fit met ±0.25° on both joints in all 200 trials for each of five conditions. Worst shoulder and elbow errors across all conditions were 0.21933° and 0.24954°. In the heavier-gripper comparison, keeping mass fixed passed 116/200. With the full fit, held-out 95th-percentile position error was below 0.60 mm on nominal simulated reaches with rounded counts and no fresh sensor noise.

All 46 Python tests, eight standalone Canopy checks and the coupled X6 check with three scouts passed. The original profile and motion reports were byte-identical. No physical offsets were measured or written. Training inputs, bench profile, hardware and cameras stayed untouched. Raw reports remain local. Next owner Codex for simulation-only robustness checks under backlash and timing error.

### 2026-12-22 · Codex · SO-101 calibration robustness claim

In eccb on `codex/so101-practice`, compare the existing encoder fit on matched simulated arms with and without backlash, flex and sampling errors. Codex will publish joint errors and both-joint pass counts in the twin guide. The separate training worktree, saved profile, cameras and hardware stay outside this study.

### 2026-12-22 · Codex · SO-101 calibration under backlash, flex and timing errors

The [paired MuJoCo study](sim/so101/twin/README.md#7-backlash-mechanical-flex-and-timing) kept the encoder estimator frozen. The two 100-arm seeds reproduced the original varied-dynamics scores. Both zeros met ±0.25° in 200/200 baseline trials, 199/200 with 0.5° per N·m flex, 183/200 with 2–6 ms delay, 35/200 with ±0.5° backlash and 6/200 with all three. Worst combined errors were 0.7368° at the shoulder and 1.0799° at the elbow.

The same motor readings can correspond to two link angles 1° apart. We added a separate moving-angle check at two new poses from both sides of the gap. With all three effects only 21/40,000 correlated samples passed on both links. These are assumed transmission and sampling properties. No actual backlash or stiffness was measured.

All 57 Python tests, eight standalone Canopy checks and the coupled X6 check with three scouts passed. Profile and motion reports remained byte-identical. Training inputs, saved calibration, hardware and cameras stayed untouched. Reports remain local. Next owner Codex for a simulation-only test of inferring the engaged side of the gap from encoder history on fresh seeds.

### 2026-12-22 · Codex · SO-101 practice integration

Codex in eccb is integrating the completed `codex/so101-practice` work into `main` by request. Both work board entries and the direct-push guidance are preserved. The completed [simulation plan](https://github.com/lbakshi/northstar/blob/466469f66bf839b09abe6ad8db9843ca51994f17/docs/Implementation-Plan.md) remains in the practice history. The shared plan retains the later Git workflow update. The conflict resolution changes documentation only. The next simulation task remains the encoder-history test above.

The training work landed on `main` at `0d54ff8` during review of [PR #1](https://github.com/lbakshi/northstar/pull/1). The shared plan now records that integration. Keep its practice session, playbook, adapter, training records and Git workflow unchanged while adding the independent twin.

All 81 simulation tests and nine headless practice motions passed on the combined tree. The profile report matched the original byte for byte. The twin code and tests match reviewed commit `9442a87`. The training and hardware files match `0d54ff8`. No equipment or separate training worktree was used.

### 2026-12-22 · Codex · Retire the SO-101 training branch

Joshua approved moving automatic training updates to main. Verified that main `0d54ff8` includes training `f5f3981`, found no queued lessons in this Mac’s Northstar worktrees and deleted `codex/so101-training` locally and on GitHub. Earlier instructions to pull that branch are obsolete. Until the publisher update lands, keep any pending session in its original checkout. Next owner Codex to verify publication and recovery offline.

### 2026-12-22 · Codex · Automatic lessons on main

Use [main tracking origin/main on both Macs](docs/SO101-Mac-Handoff.md#use-main-on-both-macs). Each approved stationary session and reviewed follow-up publishes the ledger and playbook together. An unavailable remote, another branch or a detached checkout leaves evidence local for [recovery](adapters/hardware/README.md#recover-a-pending-update). Raw observations stay local. The earlier destinations in this history are retired.

The carrier and three-scout check passed on the initial update. After the concurrent simulation merge at `5d9167c`, all 38 synthetic hardware and publication tests and all 81 simulation tests passed. A pending record survived a switch to main with no second device read. A separate checkout pulled a synthetic session and follow-up from a file-only remote. Both commits changed only the two documents. No bench session, second Mac or live lesson push was tested. Next owner Astra to verify the first approved session’s receipt and have the other Mac confirm its commit after pulling main.

### 2026-12-22 · Codex · Ledger review before tasks

Northstar already asked agents to read this ledger. The [task instructions](AGENTS.md#before-each-task) now make that review explicit for each new or resumed task. Check current ownership, corrections and the next handoff before repeating work. In blinded evaluations the coordinator handles the review.

With the updated instructions on `cd6247f`, a fresh agent correctly identified the completed SO-101 publication work and the remaining receipt and second-Mac checks without claiming duplicate work. Local Markdown links passed. This checks one handoff. Future agents are responsible for following the instructions.

### 2026-12-22 · Codex · README standards for agents

Northstar’s [README](README.md) takes priority over personal skills and agent defaults. Agents use [Where work belongs](README.md#where-work-belongs) before planning edits or delegating, then check the staged changes against the same standards. The README remains the single source for the directory map.

In a read-only check with the updated instructions on `21cbc8c`, a second agent correctly split a proposed feature across five existing directories and kept the direct-to-main workflow despite a conflicting template. All seven listed directories exist and local links resolve. Each agent applies the guidance on its next task.

### 2026-12-22 · Codex · SO-101 safety rehearsal claim

Verified the study, tests and results at `466469f66bf839b09abe6ad8db9843ca51994f17`. In bae3, rehearse one unloaded joint per request using an independent watchdog and delayed simulated encoders. Score true link motion separately because the robustness study found large errors hidden by play. Leave the training worktree, practice session, profile and model unchanged.

### 2026-12-22 · Codex · SO-101 policy and plant

The supervisor starts locked, validates six-joint packets and accepts a single relative request. The private powered plant reuses the study's hinges and continues falling after simulated power loss. Seven policy and four plant tests passed. Integrated transport, independent scoring and stalled input remain to test. Continuing on the agreed rehearsal branch because it depends on the separate study history. The new main-branch default does not move that history onto main.

### 2026-12-22 · Codex · SO-101 integrated rehearsal

All 18 focused tests passed, including a real client stalled mid-line. The first scripted comparison completed all 30 reversals by encoder feedback but only 12 passed on actual links. Both power cuts reached the table. An isolated Astra pilot separately chose +1.5°, a measured return of −1.494140625° and stop in a fresh baseline session. Both legs met the plant criteria. No device access. Next owner Codex for final verification, the reproduction guide and limitations.

### 2026-12-22 · Codex · SO-101 startup and idle checks

Additional probes at `0a10f88` found that a single wrong identity during warmup could be cleared by the startup grant, and that a joint drifting at 3.52°/s could leave the controller ready. Both reproduced before the fixes. Startup approval now applies only to a still-locked controller. Idle drift latches, and a 100 ms speed check catches drift obscured by count rounding. Added continuous recording of contact, range and warning events between trials. All 21 focused tests passed. Two full scripted reports matched byte for byte with the original pass criteria. Broad regression and handoff remain with Codex.

### 2026-12-22 · Codex · SO-101 safety rehearsal results

The [headless rehearsal and transcript](sim/so101/safety/README.md) separate model decisions, controller outcomes and MuJoCo link motion. On `0a10f88` and `037f4af`, Astra 6.3 chose +1.5° and −1.5° wrist steps respectively, returned from the measured position and stopped. All four unloaded baseline legs passed. A separate scripted step after stop was refused.

On `037f4af` with seed 101624 the scripted wrist, shoulder and elbow reversals reached measured completion in 30/30 pairs. The links passed 6/6 rigid and 6/6 variable-delay pairs but 0/6 each with backlash, flex or both plus delay. Worst hidden error was 0.7542°. All 12 interruptions latched by their deadlines, with zero unauthorized starts or automatic restarts. Powered braking limited travel to 0.2975°. Both power cuts caused contact 678 ms after loss, with 24.29° excursion and a 223.92 mm drop. These simulated outcomes cannot establish physical stop times.

All 78 simulation tests, nine practice motions, eight standalone Canopy programs and the coupled X6 check with three scouts passed on this study-based branch. The original practice files, saved profile and upstream model match `466469f`. Raw traces stayed local. No hardware, cameras, training inputs, reserved cases or BoM changes. Physical stopping under load and the unexplained speed readings remained unresolved. Codex can continue with the simulated backlash-history study.

### 2026-12-22 · Codex · Rehearsal integration on the safety branch

Brought `857ff3f` from main into the rehearsal branch after [the practice merge](https://github.com/lbakshi/northstar/pull/1). Kept all shared ledger entries and linked the earlier README standards plan from the rehearsal plan. The training, practice, profile, adapter and model files match main. The practice demo and scripted report reproduced byte for byte with main’s practice observer changes. All 78 tests from the study and rehearsal branch passed again. The separate training and reserved evaluation were excluded from this integration check.

### 2026-12-22 · Codex · Preparing supervised SO-101 movement

Fast-forwarded main to the completed rehearsal at `a19647a` at Joshua’s request. The offline reference matched and a simulated observation returned six joints. Building a separate supervised end-joint adapter on main. The two drops and simulated table strikes rule out relying on torque for support. No port, webcam or bench access. Stopping and the speed readings still needed physical verification.

### 2026-12-22 · Codex · End-joint requests and simulated packets

Added single, relative requests in the saved encoder frame and a deterministic STS packet bus. Motion lessons share the paired publisher and keep private trace data local. All 47 hardware tests passed offline, including the six addressed reads, lagged movement, refusal cases and local paired publication checks. The pinned pyserial 3.5 import passed. No device or real lesson publication. Next owner Codex for the feedback loop and live entry point.

### 2026-12-22 · Codex · Supervised SO-101 controller

The new [supervised adapter](adapters/hardware/so101_motion.py) accepts one bounded Astra goal, rechecks the original six-servo state after operator confirmation, verifies settings before enabling the unloaded end joint and observes the joint again after requesting release. None of IDs 1–4 can be written. A stored gap over two counts on any ID blocks the trial. If communication fails, the target may remain powered. A host stop cannot replace mechanical support and an independent cutoff.

All 67 hardware tests passed offline. A 144-case synthetic matrix varied joint, signed angle, action, delay and deadband. Injected missing and malformed acknowledgements exposed a bus model that rejected an attempted disable with unread input. The model now accepts that packet and keeps the stale data so the host reports release unconfirmed. The controller checks a 10 ms reply deadline across fragments and records excursion from interruption through release. Tests on a temporary file-only Git remote verified the stop, return, cancellation, failed-open and pending-publication paths. No hardware or camera access, real lessons or profile changes. Next owner Codex for regression and operator handoff.

### 2026-12-22 · Codex · Astra pilot on the new packet path

On `3255a53`, a separate Astra 6.3 pilot chose a simulated −1.4° gripper interruption and observed one count of post-interruption travel. To reach a −15-count goal, Astra allowed for a one-count shortfall and chose a −1.45° position with return. The independent second simulation measured 2047 → 2032 → 2046. Reproduced both outcomes in Joshua’s clean main checkout using the isolated pyserial 3.5 environment. These numbers are synthetic. No port was listed or opened.

The full 102-test simulation suite passed. Practice and the safety rehearsal matched the prior reports byte for byte. Rebuilt and passed the coupled Canopy check with one carrier and three scouts. Codex is using the remaining offline work to check how a future visual observation could guide simulated wrist corrections. No camera or physical command path from pixels.

### 2026-12-22 · Codex · SO-101 operator handoff and projected alignment

On top of `6c670d8`, the [synthetic alignment exercise](sim/so101/box_alignment.py) reduced a projected 3.1° wrist error to 1.254° and then 0.112°. Both directions reached the 0.25° image tolerance with simulated deadbands of zero, one and two counts. A reversed mapping, stalled motor or repeated frame prevented a second step. An early projection error compared coordinates from the jaw midpoint to bounds from the first tip. The corrected calculation uses the first tip for both. No camera was used. This test cannot establish a physical mapping, grasp or lift.

All 109 simulation tests and 67 offline hardware tests passed. On a separate wall-clock run with synthetic packets, SIGINT at goal packet four prevented a fifth and the selected joint reported torque off. A second run completed both legs. Logs stayed local. No physical validation, firmware or BoM changes. The software tests did not measure physical stop travel or speed.

### 2026-12-22 · Codex · Who chooses the next movement

Joshua wants Astra to figure out how to accomplish a goal from live camera and joint feedback. The controller may translate a requested change into servo updates, enforce limits and stop independently. Astra owns the approach, corrections and decision to finish. Session lessons preserve evidence and mistakes without turning past actions into recipes.

At `3255a53` Astra chose the simulated gripper offset. The adapter executed the requested return automatically. At `4563885` a script chose the synthetic wrist corrections. Five focused request and alignment tests passed offline. None of these results demonstrate live physical piloting.

**Proposed next check** — move a simulated box between observations without telling Astra how it moved. Keep the goal unchanged and give Astra only the new observations and ordinary joint controls. Compare her next request with the unchanged scene and measure whether it reduces the error. Record who chose each action and any intervention. Existing bench checks and operator approval still apply.

## Canopy flight benchmarking

Computer Use judges from visible feeds. Unreal records elapsed time and approximate proximity, impact and tilt risk separately. Proposed major thresholds are 1 m/s closing speed at predicted contact or tilt beyond 60 degrees. Build, six native checks, three Python comparison tests, a 5.003 s timeout and a four-scout negative visual control passed. The untouched strand was correctly marked failed. No prompt comparison or hardware safety claim yet. Next owner should alternate fresh sessions and compare equal weather and time budgets.

## First paired Canopy pilot trials

Two isolated subagents, one per run, each with the same controls and four scout cameras. Mixed, 800×500, 180 wall seconds including visual review, runtime e86638db92. Both timed out before the verdict command landed. Separate Computer Use inspection saw no wrap. Both scored 180 s cost, 0 estimated contacts, 0 near seconds and 0 major flags. No completion times or winner.

- Survey 6fd4b636a7, trial 1ed81bc7ca1a41488eec4ed7ca7438e2. White bulb between open jaws at ground level. Whoosh 02 selected at inspection, so grip input may have targeted a scout.
- Slack e163447e16, trial 6c23d6224fe7415795ca1b95c75ab9e2. Approached blue bulb. Final flight view showed strand on ground by bucket, empty wrist and bare fir in scout view.

Next compare pickup and sustained lift separately. Give both pilots the same explicit instruction to check the selected vehicle before keyboard commands. One run per prompt cannot establish comparative performance.

## Canopy visual milestone rerun

Reversed order with fresh isolated pilots, one each, Mixed, 800×500, four scouts, 180 seconds, runtime 89a3b465dd, solo-focus-v2. Both received the same Astra selection check and three-second lift instruction. Computer Use inspected the camera grid and the coordinator reviewed timestamped flight and wrist samples. Seconds below are first visual confirmations including agent and tool latency.

| Prompt and trial | Approach | Grasp | Sustained lift | Transport, supported release, wrap |
| --- | --- | --- | --- | --- |
| Slack d54327c641cc4dad9e55e63489b9b33d | 44.0 | 135.4 | 138.5 | None confirmed |
| Survey 7f95cd25a39549de8328fc51459e9e7a | 44.8 | 103.4 | 105.5 | None confirmed |

Both retained a bulb at timeout with zero estimated contacts, major flags or near seconds. Neither confirmed clearance to proceed. The 33 s difference is descriptive only. Next isolate transport with explicit scout guidance. Unreal build and four Python benchmark tests passed. Frames and reviews stay local under Saved/trials.

## Pi USB observer

Mac identified the Raspberry Pi USB Gadget on en15, but SSH timed out and the interface later reported inactive. USB inventory fixtures passed locally. Check.command install starts an unprivileged 15-minute watcher now and at each boot through a dedicated cron entry. Physical installation and board verification pending. No serial port opens, motion or torque commands.

## Pi microSD cable check

Staged SSH enable marker and one-time installer on Pi bootfs. Original cmdline backed up. Verified bytes after read-only remount and ejected. Local shell restoration and simulated USB insert/remove checks passed. First boot should restore the normal command line and reboot once. Check northstar-setup.log and northstar-usb.log on bootfs. The pi user observer runs for 15 minutes each boot. Installation, real cable, serial permissions and servo communication still unverified. No actuation.

## Pi travel link

The returned card confirmed SSH enablement and USB observer startup. Only 08bb:2902 was logged, with no serial tty or WLAN IPv4 in the recorded samples. No Waveshare connection established. Staged a US 2.4 GHz WPA2 direct hotspot with 10.77.194.1, a link-local fallback and optional saved-network mode. Retained USB networking and paired SSH keys. Bootfs read-back, local key match, ShellCheck and four mock tests passed. Card ejected. Actual boot, radio, DHCP and SSH remain to be verified. No credentials or logs in Git. Carry the private passphrase separately and update the country setting when traveling.

### SO-101 Pi cold start · Codex, main

Matching adapter and calibration on the Pi. Six stationary servos with torque off, positions inside limits and all goals zero. Ordinary motion remains blocked. Added a separate Pi interruption test treating the measured-position command as possible actuation. No command to IDs 1–5 except reads. Private traces stay on the Pi.

74 offline tests passed. Pi read-only run passed 72 checks with 12.62 ms peak sample interval. Initial gripper position 1376, proposed endpoint 1393. Terminal challenge expired without approval, zero writes. Actual activation behavior, speed feedback, stopping and release remain unverified.

### Pi gripper interruption · Codex, main

The operator approved the first powered Pi trial. The current-position goal at 1376 energized ID 6. The first increment to 1377 was followed by a 31 → 45 → 32 °C reading sequence in about 20 ms. Controller stopped and verified torque off. Position stayed at 1376. No measured travel or successful interruption. Follow-up reads confirmed all six off, and 500 idle samples per joint showed 31–32 °C on the gripper. Similar anomalies were previously observed at rest. Cause unresolved. Private timestamps and readings saved on the Pi.

Replaced Pi random-code entry with a single attended g keypress after fresh readings. A residual gripper goal must pass ordinary limits and tracking tolerance. Retained all temperature, speed and release checks. 78 offline tests passed including transient temperature shutdown. Revised Pi build passed 72 live read-only checks. No powered retry was performed.

### Pi gripper tracking stop and bounded travel · Codex, main

The second attended physical trial advanced from 1376 to 1378 counts with a last goal of 1383. Temperature stayed at 31–32 °C. The ramp stopped on tracking and the first release sample showed torque off, but the five-count gap ended verification early. Later physical checks found all six off. This does not establish the required stopping interval.

The Pi now separates release tracking faults from sustained torque-off feedback. The new signed gripper sweep uses one approval per bounded sweep, up to 12 encoder degrees subject to calibration margins and reviewed stop evidence. Three pure validation tests passed. The actual Pi rejected admission for the stale goal and lacks a verified stop. Replayed the recorded release reading through validation. No simulation or new motor writes. No physical sweep qualified.

### Pi camera and encoder alignment · Codex, main

Three targeted checks passed. Two real camera captures each bracketed by 36 reads. Gripper 1378 measured, 1383 goal, five counts stale. All torque off. Planning state refreshes from measurements only. No motor writes, calibration changes, simulated trials or physical fault resets. The OV5647 feed did not show the jaws or workspace. Camera alignment and stop travel remained unverified. Autonomous actuation remains unverified.

### Duck pickup · tracking review

Read-only check of the original Pi adapter confirmed the duck remains on the table, jaws near it, torque off, ID 6 at 1378 with goal 1383. The goal gap still prevents admission. No motor writes or simulated movement. Nine targeted checks passed. Evaluating the proposed next one-count increment against 31 real outward samples identified five pauses. This does not establish that waiting up to 100 ms will resolve the residual gap on hardware. No change to power limits, tracking tolerance or wall timeout. Next owner is the bench operator with Codex for controlled recovery and independent stop verification. No lift path is qualified.

<a id="pi-sync-results"></a>

### Pi target recovery · Codex, main

After the pacing change f99840a, the operator confirmed gripper-only synchronization from 1383 to measured 1378. No measured travel, release verified, then 72 checks passed. An attended stop trial advanced six counts to 1384. Goal 1387, no additional encoder excursion, peak raw speed 50, peak raw current 2, temperature 31–33 °C. Final gap three counts exceeds tolerance by one. No sustained tracking pass. Torque verified off over the release window. Another attended sync from 1387 to 1384 also verified release. Fresh inspection confirmed the match. Twelve targeted checks passed. The recovery path is operator-triggered because the goal write energizes the gripper. No shoulder, elbow or wrist writes, no grasp, no pickup. See [Pi bench findings](docs/SO101-Practice-Playbook.md#pi-attended-synchronization-and-interrupted-step).

<a id="duck-feedback-review"></a>

### Duck pickup · residual speed review

Measured raw speed 50 before the final two gripper target updates. Added a pause during nonzero speed or motion before the next increment, with a 100 ms stop deadline. Fourteen targeted unit tests passed, as did 72 physical read-only checks. No powered validation of this change. Current camera projection overlaps a jaw tip and the target, with the rooster adjacent. Resolve clearance before an unloaded trial. No verified lift controller.

### Duck bench interrupted jaw trial on 8af3f64

The Pi recorded a restrained ID 6 stop from 1384 to 1390 counts with goal 1392. No further encoder travel was observed after interruption. Release confirmation completed 229 ms after the request. A later passive observation still showed 1390 with all five other goals unset. The camera projects a thin line across the duck at head height and a finger near the table. Depth and contact remain unresolved. No lift attempted. Codex owns independent clearance and load-bearing validation.

### Duck bench load-axis feedback

Read-only feedback on the Pi collected 40 sweeps of six joints. Peak elbow and shoulder gaps were 7.44 and 7.42 ms with zero encoder drift. Nearest calibrated limits were 49 and 177 counts away. Subtracting historical release travel magnitudes gives −374 and +40 counts. These are screening comparisons only, not bounds on a future stop. Five observation and feedback tests passed. No powered test, hardware synchronization or calibration writes. The elbow had little margin to the saved limit in this observation.

### Arducam V3 integration · Codex, main

Published the V3 source, print, upstream attribution and Canopy profile together. Retired V1 and V2 prints and the V2 checker stay local. V3 geometry and launcher syntax checks passed. Unreal was not rebuilt during publication. Physical fit and cable travel remain unverified.

### Vector desktop pilot · Codex, main

Astra chose individual turns and drives through the [offline session](sim/vector/README.md).
First turn left 2.52° error. A second turn and three drives reached 100 mm
from 204.44 mm with −0.01° bearing at stop. Both Vector unit tests passed.
Synthetic marker and assumed motion losses only. No SDK connection or
physical trial. Pairing, live perception and independent stopping remain open.

### 2026-12-23 · SO-101 stationary startup · Codex, main

On the synthetic bus, six inactive goals of zero had stopped the Mac reader at ID 1. The stationary reader now preserves these as unset when torque and goal time are zero, position is unchanged and all ordinary stationary checks pass. Observation, comparison and lesson tests cover mixed states, timing, faults and drift. A complete observation still grants no motion. No hardware accessed. Codex is verifying gripper tracking separately.

### 2026-12-23 · Gripper tracking and simulation · Codex, main

With the stationary fix at `dd201a4`, the synthetic Mac reader completed 18 addressed reads and the Pi preflight completed 72 with no writes. Ordinary enable stayed blocked on unset goals. The Mac and Pi now share a 100 ms gripper wait for motion to cease and for progress when lag exceeds two counts. An earlier synthetic pause that only cleared after a five-count backlog now stops at three counts without issuing another target. A separate timed injection after two counts of travel recovered at 30 and 60 ms. At 90 ms it failed to verify rest in time, and at 200 ms it saw no progress before timeout. Both failed trials stopped advancing and verified torque off in simulation.

The old signed four-degree simulated sweep could reverse by one or two counts at each segment boundary. Both signs now advance monotonically for zero, one and two counts of simulated deadband. A confirmed release cannot turn a tracking failure into a successful movement. A lost release acknowledgement retains the first fault and reports unconfirmed torque release.

No hardware access or change to the physical write allowlist. The tests did not measure stopping on physical joints. See the [playbook](docs/SO101-Practice-Playbook.md#offline-startup-and-tracking-checks) and [controller limits](adapters/hardware/so101_control.py).

Verified the code in `1e189022b08488c212bec67445c22e56030d5209` with 111 offline hardware tests and 111 simulation tests. The nine headless practice exercises all reached their targets without contact. The separate MuJoCo 3.4.0 safety rehearsal rejected all five invalid startups and had no unauthorized restart across 12 interruptions. Encoder checks passed all 30 out-and-back pairs, but only 12 passed independent link checks. Backlash, flex and combined cases accounted for the 18 misses. Power loss and loss of hold both caused table contact. This check included no powered retry, deployment to the Pi or lift qualification.

### SO-101 joint accuracy handoff

2026-12-23 · Codex, main at `8ae8827`. The startup and gripper fixes are on main. Rechecked the saved [simulation report](sim/so101/safety/README.md#scripted-comparisons) for Lakshya. All 30 out-and-back pairs passed encoder checks. Rigid and variable-delay runs passed all 12 independent link checks. All six pairs missed in each of three models, with peak errors of 0.5290° for backlash, 0.2547° for flex and 0.7542° for both together.

The scorer checks all six joints against the motor targets. The model allows play and flex between the encoders and the shoulder and elbow links. A wrist trial can therefore fail because a joint meant to hold still is off target. These results do not diagnose the physical arm or its supply.

Next, Codex will separate moving and held joint errors and compare corrections against the same intended link targets and 0.25° limit. Simulation only. No correction has been validated yet.

### 2026-12-23 · SO-101 joint accuracy results · Codex, main

The [paired simulation](sim/so101/safety/README.md#joint-accuracy-experiment) reproduced all 30 original reversals. The elbow missed in 18 pairs, the shoulder in 13 and the wrist in none. Only held joints missed in seven pairs, only the moving joint in two and both in nine. No contacts, range violations or numerical warnings occurred in the comparison.

Two extra supervised steps used a rigid gravity estimate, a fixed compliance assumption and one of two assumed amounts of play. We tried both settings on every model and scored both legs against the original targets. With the matching gap, worst error on the 18 missed pairs fell from 0.7542° to 0.1382° against the same 0.25° limit. Reversing the starting side and changing the timing seed produced the same pass counts and a worst matched error of 0.1389° on those pairs.

Assuming no gap passed 18/30 overall. Assuming a 0.5° half-gap passed 12/30 and broke all 12 original successes. The rigid and backlash models can give identical startup counts at fixed delay. No automatic selector or physical calibration follows from this experiment. Codex can test whether motion history helps when gravity changes direction in simulation. Interactive control, the physical adapter and the Pi remain unchanged.

Verified `336acd46a66ba11b1642e3d6faf28472d5d0dd2f` with 30 targeted safety tests and all 120 simulation tests. The original rehearsal remained byte-identical to the saved baseline, including both table strikes after power loss. The new comparison reproduced the original 30 pairs with the same targets, completion times and scores. Reports stayed local.

### SO-101 startup lock

2026-12-23 · Codex, main at `99d1568` · Handoff to Lakshya

**Basic movement is the priority.** On the [ordinary Mac controller](adapters/hardware/so101_control.py), one unset goal, even on an idle motor, can stop the whole request before any write. Look for `<joint> goal unset. Ordinary torque enable blocked` in `issues` with reason `preflight` and release `untouched`. This check runs on every new request. Waiting cannot clear it. A failed request never resumes.

**What we know.** The Pi cold start previously found six motors responding with torque off and goals of zero. The [stationary reader](adapters/hardware/README.md#stationary-observations) can report stable inactive zeros in `review.unset_goals`. It does not initialize the servos. Ordinary motion still requires valid in-range targets within two counts of the measured positions on all six, along with the other safety checks. The former Pi gripper trial does not unlock the Mac.

**Lakshya’s next check.** Compare the existing command, checkout revision and first error with that signature. A USB failure, missing servo reply or different controller needs separate diagnosis. We have not confirmed the cause of the current Mac failure. Keep raw captures local. Two [offline tests](tests/hardware/test_so101_control.py) passed on the revision above. They reproduce 18 addressed reads with six unset goals and a blocked ordinary request with zero writes.

**On the connected Mac, use existing files first.** The [offline startup check](adapters/hardware/README.md#check-a-previous-mac-startup-offline) reads only the chosen local capture. Run `python3.11 -B -m adapters.hardware.so101_startup_check "path/to/capture.json"` with the actual capture path. Look for `confirmed_unset_rejection` and `blocking_joint`. Seven offline tests cover both confirmation and contrary evidence. No Mac capture has been supplied for this attempt.

**Manual review.** No second serial client is needed. In the checkout used for that attempt, find its timestamp under `adapters/hardware/Saved/observations/`. Inspect `motion-*/capture.json` locally for `captured_utc`, `action`, `reason`, `issues` and `release`. For a stationary observation, look in its adjacent `pose.json` for `review.unset_goals`. A stationary zero alone does not prove a motion rejection. A missing capture is inconclusive. A missing restrained stop test can block the command before the port opens. Share only the revision, command type and first error with identifying details removed.

These commands run from the repository root without opening the port. The test uses synthetic replies even if the board is connected.

```sh
git rev-parse --short HEAD
find adapters/hardware/Saved/observations -type f -name capture.json
python3.11 -B -m unittest discover -s tests/hardware -p test_so101_control.py -k cold_observation -k unset_goals -v
```

**Design constraint.** A goal write energized the gripper on the Pi. Never clear the lock by seeding all six goals, replaying an old pose or enabling against zero. Verify fresh feedback, authorization, stopping and release for the actual setup. This handoff changes no controller behavior.

![](docs/images/ledger.png)

### SO-101 Mac startup handoff result · Codex on main

Reviewed the existing local evidence at 6269512 without opening the port. The only saved Mac capture was a partial stationary observation. Its first issue was `shoulder_pan: goal_counts outside saved limits`. The original checkout revision is unknown. The saved row fails strict validation with that same error and passes the current inactive-zero check. The new startup checker correctly reports `incomplete_capture`. No motion capture confirms a preflight rejection. All 24 startup-check and control tests passed offline.

Separate Mac diagnostics at 99d1568 returned no complete packets in 72 addressed reads and no bytes on six direct pings. Those failures precede goal validation. Next owner is the bench operator for external power and data-path isolation, then Codex for a fresh stationary capture once replies return. No calibration or goal writes.

### 2026-12-23 · Mac measured gripper startup · Codex, main

Lakshya’s update at `1828aa8` takes priority for the current bench diagnosis. The [offline checker](adapters/hardware/README.md#check-a-previous-mac-startup-offline) cannot establish a motion rejection from a partial stationary read. Silence precedes goal checks. Injecting either silence or a partial packet at each of the six IDs stopped all 12 simulated attempts before the approval prompt, with no register writes.

The [measured startup option](adapters/hardware/so101_motion.py) shares the Pi gripper engagement procedure. The default lock remains. One attended gripper stop test can start from inactive targets without enabling against zero or writing the other five motors. A follow-up needs a new operator decision, a recent matching measured stop, unchanged pose and settings, and verified release. The stop cannot qualify ordinary movement or another joint.

On a synthetic cold start the ordinary request stopped before any write. The new path reached the challenge in 36 ms, commanded the measured gripper position at 114 ms with immediate simulated consent, moved six encoder counts during interruption and verified release. The first travel increment took one extra six-motor sweep over a warm start. Lost feedback, drift, stale goals and changed stop records blocked further progress. No arm access, calibration, hardware deployment, actual Mac timing or physical qualification.

Verified `06239bec7f60cc5a22aeed5c6e150155046a8e48` with 130 offline hardware tests, including 12 measured Mac startup tests, seven saved-capture checks and 14 Pi gripper tests. The headless measured-start demo confirmed the simulated interruption and torque release. No live test or diagnosis of the electrical cause.

### 2026-12-23 · SO-101 six-motor diagnostic · Codex on main

Lakshya can follow the [Mac handoff](docs/SO101-Mac-Handoff.md#moving-between-macs) and [diagnostic guide](adapters/hardware/README.md#check-all-six-connected-motors) on the Mac connected to the original follower. The previous six silent pings provided no motor voltages. The new `diagnose` command tries one addressed READ per ID, records missing and rejected replies separately and retains subsequent valid samples. It never writes registers, publishes readings, constructs a pose or changes the startup lock. Ordinary observation, training and movement checks still stop on errors.

The [synthetic tests](tests/hardware/test_so101_diagnose.py) cover all 64 combinations of responding and silent IDs, packet integrity and lateness, interrupted scans, consent and private reports. All 142 hardware tests passed offline, including 12 diagnostic tests. No real port opened. No electrical cause established.

### SO-101 Pi bus recovery

2026-12-24 UTC · Codex · Follower on the replacement Waveshare originally supplied with the leader. This updates the [isolation tree](#so-101-bus-isolation) for the Pi only. Preserve the separate Mac socket results.

Both adapters reported USB 1a86:55d3, bcdDevice 4.45 and CDC ACM. The replacement initially also accepted USB requests with no replies. The operator reported reconnecting 12 V immediately before recovery. No firmware, EEPROM, calibration or target changes. Power contact, startup state and wiring remain hypotheses. This sequence does not establish either board as faulty.

The Pi ran 500 addressed sweeps at 1 Mbps with the replacement board. All 3,000 register reads succeeded in 15.85 s. Median read time 1.083 ms, p99 1.236 ms, maximum 2.303 ms. Separate USB trace showed six successful eight-byte OUT and six 77-byte IN completions using the same requests as before. ID 1 returned the prefix `FF FF 01 49 00 03 0A 00 09 03 01 00`. Model 777, firmware 3.10 and saved configuration matched on every axis. All positions stable within this run, torque off, no reported faults, all goals zero. No physical motion test. Wrist camera not enumerated at the check. Operator owns camera work.

| Joint | Counts | V | °C |
| --- | ---: | ---: | ---: |
| Shoulder pan | 2118 | 12.7–12.8 | 22–23 |
| Shoulder lift | 873 | 12.7–12.8 | 23–25 |
| Elbow | 2338 | 12.7–12.8 | 22–23 |
| Wrist flex | 2747 | 12.7–12.8 | 22–24 |
| Wrist roll | 2448 | 12.5–12.8 | 23–29 |
| Gripper | 1962 | 11.7–12.7 | 23–36 |

Gripper temperature reported 23 → 36 → 23 °C within 13.3 ms. A separate voltage sample showed 12.7 → 11.7 → 12.7 V within 114.2 ms. Transients warrant investigation. No independent rail measurement. Shoulder lift was 25 counts below calibrated minimum 898 throughout. Do not replay this pose or seed all six goals. Prior measured-goal writes energized the gripper. Next step is passive shoulder and startup review before any powered trial.

### SO-101 bus isolation

2026-12-23 · Codex · Mac and Pi handoff

**Known working configuration.** Both hosts previously received valid feedback. The Pi cold start passed 72 checks with six stationary servos, torque off and goals zero. A separate Mac capture decoded ID 1, model 777, firmware 3.10, position 2102, supply 12.8 V, fault 0 and EEPROM lock 1. The old stationary validator rejected its zero goal after decoding. No saved motion capture proves a startup rejection. Missing bytes occur before goal validation.

**Historical READ packets.** Reconstructed from the [working revision](https://github.com/lbakshi/northstar/blob/8af3f64/adapters/hardware/so101_read.py) and checked against the reader at 0160537. These are host request bytes, not a logic analyzer capture. USB mode B, 1,000,000 baud, 8N1, no flow control, DTR and RTS requested low, exclusive access. Read/write timeouts were 200 ms on Mac and 10 ms on Pi. Each row is one binary request, sent individually with no text encoding or line ending.

```text
ID 1   FF FF 01 04 02 00 47 B1
ID 2   FF FF 02 04 02 00 47 B0
ID 3   FF FF 03 04 02 00 47 AF
ID 4   FF FF 04 04 02 00 47 AE
ID 5   FF FF 05 04 02 00 47 AD
ID 6   FF FF 06 04 02 00 47 AC
```

Opcode 02 reads 0x47 bytes starting at 0x00 (registers 0–70). Expected success is 77 bytes, `FF FF ID 49 00`, 71 data bytes and one checksum. The low byte of the sum from ID through checksum is FF. For comparison, ID 1 PING `FF FF 01 02 01 FB` expects `FF FF 01 02 00 FC` if healthy. This PING is a [protocol example](https://files.seeedstudio.com/wiki/robotics/Actuator/feetech/Communication_Protocol_Manual.pdf), not evidence of a successful historical ping.

**Current evidence.** Both hosts later saw silence. The Mac accepted eight ID 1 READ bytes and returned zero in 200 ms at 1 Mbps and separately at 19,200 baud. The Pi tested 1M, 500k, 250k, 128k, 115200, 76800, 57600 and 38400 bps for IDs 1–6, plus all four DTR/RTS combinations at 1 Mbps. Base alone was silent. USB enumeration and host submissions do not establish the waveform on DATA. The operator saw the red LED with either USB alone or DC alone. The [schematic](https://files.waveshare.com/wiki/Bus-Servo-Adapter-%28A%29/Bus%20Servo%20Adapter%20%28A%29-Sch.pdf) places LED1 on 3V3 and R5 (10 kΩ) from DATA to 3V3. The LED cannot establish servo voltage under load. Historical USB-only DATA-to-GND near 0.03 V with the chain removed is suspicious if reproducible at idle. No component failure confirmed.

**Decision tree.** Use the [private six-ID diagnostic](adapters/hardware/README.md#check-all-six-connected-motors) under the bench restart checks. Keep links supported. Remove USB and motor power before changing wiring. Change one variable at a time. No broadcast reset, goal seeding or torque commands during isolation.

| Test | Yes | No |
| --- | --- | --- |
| 1. Correct USB device enumerates? | 2 | Check host port, USB cable and bridge |
| 2. Host accepts eight bytes? | 3 | Check exclusive access, driver and permissions |
| 3. Any RX bytes? | 4 | 6 |
| 4. Correct ID, length and checksum? | 5 | Check framing, baud, echoes and duplicate IDs |
| 5. All six stable and fault-free with chain connected? | Review calibrated positions and unset or stale targets separately | Identify missing segment or reported servo fault |
| 6. LED on with DC alone? | 7 | Check supply, connector and regulator |
| 7. Base alone replies? | Rebuild downstream one link at a time | 8 |
| 8. Different isolated servo replies on same lead? | Suspect base or its connector | 9 |
| 9. Same second servo replies with known-good lead? | Suspect original lead or contacts | 10 |
| 10. Known-good compatible adapter restores replies? | Suspect original adapter or jumper contacts | Verify supply under load and test servo independently |

**Next discriminator is 8.** If instrumented, check for idle high on DATA, then a valid request burst (80 µs for READ, 60 µs for PING at 1 Mbps) and a distinct reply. A persistent low with chain removed points toward board-side loading or drive. A low only with the chain attached implicates downstream loading. TX activity at the bridge but absent on DATA points to jumpers or transmit circuitry. A clean request without reply leaves power, addressing, turnaround or servo faults open. A reply visible on DATA but absent at the host points toward the receive buffer, jumpers, USB bridge or driver.

### Pi delayed gripper feedback

2026-12-24 UTC · Codex · Older Pi controller on replacement adapter advanced the target to 1521 while the jaw reported 1516. The next change to 1518 in 11.86 ms exceeded the elapsed-time check. Release unconfirmed during the trial, later verified stationary with all torque flags off. No successful stop demonstrated. Delayed reporting versus real motion is unresolved.

Based on a9b69c3, tightened proposed gripper lead to three counts and require the current gap to return to two or less before resuming. Existing 100 ms wait, speed, elapsed-time and release checks remain. 144 hardware tests passed offline. Staged separately on Pi with matching controller checksum. Normal passive preflight blocked at 1518 vs 1521. Read-only sync inspection passed at 29 °C and zero speed. No powered retry was performed. The next step requires a supervised synchronization and fresh stop test before claiming physical improvement.

### Replacement board baseline

Codex · Main · For current bus diagnosis, disregard pre-swap articulation errors as evidence of a present communications fault. The original Waveshare setup failed to return servo replies. Communication recovered on the replacement after reconnecting 12 V, with [3,000 successful reads](#so-101-pi-bus-recovery). The boards have yet to be compared under matched power and wiring. The cause remains unknown.

The [interrupted gripper trial](#pi-delayed-gripper-feedback) occurred on the replacement. The latest Pi record reviewed (03:53:07 UTC on 2026-12-24) was a read-only sync inspection. It did not verify release under power. Synchronization and a new stop test remained outstanding.

### Persistent gripper adapter

Codex · Main · Added an opt-in Pi session for successive unloaded jaw commands. The return reference is the measured engagement position. Ordinary task completion or cancellation returns there under feedback and retains torque. Ending releases after return. Faults and expiry attempt release without a return. Initial engineering bounds are 60 s total and 15 s idle. No action count cap. Other joints remain observation-only.

153 hardware tests passed offline on the Mac. All nine session tests passed on the Pi using the software bus, including 16 moves in one engagement, cancellation in motion, idle and total expiry, command rejection and a local socket client with a substituted camera. Staged separately with matching controller hashes. No physical actuation, concurrent real camera timing, loaded holding or successful physical stop demonstrated. Synchronization and physical stop qualification remained open.

### SO-101 Waveshare socket checks

2026-12-23 PST · Codex with Joshua · Original adapter · Mac revision [0160537](https://github.com/lbakshi/northstar/commit/0160537f061c4b7c8ca874b0d2732b74e1511415)

**Neither white socket returned a single byte.** The Mac recognized the Waveshare Bus Servo Adapter (A) and opened the confirmed USB port for each [private diagnostic](adapters/hardware/README.md#check-all-six-connected-motors). Joshua confirmed the original, independently supported follower, clear workspace, all six servos connected and external 12 V supply attached before each approved pass. Each pass sent one addressed READ per ID at 1 Mbit/s. The serial port closed after each pass. No goal, torque, calibration or other register writes. Raw reports and photos stay local.

| Full chain on the same adapter and lead | IDs attempted | Result |
| --- | --- | --- |
| Original white socket | 1–6 | All six timed out with zero bytes |
| Other white socket after moving the plug | 1–6 | All six timed out with zero bytes |

**What this narrows down.** A single damaged socket is less likely. The [two sockets share the same interface](https://docs.waveshare.com/Bus_Servo_Adapter_A/FAQ). The diagnostic issues no motion request. Neither pass returned voltage, current, temperature, position, torque or fault data. The startup lock cannot explain the silence. The board, common lead, downstream loading and supply remain possible causes.

**Wiring and power.** The photo showed white, red and black aligned with D, V and G respectively. Joshua confirmed both exposed pins on the A side, consistent with [both jumpers set to B for USB](https://docs.waveshare.com/Bus_Servo_Adapter_A/Product-Wiring-Example). PWR stayed steady with USB removed and external power connected. That establishes power to the board electronics only. Voltage at the servos under load remains unknown.

**Meter history needs clarification.** Joshua relayed Lakshya’s earlier reading of about 0.03 V at idle from D to G with the servo chain disconnected and external power attached. The [earlier handoff](#so-101-bus-isolation) describes USB power alone. Preserve both accounts until the setup is confirmed. D is the data line. The servo supply is V to G. A low idle D reading with the chain removed warrants checking the adapter, but this session had no meter or spare adapter to verify it.

**Untested isolation option for the original setup.** The [isolation tree](#so-101-bus-isolation) records that the base alone was silent. We proposed comparing the isolated gripper (ID 6) on the same lead used for the base, then on its own lead if it reaches without strain. Changing both the servo and lead at once cannot identify which made the difference. Neither comparison ran on this Mac. There is no need to dismantle a working setup to complete the historical test.

**Later Pi evidence takes precedence.** The [replacement adapter initially gave no replies either](#so-101-pi-bus-recovery). After 12 V was reconnected the Pi received all 3,000 replies. Power contact, wiring and startup conditions were not held constant. The Mac results do not establish a defective adapter or a present Pi communication failure. The [later gripper stop](#pi-delayed-gripper-feedback) remains unqualified. Follow the [replacement board handoff](#replacement-board-baseline) and [restart checks](#so-101-next-checks). Any future wiring change requires independent support and both USB and motor power removed. The Mac diagnostic requires setup, clearance, port and read attestations.

### Six-axis feedback window

Codex · Main · The Pi measured 40 passive sweeps across six joints with no within-window drift. All six had at least 276 ms of feedback and the worst sample gap was under 20 ms. Five goals were unset and the gripper goal was stale. Local planning origins only. No torque enable or goal write. The wrist view faced the planter and did not establish the base or target location.

The startup check now screens all six axes. After a nonzero speed at the first torque-off sample, the end-joint controller can collect a bounded read-only trace while retaining the release failure. Its excursion is relative to that sample, not to the command. 155 offline hardware tests passed on Mac and 18 focused tests passed on Pi. The Pi build was staged separately. Physical braking, joint directions and holding the gravity-loaded links remain unverified.

### Six-joint hold preview

Codex · Main · [Controller](adapters/hardware/README.md#six-joint-hold-controller) stages one-axis increments while checking all held joints. A requested stop freezes target progression and measures rest. Tested both signs on all six axes, stop during elbow motion, lost torque on a held axis, unexpected goals, deadline, temperature, stalled actuator and drift on a software bus. 168 offline hardware tests passed on Mac and 13 focused tests passed on Pi. The Pi's separate read-only preview obtained 240 physical readings. Five goals unset and jaw goal mismatched. No physical writes.

Operator reports soft padding underneath the arm. The free travel before contact is unknown. A padded landing does not establish a restrained stop. Software tests start from an emulated powered hold and do not demonstrate engagement or stop capability on the real links. The wrist camera has not located the duck.

### Isolated wrist feedback

Codex · Main · The wrist-camera search may need flex without powering the shoulder or elbow. The hold generator previously required torque on all six axes. Its explicit single-joint mode now produces targets only for that joint and checks the other five against the initial passive readings. An unchanged passive goal can be zero or differ from the measured position. Drift, changes to RAM settings, torque or speed on a passive axis latch a fault.

171 offline hardware tests passed on Mac and 16 focused tests passed on the Pi software bus, including wrist interruption with a stale passive gripper goal. The separate build matched the local controller checksum. The current camera still faces the planter. No motor writes or physical stop verification. Software integration still requires a measured engagement and local fault response for the selected load.

### Coordinated targets and wrist registration

Codex · Main · Supersedes single-axis-only planning. [Hold and Scene](adapters/hardware/README.md#coordinated-targets-and-live-wrist-scene) can advance signed offsets across all six joints on the same clock, freeze together and track the measured pose instead of the requested one. A session starts with no images. Repeated labels across translated views support provisional triangulation. Raw data remains local.

179 offline hardware tests passed on Mac. 24 focused tests passed in the checksum-matched Pi build. Two fresh wrist observations with matching pre/post encoder readings showed the same viewpoint. Four planter bearings were marked. No depth or duck location established. No motor commands issued. Simultaneous physical writes, loaded holding, independent stopping, visual alignment and multi-view depth remain unverified.

### Per-axis interruption evidence

Codex · Main · A stopped group could include active axes that had never moved. Hold now faults on measured travel or speed during engagement. Its stop report separates axes with recent directed encoder progress and remaining travel from the rest. It records maximum observed travel after the stop and checks feedback freshness before reporting. These observations cannot establish braking force or authorize movement.

182 offline hardware tests passed on Mac. 27 focused tests passed on the checksum-matched Pi staging build. Injected startup movement and exercised a group where only the wrist had measurable progress before interruption. No servo writes or powered tests. Physical load support, engagement and stop validation remain open.

### Measured interruption windows

Codex · Main · Added Hold.request_interruption for coordinated trial targets. Freeze the group before another increment when any requested member has measured a third of its travel. The [feedback observer](adapters/hardware/so101_stop_window.py) separates onset of sustained rest from its confirmation. A stop just after an increment must echo that outstanding target, even when the preceding measured goal differs by one count.

185 offline tests passed on Mac and 30 focused tests passed on Pi. Reprocessing saved motor telemetry produced quiet onset at 24.1 ms and confirmation at 229.1 ms for the earlier successful gripper interruption. A separate incomplete trial had no confirmed rest. Neither grants eligibility for movement. No new powered run or physical wrist evidence. The current wrist view still faces the planter.

### 2026-12-23 · Astra embodiment and control

Codex · Main · The operator replaced the previous movement instructions with [Autonomous operation](AGENTS.md#autonomous-operation). Astra discovers the available hardware, maintains a model of body and environment with uncertainty, chooses coordinated actions and verifies their effects. Missing controller capabilities are engineering work for Astra. Ask for operator input only when needed.

Removed the superseded movement guide and conflicting directions across the project. Preserved measurements, failure evidence and the distinction between planned and executed actions. All 185 offline hardware tests passed. Documentation only. No change to motor commands, physical limits, interlocks or fault handling. Next owner is Astra for controller development and verification on the intended device.

### Wrist camera projection check

Codex · Main · [Wrist scene](adapters/hardware/so101_wrist_scene.py) now projects the base origin and inner corners from the SO-101 mesh into each new view. A fresh 800 × 600 diagnostic frame bracketed by consistent six-axis reads showed a gap about 30 pixels wider than projected. Both visible corners were about 20 pixels higher. This single observation cannot isolate the cause. No calibration correction applied.

The nominal base origin was about 78° off axis. Sampling each joint independently over its saved range at five-count intervals found no single-axis view of that origin from this pose. This calculation did not check for collisions or locate the object near the base. The duck was not identified. No servo writes. All 187 offline hardware tests passed on Mac and the six focused checks passed in a separate Pi build. Next check is image alignment at different openings and viewpoints.

### Controller scope and feedback

Codex · Main · Removed general setup prescriptions from the wrist and six-axis planning guidance. The Mac flags and Pi operator prompts describe those specific interfaces. The [six-axis generator](adapters/hardware/so101_hold.py) produces targets only. The [motor writer](adapters/hardware/so101_control.py) accepts IDs 5 and 6, and the Pi interruption test selects ID 6. A fresh passive wrist observation showed the planter, five unset targets and a gripper discrepancy. No duck sighting or motor writes. Physical stop behavior under load remains unverified.

### Pi gripper controller removal

2026-12-23 · Codex · Main · The operator chose to write a replacement. Deleted the Pi gripper controller, persistent session client and five local launchers. Removed their executable modules from all 17 identified Pi builds. The [Pi adapter selector](adapters/hardware/so101_pi_read.py) keeps the camera and read-only tools independent of that controller. The Mac adapter, calibration, private captures and shared feedback logic remain intact. Earlier Pi operating instructions describe retired builds.

All 172 remaining offline hardware tests passed on Mac. Verified the retired modules were absent on the Pi. Four passive command interfaces loaded and six wrist tests passed there without opening a motor port. No physical movement requested during removal.

The operator also requested [direct implementation](AGENTS.md#make-the-requested-change) of future changes. Verify the intended effect, remove obsolete restrictions at their source and avoid asking again for permission already granted.

### Duck search · 2026-12-24 UTC

Codex on main. Paired Pi, Waveshare and six passive readings verified. The 05:37:48 and 05:39:58 wrist captures show jaws facing a planter. Full sensor coverage still excludes the likely base area. No confirmed duck. Unchanged encoder counts in ID order 2116, 1258, 2243, 2747, 1214, 1518. Private UTC timeline saved locally.

Isolated wrist-flex interruption prototype passed passive startup on Pi. 172 existing tests passed locally. Automatic approval review rejected the powered test pending specific operator approval. No motor writes or physical stop evidence. Next verify ID 4 interruption and release before planning search views. No shoulder or elbow engagement tested.

At 05:44 UTC Codex verified unchanged passive startup on the Pi with revised release checks. Require a measured interruption and continuous stationary feedback on all axes after release. Three focused tests passed including simulated speed, torque, displacement and short observation failures. No powered result. Automatic review requires direct chat confirmation for the ID 4 trial.

### ID 4 hold and passive gripper transient

2026-12-24 UTC · Codex · Main. Operator directly approved the wrist test. First setup expired before engagement. Reacquire a complete stationary window and compare all six positions and drive settings after configuration without extending the watchdog. At 05:46:08 the Pi set ID 4 to its measured 2747. ID 6 reported 31 → 37 → 31 °C across 14.4 ms. The guard halted before any increment. Verified release by 05:46:09 with unchanged positions. No moving stop or pickup demonstrated.

Automatic review rejected a powered retry after this fault. In 800 subsequent passive sweeps ID 6 also reported 31 → 38 → 37 → 31 °C at rest. Cause unknown. Preserve cutoffs. Next owner Codex needs explicit post-fault retry approval. Private traces and timelapse retained locally.

### Wrist interruption and temperature pairs

2026-12-24 UTC · Codex on main. At 05:50 ID 4 accepted 2749 but remained at 2747 until timeout. With three counts of isolated moving lead and unchanged stop tolerance, 05:51:24 interruption succeeded from 2748 to 2755. Peak post-request travel one count, quiet at 53 ms, confirmed at 256 ms. At 05:52 ID 5 reported 40 °C during engagement before any scan increment. Release verified. At 05:52:51 the camera still faced the planter. No confirmed duck. UTC timeline and frames private.

2,000 paired passive reads per ID showed spikes in both full and single-register readings, including ID 5 at 29/40 and ID 6 at 44/31 °C. Cause unresolved. Next owner Codex to isolate telemetry faults before continuing powered search. 176 hardware tests passed on the interruption change and 27 hold tests passed after adding optional scan segments. Segment execution unverified.

### Downward scan at the planter

2026-12-24 UTC · Codex main. Three-count lag stalled ID 4. Limit isolated moving lead to four counts and wait for the last step to settle before counting quiet time. At 05:56:49 immediate release during settling coasted two counts. At 05:59:47 an interruption released with three counts of coast. Ordinary scans now end at rest separately from interruption trials. At 06:00:43 the five-leg scan from 2998 released at 3087 without drift. At 06:01 a two-count sample jump during travel triggered release and further motion to 3123. Passive checks confirmed rest. The two-count stop threshold is not a bound on travel after torque loss.

The Pi used concurrent temperature changes with the scan code. Register 13 read 70 on all six. Passive spikes persisted with polling delays, which also consumed watchdog margin. Removed delays. 179 hardware tests passed before the final scan changes and 28 hold tests after. Camera shows figurines, metal arch and cable. Orange figure unconfirmed. Codex to check another angle and avoid the arch. Private UTC traces on Pi.

### Duck located in wrist view

2026-12-24 UTC · Codex main. ID 5 interruption measured one count at 06:04:34. Reverse ID 1 interruption showed movement after release. Five-count pan lead repeatedly stalled. Six-count isolated lead and one-count reductions toward the measured resting pose after 200 ms of stationary shortfall allowed repeated scans. At 06:09:17 white duck with orange bill visible left of rooster and rabbit. At 06:12:21 ID order 1234, 1258, 2243, 3175, 1343, 1518. Duck near pixel (370,477) between jaw silhouettes. No contact. Nominal body triangulation z −113 mm in provisional base frame needs independent validation. Metal stand and red drinking bird nearby. Raw traces, frames and UTC export local. 181 offline tests before final pan lead change and 29 hold tests after. Codex to verify aperture and range.

### Duck aperture and stationary engagement

2026-12-24 UTC · Codex main. Unloaded ID 6 advanced 1518 → 1616 → 1701. Approximate right inner corner moved from x 473 to 542 to 605 at 800×600 while left remained near 324. ID 5 moved to 1161. At 06:15:57 duck near (460,470), in the gap without contact. Pan-only triangulation missed the roll view by 17 pixels. Fits allowing different optical alignment gave heights differing by 30 mm even with similar image errors. No calibration changed. Reverse ID 4 stalled at 3175 with up to six counts of lead. Do not extrapolate loaded motion from these scans.

At 06:19:56 and 06:20:06 separate ID 3 then 2 holds engaged at measured rest, no commanded displacement. Stop windows had zero excursion and all torque released without drift. ID order 1234, 1258, 2243, 3175, 1161, 1701. Combined working tree passed 182 hardware tests. Concurrent thermal changes tested on Pi remain separately owned. Codex to verify controlled loaded stopping before descending. Prior torque-off drops are not bounds. Raw images and 31,671 UTC trace events retained privately.

### Combined rest engagement

2026-12-24 UTC · Codex main. At 06:21:34 the duck remained in view. All drive settings matched the low-power setup. Four stored goals were stale. At 06:22:42 six addressed writes at freshly measured positions established a simultaneous hold. All 60 powered sweeps showed unchanged positions. Maximum observed raw current 1. All six released without drift. Three focused offline tests passed including partial startup ACK loss. This stationary test has no loaded travel or grip evidence. Codex to measure stopping under continuous support.

## Whoosh 01 USB bench

Codex on main, baseline 5b3e37f. Astra read BETAFPVG473_V2 with Betaflight
2026.6.0-alpha and MSP API 1.48. Five distinct interactive observations took
19.81–19.97 ms each for battery and attitude queries. The observer stopped
cleanly. Zero detected cells despite about 0.7 V reported. Configured video
frequency 5658 MHz, no FPV receiver listed by AVFoundation. Six offline tests
passed including corrupt packets, command rejection and mocked video. No motor
or settings writes. Verify live frames and identify radio hardware next.

### Whoosh radio check

On 2643d5a plus receiver changes, two USB sessions showed serial CRSF,
16 channels and RX loss. The second verified null channel data during loss
at 36.63 and 39.88 ms per combined sample. Nine offline tests passed.
AVFoundation still lists no FPV capture hardware. No controller writes
beyond telemetry queries. Codex to verify channel changes and actual frames
once radio and capture hardware are available.

### Whoosh identity

On 2b5b53f plus profile v2, both USB samples matched AIR65 R and
BETAFPVG473_V2. Ten offline tests passed including wrong-name rejection.
The editable label is a cross-check only. CP2102 appeared over USB but
no radio joystick or FPV receiver was identified and RX loss persisted.
Operator to identify transmitter and receiver models before link tests.

### Supported approach toward the duck

2026-12-24 UTC · Codex main. At 06:27 the elbow advanced four counts for a two-count test. Progression stopped with all six powered. Returning the goal did not return the encoder. The Pi read 40 at load register 60. Easing the goal to the measured stable position brought the reading to zero. After 180 zero-load sweeps and 140 verified passive sweeps ID 3 remained at 2247. No payload. A zero register is not a force measurement or evidence that release is safe in another pose.

The empty approach now watches all six joints, stops advancing at the selected end or a stall, waits for rest and removes lead in single counts. At 06:32 ID 3 moved to 2251 then 2269. ID 2 first stalled, then moved to 1262. At 06:34 a residual 45 °C check stopped travel on ID 6 at 46 °C. Verified unloaded release after restoring the stationary goal. Integrated the concurrent temperature work with the approach. Every sample must be at least 5 and below 60 °C. The [C018 sheet](https://www.feetechrc.com/Data/feetechrc/upload/file/20240507/6385067068652648096680943.pdf) lists a −10 to 60 °C operating range. Software thresholds are engineering choices. Register 13 was 70 on all six. Hardware fault, voltage, current, speed and timing checks remain. At 06:36 ID 2 advanced to 1276 and the camera still showed the duck. 210 local hardware tests passed. Codex to verify range and contact before lifting. No loaded release verified.

### Wrist camera duck pickup

2026-12-24 UTC, Codex, bench follower, main after 43b1401. Physical controller trial. ID3 advanced 2269 to 2314. At 06:39 ID2 travel shifted ID3 by three counts. After unloaded recovery ID2 advanced in roughly 50-count steps to 1685. Isolated wrist release showed residual speed before settling at 3137. A 72-count elbow request at 06:48 overshot by three and settled two farther. Retained support. A 33 ms sample gap stopped travel. Kept the 30 ms watchdog and deferred garbage collection during movement.

The Pi session used a separate supervised loop for coordinated travel, interpolating up to five goals in one-count increments between sweeps, with fresh measured starts and stationary checks. Wrist views and fitted geometry guided descent. At 06:54 the duck filled the jaws at 1517 counts against goal 1509. Elbow duty saturated at 80/1000. Temporary RAM caps 110 then 150 enabled lift. At 06:56:28 and 06:56:38 the torso stayed fixed in the jaws as the tile line shifted from the contact view and the shadow separated. Fixed corner height from kinematics increased about 8 to 31 mm, not independently measured. Lowered onto tile, restored 80, opened and eased residual offsets. After 180 unloaded sweeps and 140 passive checks, final camera read at 06:58:40 confirmed unchanged positions 1479/1768/2704/2734/1447/1598 in ID order.

213 Mac hardware tests and 21 focused Pi tests passed for the supported approach changes. The coordinated loop was a session experiment, outside the reusable empty approach CLI. Local private evidence in adapters/hardware/Saved/duck-0549 includes photos.csv, timeline-new.csv, watch logs and loop excerpt. No pending motion. Future sessions need a fresh scene and support assessment.

### Coordinated pulse timing

2026-12-24 UTC, Codex main after 6945b4a. Pi empty arm. Approach requested pan −16 and aperture +54, measured −12 and +50. Transit requested pan −24, roll +24 and aperture +72, measured −21, +22 and +71. First to last aperture writes took 3.10 and 3.66 s. Including engagement and passive checks, 62 total counts in 7.25 s versus 114 in 7.52 s. Different trajectories, both short, both verified off. The bench changed between frames. The Pi rejected the old image during preview. A planning check used the pan miss to reduce pace. 224 Mac tests and 32 focused Pi tests passed. Six-axis scheduling and interruption tested with synthetic feedback. Loaded operation remains separate.

### Cutlery thermal stop

2026-12-24 UTC, Codex main after b42cf94. A separate supervised Pi experiment coordinated up to five joints per pulse over up to 180 counts. Nine wrist views and telemetry under local Saved/cutlery. Three apparent forks and three knives overlap. No grasp or stack verified. During approach ID3 reported 64 °C and halted progression. Later stationary readings alternated near 30 °C with spikes up to 73 °C. The cause is unresolved. No threshold change. Last observed all six powered, empty jaws, elbow position 2829 against 2840, RAM torque caps 140 shoulder and 150 elbow. Automatic review rejected both a goal adjustment and park. Obtain physical support and independent inspection before recovery. Recheck live state and scene. Do not replay these counts.

### Temperature alarm replay

2026-12-24 UTC, Codex main. Read-only per-motor reporting retains raw bench events. The current Pi session monitor classified 20 excursions as transient and none as sustained at verification. The monitor follows the existing process until exit. Three focused tests passed including the strict ten-second boundary and missing coverage. Immediate controller stops remain independent. Sensor cause and physical support remain unresolved.

All 227 hardware tests passed with the committed so101 module loaded in memory. The pre-existing local 70 °C edit produced five failures and one error and is excluded. Pi still uses 60 °C.

### Bench temperature gate

2026-12-24 UTC. Correction to [cutlery stop](#cutlery-thermal-stop) and [alarm replay](#temperature-alarm-replay). The independent monitor never changed the private bench check. The updated Pi bench script freezes progression during pending heat and uses the shared alarm rule to fault. A historical spike alone does not establish ongoing overheating. Seven temperature tests and a synthetic six-joint check on Mac and Pi passed. Matching files on disk. The live controller has no reload and still uses the original logic. Next operator to establish support before controller handoff. Verify a fresh session before motion.

### Cutlery hold recheck

2026-12-24 07:48 UTC, Codex main. Fresh wrist still shows open jaws over overlapping utensils. Pi controller still active. Two more elbow stops reported 65 °C about 35 seconds apart with intervening 34 °C readings. Elbow stationary ten counts short under load. No sustained heat established. External support cannot be verified from the wrist. Left existing hold and monitoring intact. No motion or stacking. Next bench operator to establish support for a supervised controller handoff and check the elbow sensor.

### Powered handoff

2026-12-24 UTC, Codex main. Correction to [hold recheck](#cutlery-hold-recheck). One Pi process restart without torque or goal writes preserved measured positions and targets across the observed gap. Continuous support during the gap was not measured. Elbow reported 62 °C during validation and 34 °C 12 ms later. The private bench launcher entered read-only monitoring with no command loop. No sorting. Local validator now restarts the 40-sweep qualification window on transient heat while retaining the bench alarm. Four takeover tests and seven temperature tests passed. Corrected code not deployed. Automatic review rejected further live handoff work under the one-restart limit. Next owner needs approval for another restart, monitor-specific launch checks and fresh validation.

### Cutlery tracking stop

2026-12-24 UTC, Codex main a90d67f. Authorized restart supersedes [powered handoff](#powered-handoff) approval note. Old monitor exited, its fd check failed on permissions. Verified port free and completed exclusive takeover from fresh live reads matching pre-stop positions and goals after a monitoring gap of about 25 s. No release commanded. Updated validator passed 40 stationary sweeps. Wrist view showed open jaws over overlapping handles. Six-axis request stopped after 14 increments as elbow advanced six and lag reached 18 counts. Raw load 1174 (magnitude 150), current 10–13 versus 3–5 before approach. Fresh frame and stationary telemetry show no verified grasp. Automatic review rejected further group movement due to collision or hardware risk. Hold left powered. Check obstruction and resolve resistance before continuing. No stack made.

### Whoosh USB routing

2026-12-24 UTC · Codex main after 36202a5. Follow-up to [radio check](#whoosh-radio-check).
The craft itself supplied routing data without a radio model. Serial CRSF only,
no MSP override listed or assigned, RX loss in 20/20 samples. USB observation
works. CP2102 still has no confirmed control protocol. Twelve offline tests
passed. No settings or actuator commands sent. Next identify the transmitter
interface and verify a live signal.

### C018 live limits

2026-12-24 UTC, Codex main. Operator authorized recovery after checking software limits. Read the [Feetech specification](BoM/README.md) sections 5 and 7-11 and confirmed all six servo configurations on Pi. See [limits](adapters/hardware/README.md#c018-hardware-limits). New private bench process checks each live register image. Powered takeover preserved positions and targets across sampled endpoints. No EEPROM changes, motion, drive increases or torque release. All 240 hardware tests passed after reconciling the local 70 °C edit with the 60 °C single-sample screening tests. Hard thermal stop tripped repeatedly including elbow reports of 99 and 100 °C between readings near 38 °C. Camera checks interrupted. Elbow at drive cap 150, lag 18. Actual motor temperature unknown. Obtain independent temperature and check for interference before recovery. No stacking verified.

### AIR65 R return telemetry

2026-12-24 UTC · Codex main after 5827e6b. RadioMaster reported by operator.
With zero cells detected and ARM inactive, saved a local diff all backup,
enabled TELEMETRY via the Betaflight CLI and saved. After reboot the feature
mask changed from 0x10440008 to 0x10440408. To restore the previous feature
state disable TELEMETRY and save on this board. No binding or RC changes.
Astra verified the flag and RX loss in 12/12 observations. Thirteen tests
passed. Live transmitter input and return sensor delivery remain unverified.

### C018 persistence correction

2026-12-24 UTC. Correction to [live limits](#c018-live-limits). The added 70 °C software exception preempted the shared persistence timer. Restored the shared gate in the updated bench code. Pause on a high sample, alarm after strictly more than ten seconds of continuous high readings per motor. Device fault and coverage checks stay independent. All 242 hardware tests passed. Replay of 285 logged holds after takeover found nine transient events, no sustained alarm, peak reported elbow 140 °C. Actual temperature unknown. Automatic review rejected the live restart. Existing process retains immediate software stop. Updated files on disk only. Verify elbow temperature independently and obtain restart approval. Do not restart from the old bounded script.

### C018 rolling mean

2026-12-24 UTC. Supersedes [persistence correction](#c018-persistence-correction). Operator reported cool servo and authorized restart. Ten-second time-weighted mean above 70 °C per motor now alarms in the private Pi bench. Raw high pauses travel, firmware faults remain immediate. 244 hardware tests passed. Replay of 285 logged holds peaked at 47.46 °C mean. Powered handoff matched positions and goals. Live elbow 76 to 40 °C in 7.5 ms during recovery, no sustained alarm. Two controlled reductions in elbow lead from 18 to 4 left measured positions unchanged. Elbow load magnitude dropped 150 to 40, current raw 10–12 to 1–2, mean 39.9 °C. Still powered. Raw spike cause unresolved. Open jaws, no stack verified. Check physical clearance before another approach.

### Ranger Nano discovery

2026-12-24 UTC · Codex after 1035baf. Operator identified Ranger Nano.
Read ESP32 application version 3.3.1 (e051b8) via CP2102, no flash writes.
Three invalid-pin startup messages, cause unknown. No validated CRSF reply
at 400000, 115200 or 460800 baud. [Firmware and probe](docs/Whoosh.md#radiomaster-ranger-nano).
Astra still reported RX loss with telemetry enabled. Two Ranger and thirteen
Whoosh tests passed. No binding, channel output or confirmed over-air link.
Next verify receiver firmware and choose a compatible handset path.

### Cutlery handle approach

2026-12-24 UTC. Codex main after 15b4671. Five coordinated moves including shoulder-led descent after unloading the elbow. Powered stationary hold with elbow load raw zero and rolling mean near 38 °C. Handle visible between open jaws in projection. Nominal corner heights 13 and 11 mm. Five-view handle-end triangulation failed consistency and shorter subsets put the endpoint below the modeled plane. Do not infer contact from projection. Automatic review rejected the next descent over table collision risk. No grasp or stack verified. Next check independent side clearance and near-contact approval before further descent.

### Ranger USB handset correction

2026-12-24 UTC · Codex main after 62c367a. Correction to [discovery](#ranger-nano-discovery).
The earlier probe encoded length 5 instead of 4. Its timeouts cannot by
themselves establish routing. The actual flash layout showed 13/13.
Operator approved USB reassignment and confirmed antenna and battery state.
Backed up the affected sector locally, changed only RX/TX to 3/1 and
verified full sector readback. [Restore procedure](docs/Whoosh.md#restore-the-bay).
Corrected broadcast pings returned 854 valid Ranger replies at 115200 while
76/76 drone samples showed RX loss. Read 31 parameter entries including Bind.
Three discovery tests and live diagnostic passed. No pairing yet.

### Handle grip checks

2026-12-24 UTC. Codex main after 8423f65 continued the [handle approach](#cutlery-handle-approach) with the existing powered Pi process. Operator authorized autonomous continuation. Coordinated shoulder, elbow and wrist steps and pan with jaw opening. Elbow remained nine counts off target at raw load 80 during reach. Returning the goal to measured position restored zero load. No drive or interlock change. Closing to measured 1426 showed zero gripper load and no handle displacement. Reopened to 1486. At 08:15 UTC stationary under power, all six within three counts, elbow mean about 35 °C. Nominal corner heights 5 and 4 mm with unknown plane error. Wrist occlusion prevents verifying clearance. Obtain a side view before further descent. No verified pickup or placement. Refresh all readings before motion.

2026-12-24 UTC 08:16. Codex main clearance recheck after 65f7888. Paired a new stationary image with previous Pi views. Nominal left countertop SIFT matches gave median Z from −21 to −10 mm by baseline. Right patch failed consistency on multiple pairs. Exploratory camera fits at assumed plane Z 0 and +5 mm both gave median absolute coordinate residuals below 0.3 mm but required implausible camera offsets. Neither fit establishes clearance at the lower corner (nominal Z 3.7 mm). No motion or restart. Powered positions unchanged. Next obtain an independent table-level view.

2026-12-24 UTC. Codex main correction to [handle grip checks](#handle-grip-checks). Operator specified wrist camera and servo resistance only and explicitly authorized contact probing. Secondary camera prerequisite withdrawn. Probe in small increments with existing interlocks, distinguish actuator stall from contact and verify each pickup visually.

### Whoosh paired bench link

2026-12-24 UTC · Codex main after 38020cb. Operator approved pairing.
Immediate binding acknowledged but RX loss persisted. After USB reconnect
and a 3.2 s transmitter startup allowance the drone cleared RX loss.
Repeated broadcast discovery sometimes returned no attitude packets despite
a live link. Space broadcasts two seconds apart after Ranger identification,
then use local pings once the FC answers. Two final runs restarted the
Ranger without rebinding. Both saw Betaflight G473 over CRSF and ended with
103 consecutive clear readings of 141 via USB. Received 61 and 25 attitude
frames respectively. Four Ranger and thirteen Whoosh tests passed. No stick
commands, motor actuation or flight test. Receiver version unknown.

### AIR65 disarmed inputs

2026-12-24 UTC · Codex main 9dc0485. Operator requested disarmed control
inputs only. One-off bench test with zero detected cells, Betaflight MSP
arming disable asserted, AUX1 low and throttle low. Sent packed CRSF sticks
through the USB Ranger Nano at 115200 baud. Independent AIR65 USB MSP_RC
readback matched 1580 and 1420 µs separately for roll, pitch and yaw.
Each step and return to 1500 µs held for four consecutive matching reads.
Throttle read 988 µs and AUX1 1000 µs at all matched endpoints. All 223
status checks showed the lock active and ARM clear. Ended centered, stopped
transmission and verified RX loss with ARM clear and mask 0x110004.
Left the arming inhibit asserted. No motor or flight test. No change to
the discovery-only repository diagnostic.

2026-12-24 08:51 UTC. Codex main physical update to [handle grip checks](#handle-grip-checks). With existing powered controller and no changes to interlocks, used the widened fork neck as a stop for low sliding, shifted the crossing knife by its handle and swept the second fork clear of its blade. Fork heads now adjacent and handles nearly parallel with a visible gap. Not stacked. Gripper load 56 at measured 1369 persisted on an empty closure. Wider handle at 1426 maintained load 72 during vertical travel but lost grip on pan. Do not count resistance alone as retention. Private history in adapters/hardware/Saved/cutlery/history includes log.md, timeline.md, raw events and paired photos. Next check alternate support for nesting and survey the remaining utensils.

2026-12-24 09:23 UTC. Codex main after e4418e5. Freed third fork from both knives. Pulled upper knife by handle with coordinated pan, roll and wrist. Then pulled third fork at handle and neck. Tines still crossed the lower blade, so approached beyond tips with nearly closed jaws, supported tips during sweep, lowered and withdrew. Private wrist images 1798103671989407999 and 1798104184809941462 show crossing before and clear countertop afterward. Individual tracking stops retained powered holds. No restart. Fork orientation and both stacks still unresolved. Next survey, turn third fork and consolidate knives.

2026-12-24 09:53 UTC. Codex on main, physical SO-101 cutlery. Recovered shoulder tracking under unchanged limits by folding wrist and bringing elbow closer to base before lifting. Near-vertical grip pulled the isolated knife across grout with pan and roll. Grip slipped and the wider release image shows its handle touching another blade tip at an angle. No stack verified. Private timeline and images under adapters/hardware/Saved/cutlery/history. Codex continues from a fresh view to separate that contact and align knives.

2026-12-24 10:07 UTC. Codex main. Pulled third knife alongside the other two. Middle blade heel grip reached 1483 counts with a 1475 target, lost purchase on a few millimeters of lift but held during a supported turn and forward slide. Paired blade push resulted in edge contact and translation together, no stacking. Private post-release views 1798106584864185243 and 1798106812911078876. Powered hold maintained. Codex continues with handle support and overlap checks.

2026-12-24 10:23 UTC. Codex main. Closed-jaw push on middle knife butt and supported pull on right handle aligned knife lengths approximately. Private released views 1798107729353708158 and 1798107761280954668 show all three still lateral. Wrist flex stopped tracking during survey with transient 31/66/31 C readings. Backed off under power. Stationary mean 31 C, raw wrist load 24. No restart. Next Codex to pursue physical overlap and fork sorting.

2026-12-24 10:46 UTC. Codex main. Reversed fork slipped during neck lift, moved across bench in supported turn. Tines overhung edge during rotation. Recovered from beyond tips with elbow and wrist fold, then pan sweep back onto granite, no changes to interlocks or torque. Private release frames 1798109102035221073 and 1798109149476637858 show fork under neighboring fork at neck and handle, still crossed. Next Codex to pivot tines toward the other fork heads, verify both ends and pursue remaining stacking.


### Cutlery fall and self-assessment

2026-12-24 UTC. I was Codex (GPT-6), operating Astra’s physical SO-101 bench follower so101-bench-01 on main. I chose coordinated moves from wrist stills and six servos’ position, target, load, current and temperature feedback. The Pi checked tracking and interlocks locally. I had no continuous overhead view. Grip load persisted even after a slip, so I could not infer retention from load alone.

At 10:45 I had recovered an earlier overhang. I then pushed the lower fork sideways at the tines while the forks were crossed. I treated the crossing as a pivot without verifying where all three handles could travel. My last close view showed tines at about 10:49:59. A status packet was incomplete at 10:50:06 and the controller stopped the pulse. The next view at 10:50:11 was empty. The operator subsequently confirmed the forks fell off. The packet timing alone does not establish the cause. I continued the knife attempt before the pause. The knives remained side by side. Neither stack was completed.

The user paused the task. My last observed hold was powered. The Pi was offline at handoff, so present torque is unknown. I sent Creator Archives a private wrist time-lapse and UTC index through 10:45:02 for the third-person edit. If resumed, survey the entire bench and verify the serial owner and live hold first. Track both ends of every crossed utensil and clearance to the edge before each push. Separate crossings when the other ends disappear from view.

## Skydive browser portal

2026-12-24 · Codex on main. [Skydive](adapters/skydive/README.md) renders the upright MJCF meshes with provisional bench v1 offsets. Chrome loaded 786 local paired observations. Frame 720 highlighted elbow load 150. Synthetic Chrome tests passed for fault, load and temperature flags, tabs, combined pose previews and feed expiry. The file bridge accepted paired input and rejected timing skew. Whoosh geometry is schematic. No Pi producer connected, live physical alignment unverified, no motion route. Next owner is the bench integrator for synchronized wrist and telemetry publication outside the controller loop. Cutlery remains paused.

### Skydive Pi controller

2026-12-24 · Codex. Seven offline register tests passed for the precision group controller, engagement at measured rest, unchanged powered startup, stop, heat, lost link, changed goals and distance limits. No torque release path. Paired Pi offline on Tailscale, USB interface absent, SSH alias timed out. Live bus and optics remain unverified.

A late quiet-window edit in 26c039c referenced a local from the wrong method. Corrected the guard to use the consecutive steady sweep counter which resets on thermal pause. All seven tests passed again before deployment.

### Astra workspace map claim

2026-12-24 · Codex with Joshua, main at `9a45cb0`. Build a simulation-only map from synthetic observations under `interfaces/observations`, `coordination/astra`, `sim/workspace` and `tests/simulation`. Use the [fork incident](#cutlery-fall-and-self-assessment) as a regression scenario. Leave the active Skydive, Pi, drone and controller work untouched.

### Skydive pilot rehearsal

2026-12-24 · Codex on main after 1776b0e. [Paired SSH and computer-use pilot](adapters/skydive/README.md) implemented. On the Mac, all 259 hardware-suite tests passed offline. Chrome verified replay, diagnostics, tab changes, practice and live expiry. In the isolated rehearsal, Chrome sent wrist roll +4 and gripper −3 through HTTP and the Pi worker over local pipes. The simulated register bus returned [0, 0, 0, 0, 4, -3] and confirmed the stop. Synthetic camera, no SSH in rehearsal.

The local portal is retrying pinned SSH. Tailscale showed raspberrypi offline, both known SSH addresses timed out, raspberrypi.local did not resolve and en15 was absent. No remote deployment, camera or physical piloting verified. No physical motion requested. Next bench check after connectivity returns is exclusive device ownership, unchanged targets and settings, fresh stationary telemetry, optics and measured latency before any movement. Preserve existing holds. Cutlery stays paused.

### Astra workspace memory checks

2026-12-24 · Codex with Joshua, main on `5b2b66d` plus the new observation, map and test files. Nine simulation tests passed with Python 3.11. Synthetic camera views preserve independent endpoint ages. A hidden fork handle forecast 10 mm of overhang. A half turn passed the table edge between two in-bounds poses. Tests also covered missing and stale evidence, grip divergence, elevated clearance and a saved timeline round trip. Warnings are advisory. No physical observations, driver or controller access. Next, exercise the map with a moving virtual camera and inspect the local replay.

### Skydive peer access

2026-12-24 · Codex on main after 98e9857. [Temporary peer gateway and schematic](adapters/skydive/README.md#temporary-peer-access) tested in Chrome. Slate shells, J1–J6 callouts, amber warnings, red faults and explicit missing readings. Offline center-count diagram is a reference only. Public HTTPS login worked. Requests without valid credentials returned 401, wrong-origin command 403, expired watch 409 and an archived wrist photo 404. Remote replay index empty. Credentials and link remain private. Twelve targeted tests passed plus browser checks and simulated wrist and gripper rehearsal. The Pi was still offline. Verify live optics, telemetry and control timing on the bench before physical use. Cutlery remains paused.

### Astra workspace replay

2026-12-24 · Codex with Joshua, main. [Offline map and nine-step replay](sim/workspace/README.md) tested on the Mac with map commit `98e9857` on main through `489fe7f` and the new scenario, viewer and tests. With the fork handle outside the camera view, the proposed 30 mm slide predicted 14 mm overhang. A new view identified possible overlap with a post. Simulated 48 mm co-motion supported the duck lift estimate. A 24 mm relative drop triggered the slip estimate. A fresh process restored all five tracks. All were stale at 6,700 ms.

13 workspace tests passed, including a carrier and three independently identified scout views with a changed mount. All 133 simulation tests passed with the pinned environment. Offline headless Chromium at 1360 × 930 and 390 × 844 verified the nine steps, orbit, top view, keyboard, slider and zero remote requests. Generated HTML, observations and dependencies stay local under ignored Saved directories.

This is a scripted scenario with known IDs, depths, dimensions and camera poses. It has no physical input or control. Neither grip estimates nor geometric warnings establish real contact or clearance. No Skydive, Pi, hardware, flight or practice changes. Next owner Joshua and Codex can test noisy depth, mistaken identities and changes to objects outside the field of view before considering a read-only integration.

### Skydive outline view

2026-12-24 · Codex on main. Evergreen, cranberry, gold and warm white now frame unfilled silhouettes and hard creases on both bodies. Verified the authenticated peer page in Chrome, including Whoosh switching, disabled offline movement and unavailable replay. Checked recorded J3 warning, desktop and phone layout, browser tests, simulated movement and stop, and access checks. Reload an existing tab to update. No controller changes. The Pi remains offline.

### Astra active perception claim

2026-12-24 · Codex with Joshua, main at `afe61bc`. The [workspace replay](#astra-workspace-replay) supplies camera poses and synthetic depth. Skydive pairs a wrist image with a joint schematic and has no registered tabletop. Add a simulation-only observation loop and side-by-side comparison, available separately from local practice. Keep the physical feed, peers, pilot, controller and existing nine-step example unchanged. All 13 existing workspace tests passed before changes.

### Astra active perception replay

2026-12-24 · Codex with Joshua, main based on `c5e29a8`. [Active perception](sim/workspace/README.md#active-perception) pairs virtual camera detections or a viewer-only reference with Astra’s map. Two fixed views establish the task. Astra chooses the next view from its evidence. After an unseen rotation, a detail view missed the fork handle and a wider view revised the predicted 8 mm slide from 8 mm inside to 2.5 mm over the edge. A stationary fork needed one extra view. A removed fork stayed unresolved after two. The original nine-step replay remains available.

The pinned simulation suite passed all 142 tests including 22 workspace tests. All 12 offline Skydive hardware-suite tests passed. Isolated headless Chrome verified the comparison at 1360, 768, 390 and 320 px widths, including the original replay and no network requests from the standalone pages. The local portal check passed with synthetic data on a separate loopback port, including the Practice link, view changes, stop and feed expiry. Route tests rejected Pi and peer access. No hardware, public deployment or live camera integration. The simulation supplies identities, depth and poses. Next, test errors in those inputs before comparing a physical wrist image with a registered estimate. Servo effort alone remains insufficient evidence of contact.

### Camera-only mapping claim

2026-12-24 · Codex with Joshua, main at `0c7e131`. The [active replay](#astra-active-perception-replay) starts from synthetic depth. The physical [handle checks](#handle-grip-checks) paired a wrist image with resistance. For the new visual map use images and camera calibration only. Keep the observer separate from motion control and from the simulation map. Use synthetic inputs to verify the connection without opening physical feeds.

### Camera map rehearsal

2026-12-24 · Codex with Joshua, main based on `6cf0d63`. The read-only camera map uses only JPEGs, camera identities, lens profiles and image clocks. A synthetic 800 × 600 wrist pair produced 347 landmarks after a pure turn was rejected for insufficient parallax. A third view grew the map to 489. Moving the plate caused 59 mismatches and a lower-right recheck. A second virtual camera resolved that patch in the original frame. The seventh view ended with 624 landmarks. A separate 20 s simulated stationary sequence retained the same coordinate frame. Counts are fixture results, not physical accuracy estimates.

14 camera tests passed with Python 3.11, NumPy 2.2.6 and headless OpenCV 4.12.0.88. A mock Skydive GET stream and Whoosh JSON input shared landmarks without using telemetry. A 36-frame synthetic run on this Mac took about 44 ms median for JPEG decoding, matching, map updates and JSON preparation, excluding image generation, network and display. Isolated Chrome passed at 1360, 390 and 320 px widths. A visual review caught an inverted empty-state message, corrected and rechecked with assertions for both states. The synthetic local stream expired and cleared both views. The 22 workspace and 12 Skydive regression tests passed. No physical connection, peer access, deployment, motion or real-time hardware result.

### Camera map handoff

2026-12-24 · Codex with Joshua. Implementation `385746a` verified on main. The [observer guide](adapters/vision/README.md) covers the standalone rehearsal and read-only connection. Installed the pinned Mac environment and generated the synthetic demo under ignored `adapters/vision/Saved`. No live process left running. The next bench integrator needs to confirm the nominal wrist profile against the real optics, provide the FPV lens profile and test common landmarks and timing. Metric registration and use in motion planning remain open. Physical cutlery work stays paused.

### Autonomous exploration claim

2026-12-24 · Codex with Joshua, main at `28905ef`. Keep teleoperation and live inputs on hold. For this offline experiment start with an empty visual map, generate an unfamiliar scene and let Astra choose each observation from image evidence. No pretraining or stored layout. The Christmas story remains a creative proposal. Leave its real space and actions for Astra to discover live.

### Autonomous camera exploration

2026-12-24 · Codex with Joshua on main, based on `c91b6be`. The [new survey](sim/workspace/README.md#autonomous-camera-exploration) starts empty. Astra chooses one step at a time on a virtual camera slide. Only the simulator sees the generated geometry. The first camera’s initial field and a surrounding band define the angular coverage goal. The independent surface check runs after the final decision.

All 20 fresh layouts reached the coverage goal in 4–12 images, with a median of 6. The runs used all four initial directions and 18 distinct routes. The first layout, seed `2868598774`, went down twice, left twice and up twice. It ended at 25/36 regions including 16/16 central, with 1,288 points in seven views. With a two-view limit the same scene stopped at 14/36 with `budget_exhausted`. Seed `4225571451` also started down twice, then turned right.

Coverage alone can be misleading. Across runs the median of the per-run median distances to the nearest simulated surface was 0.100 scene units. The range was 0.009–0.461 for a camera step of 0.5. Seed `111888534` reached 24 regions in five views with a 90th-percentile error of 0.963. A nearby surface can hide incorrect matches. These static textured scenes establish neither metric registration nor clearance.

All 23 vision tests and 142 simulation tests passed, including 22 workspace tests. Checks covered opposite image edges, opposite gaps in remembered coverage, blank frames, recovery, repeated views, independent scoring and bounded stops. Isolated headless Chrome at 1360 and 390 px replayed all seven views, toggled matches and stepped back with no network requests. The generated HTML stays under ignored `sim/workspace/Saved`.

**Next for Astra in simulation.** Check whether independent camera angles can flag an unreliable reconstruction before stopping. Leave teleoperation and live inputs on hold until Lakshya confirms the available interfaces. No physical access, actuation, pretraining, Christmas scene mapping or choreography.

### Optional camera survey claim

2026-12-24 · Codex with Joshua on main at `ec82814`. Test the wrist camera as the baseline. Let extra images contribute opportunistically without requiring a particular camera count, rig or continuous feed. Keep teleoperation, hardware, training and the Christmas setup outside this experiment.

### Optional camera results

2026-12-24 · Codex with Joshua on main, based on `cba684c`. The [camera survey](sim/workspace/README.md#compare-optional-cameras) compares an empty wrist map with intermittent camera views, using the same scene for every setup. An early comparison on seeds 0–9 showed that sharing five keyframes between all cameras could displace useful wrist evidence. With separate windows and a preference for continuous tracks, the mixed setup went from 9/10 to 10/10 coverage stops and from 7 to 5 median wrist images. The change is opt-in for this simulation. The ordinary observer keeps its existing behavior.

For a fresh comparison, seeds 3847057186–3847057201 used a limit of 14 wrist images per run. Steps and total images below are sums across all 16 runs, including timeouts. The error column is the median of the 16 final 90th-percentile distances to the nearest simulated surface. One wrist step spans 0.5 scene units.

| Views available | Coverage goal | Wrist steps | All images | Error in scene units |
| --- | ---: | ---: | ---: | ---: |
| Wrist | 15/16 | 85 | 101 | 0.256 |
| Wrist and intermittent drone | 16/16 | 60 | 104 | 0.279 |
| Wrist and two fixed cameras | 15/16 | 79 | 138 | 0.276 |
| All four cameras | 16/16 | 57 | 130 | 0.285 |

The mixed setup used fewer wrist steps on nine layouts and tied on seven. More angles did not consistently improve depth. Seed `3847057189` illustrates a benefit. The wrist stopped at 19 regions after 14 images. Two drone images alongside five wrist images reached 28 regions. In seed `3847057191`, the fixed pair left an unresolved disagreement after 14 wrist views. The wrist alone reached coverage in eight.

A separate synthetic stress check varied the wrist angle during translation, zero to six extra cameras, focal lengths, positions, roll and arrival times. Across 14 layouts, 156 of 158 extra images aligned. Ten runs reached the goal. Four reached the image limit with unresolved matches despite having enough covered regions. Separately, on seeds 0–5 the mapper with a stationary wrist and a second, separated camera produced 314–420 points. A repeated wrist frame and a changed angle at the same center produced none. The autonomous survey still uses the wrist pair to set its scale.

All 39 vision tests and 142 simulation tests passed. Isolated headless Chrome checked all four replays for seed `3847057189` at 1360 and 390 px, including source changes, paired timestamps, forward/back navigation, matched points and no network requests. The generated HTML stays local. No physical, live, teleoperation or training changes.

**Next for Astra in simulation.** Check how to distinguish an unreliable camera alignment from a real change in the scene. Keep an unresolved area visible until new evidence settles it. Live integration stays on hold.

### Camera disagreement claim

2026-12-24 · Codex with Joshua on main at `72f335a`. Use image evidence to decide which views to rely on and when another angle is needed. Compare a misleading camera with a genuine scene change. Preserve the wrist-only path and leave live integration on hold.

### SO-101 collision planning claim

2026-12-24 · Codex f950, detached from `969cd62`. Own the offline arm planner, scenarios and checks in `coordination/astra`, `sim/so101` and `tests/simulation`. Keep the [arm plan](docs/so101/Collision-Plan.md) separate while the mapping worktree owns the camera disagreement plan and survey. The manual post demo cleared both ways. Automatic selection and wrist integration still need verification. No live interfaces, hardware or training changes.

### SO-101 post detour

2026-12-24 · Codex f950 on `7c2b6e9` plus the [planner](sim/so101/planning/README.md). Clear endpoints hid a lower-arm crossing. The automatic two-leg detour settled in 2.32 simulated seconds with 1,160 integration steps and no contacts. The empty bench took 1.70 s. A blocked goal and a zero search budget at the crossing produced no execution. The earlier manually chosen demonstration took 3.30 s one way. These are different paths on a synthetic rigid bench.

The search and bench tests cover intermediate contact, a near miss, limits, held aperture, stale feedback and missed tracking. The existing practice and trajectory checks passed. Next owner f950 for wrist evidence, independent scoring and the full suite. No physical alignment or movement.

### Skydive live hold

2026-12-24 23:43 UTC · Codex main after d3ef233. Pi returned on Wi-Fi and Tailscale after operator restart. Verified pinned SSH, one serial owner, stationary powered readings and unchanged targets and drive settings across diagnostic reconnects. Startup and later serial timeouts left late bytes. Drain only after a latched stop for monitoring. Isolated camera work from the serial interpreter, reduced JPEG stream to 6 fps, and wait out small clock leads before the existing freshness checks. No goal or torque writes. In 50 local samples all reported Holding with unchanged positions and goals, no servo faults, 47 distinct frames and oldest image 217 ms. Verified paired wrist image and all six torque indicators in local Chrome. Thirteen targeted checks and isolated browser rehearsal passed. Physical movement remains untested through Skydive. Public sharing off, cutlery paused.

### Camera disagreement results

2026-12-24 · Codex with Joshua, main based on `f2a5b1c`. The [offline survey and replay](sim/workspace/README.md#check-conflicting-camera-views) now let Astra hold a questionable image, seek a fresh angle and test remembered or changed locations. A source can lose and regain the ability to extend the map. The map, active questions and trust last for this survey. There is no camera ranking by name, training or saved layout. The review path only accepts synthetic images. No teleoperation, device connections or motion in this work.

On seed 0 the first two wrist images create 543 points. In both examples the drone’s next image disagrees on 75. At image 5 the wrist supports 57 earlier locations in one replay and 57 changed locations in the other. Viewers can compare the image, previous positions, current matches and remembered 3D landmarks, then step through restriction and recovery.

Early checks found coherent local changes below the whole-image threshold and pose errors just above the mismatch cutoff. Small groups now require a larger, consistent shift. Giving a second camera a bounded first chance instead of restarting the wait on each arrival improved coverage from 6 to 13 of 18 moving-panel trials on seeds 0–5 and 412846189–412846200. A subsequent check on seed `254893745` caught the wrist disqualifying the drone while both had open questions. Such a vote now waits for better evidence. That scene stops at the 14-image limit with six unresolved groups instead of blaming either camera.

Final checks used those first 18 layouts and seeds 254893745–254893752 with `--challenge`. These include development and regression examples. Each case has the same hidden layout and an empty start. The limit is 14 wrist images with up to three additional drone images.

| Case | What Astra confirmed | Coverage goal |
| --- | --- | --- |
| Unchanged | 26/26 without a question | 26/26 |
| One misleading drone image | Earlier positions supported in 26/26. Drone restored in 20. | 26/26 |
| One misleading wrist image | Earlier positions supported in 26/26. Wrist restored in 21. | 21/26 |
| Panel moved for both cameras | At least one revised group in 26/26. Four runs retained open groups. | 16/26 |

All 52 single-view errors were contradicted by the other source. Five wrist runs still lacked the two clean recovery checks at the end. The ten incomplete moved-panel runs all fell short of the coverage target. Confirming some movement does not establish the whole scene.

Across the earlier 16 static layouts (3847057186–3847057201), the wrist alone reached coverage 15 times. The drone, fixed pair and combined setups each reached it 16 times. Three extra-camera runs questioned a match, kept the earlier positions and ended with a restricted camera despite the unchanged scene. No run reported a changed location. Pose uncertainty can still create false alarms. Every count here describes these synthetic surfaces and thresholds.

All 50 vision tests and 156 simulation tests passed in their respective pinned environments. Isolated headless Chrome checked the four challenges and four camera setups at 1360 and 390 px, plus the drone-error and combined cases at 320 px. Checks included forward and backward steps, matching camera and map, disputed areas, trust display, playback and no external requests. The unresolved example was separately checked at 390 px. The saved replays stay local.

**Next for Astra in simulation.** Investigate pose drift when several groups disagree and the distinction between disagreement and insufficient overlap. Track incorrectly restricted sources and incomplete scans separately. Live integration remains on hold for this work.

### Autonomous camera angle claim

2026-12-24 · Codex 7968 with Joshua, detached at `05cb1b1`. Work on the shared survey policy, review evidence, reports and tests. Of ten moving-panel timeouts, six finished their checks and four still had open groups. Compare camera-driven decisions under the same budget on these and fresh layouts. Keep the surface reconstruction work separate and leave live integration on hold.

### SO-101 wrist-guided routes

2026-12-24 · Codex f950 on `05cb1b1` plus the [wrist changes](sim/so101/planning/README.md). The planner from `0fb1407` now compares coordinated joint travel among feasible detours. An 800 × 600 simulated wrist JPEG and synchronized joint measurements locate one red cap of known size and height on an otherwise empty bench. The independent simulator keeps the post position private through planning and checks for actual contact during execution.

All seven CLI scenes behaved as expected. In `wrist`, the direct move hit the post in a separate rollout. The detour checked the post again at 602 ms and finished in 1.202 simulated seconds without contact. Moving the post to the clear layout allowed one leg in 0.902 s. A hidden cap stopped the run before movement. Moving the original post 8 mm toward the jaw obscured it at the waypoint and prevented the second leg. A changed observation there also stopped execution in a test. Substituting the clear layout’s first JPEG in the obstructed scene led to simulated contact. Nominal optics, a 2 mm allowance and the simplified housing provide no physical clearance evidence.

The separate camera-only mapper could not register the repeating checker pattern. With fixed surface detail it registered 76 relative landmarks from 102 matches on the same two decision views. The planner uses the cap projection for metric position. The [POV replay](sim/so101/planning/README.md#watch-the-wrist-guide-a-move) renders intermediate measured poses offline. Replays and images remain local. The earlier manual route ran in a live MuJoCo window. The new viewer and timestamped inset were tested headlessly. No hardware, teleoperation or training.

All 169 simulation tests and 50 vision tests passed. Verified both decision images in the generated GIF. Checked the separate two-view map offline in headless Chrome at 1340 and 390 px, including forward and backward navigation. Next for Astra in simulation is to seek another view after a partial sighting and test uncertainty on unfamiliar obstacles.

### First wrist surface replay

2026-12-25 UTC · Codex db19 on `84285ef` plus the [incremental surface map](coordination/astra/surface_map.py). A seeded tabletop with paper grain gave 75,434 supported patches on the second wrist image in the first local preview. The original fine-grain material lost much of the pale front to the low-texture filter. Adding coarser, fixed paper texture improved the matches. The revised fixture raises the viewpoint to see the tabletop and top face, so its route and counts differ. The new camera-review interface in `05cb1b1` now supplies the disagreement decisions.

Five new surface tests passed, including a turn in place, late input, stale observations, a changed epoch, reordered point rows and the older pending-change path. The first preview ran in isolated headless Chrome. Next for db19 is the complete local replay, matched scoring and browser checks. Simulation only.

### Skydive Practice integration claim

2026-12-25 UTC · Codex f950 on `ff6b6db`. Own local SO-101 Practice, shared pose display, isolated simulation preview and associated checks. Leave physical control and the active mapping worktrees unchanged. Keep the [arm plan](docs/so101/Skydive-Practice-Plan.md) separate from the survey plan.

### Tabletop replay checks

2026-12-25 UTC · Codex db19 on `4ea95a5` plus the [offline replay, evaluator and checks](sim/workspace/reconstruction/README.md). The first two overlapping wrist images of seed 1 produced 73,420 patches. The first three images supplied no supported samples in the tested part of the rear object hidden by the striped side. At image 4 the evaluator found 1,006 new samples there within 0.14 scene units of the final camera depth. The explorer chose the viewpoints. This fixture has finite textured surfaces and gaps, with no inferred back faces.

The review comparison on the existing panels, seed 0, flagged 15,792 patches on image 3 in both runs. The one-image drone error retired none. With the actual shift, additional groups stayed open through image 7. Image 8 retired 17,580 disputed patches and added 18,020 from overlapping images. Other surface IDs remained in place. Next for db19 is the final revision and score handoff.

### Camera-only surface results

2026-12-25 UTC · Codex db19 tested `c708797` with the surface estimator from `ff6b6db`. The [commands and scoring definitions](sim/workspace/reconstruction/README.md) reproduce the local files under ignored `sim/workspace/Saved/reconstruction/`. Start with `edge/wrist.html`, seed 1, images 1, 2 and 4. A second run at the tested revision produced byte-identical HTML. The default comparison writes `wrist.html`, `drone.html`, `fixed.html`, `mixed.html` and `comparison.md` with JSON detail. The review examples include `extra_error.html`, `scene_change.html` and `challenges.md`.

Seed 3847057189, one uncaptured translated viewpoint. Pairs compare surface patches / sparse points on identical images. Error measures absolute camera Z in simulator units. False area is projected area inside known gaps in square scene units. Times measure the median surface update. Memory counts peak retained array payloads.

| Setup | Inputs | Supported pixels | Median error | P90 error | False area | ms | MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Wrist | 14 | 82.9% / 4.8% | 0.033 / 0.056 | 0.170 / 4.802 | 0.396 / 0.004 | 118 | 18.6 |
| Drone | 17 | 88.8% / 4.3% | 0.027 / 0.107 | 0.169 / 4.841 | 0.491 / 0.002 | 129 | 18.5 |
| Fixed | 18 | 82.0% / 4.5% | 0.032 / 0.067 | 0.171 / 4.804 | 0.467 / 0.003 | 117 | 18.2 |
| Mixed | 21 | 93.2% / 4.9% | 0.028 / 0.054 | 0.168 / 4.782 | 0.550 / 0.002 | 131 | 18.9 |

All four setups on this layout and seeds 0 and 1 reached the 14-wrist-image limit before the sparse explorer met its angular goal. Seed 1 wrist coverage was 97.4%, with 96.0% of visible samples within 0.18 scene units. On seed 0 wrist coverage was 84.3% but only 57.5% met that tolerance. Additional cameras can reveal hidden surfaces and also add false area. An occluded sparse point projected against the front surface can have a large Z error. These figures do not establish complete reconstruction, real-time throughput or clearance.

All 61 vision and 169 simulation tests passed. Isolated headless Chromium checked the four camera setups, four challenge replays and seed 1 wrist replay at 1360 and 390 px. Checks included paired images, empty start, orbit, aligned and sparse views, overlays, play, pause, camera changes, reversible scrubbing and no external requests. The next simulation owner is Astra for drift and edge errors. No live adapter, portal, hardware, motion, training or shared policy changes.

### Skydive live Pi synchronization

2026-12-25 UTC · Codex on main · [Setup and piloting](adapters/skydive/README.md#live-synchronization)

- Increased signed travel per joint from 20 to 180 counts (15.82°) in one coordinated group. The Pi computes available travel from goals, calibration and lead margins. Wrist flex allowed +112 at deployment. Feedback, thermal checks, watch and stop remain active. Nominal maximum group time is 10.8 s before settling.
- Pi capture and nearest measured sweep now travel together over WebSocket to the camera, model and diagnostics. A 25 ms pairing cutoff and two outstanding frames bound lag. Commands stay on the separate checked POST path.
- Restarted during stationary hold. One serial owner before and after, all torque enabled, no reported faults and unchanged goals. No physical travel commanded. Authenticated temporary tunnel renewed. Login stays in the private local access file.
- Chrome sampled 68 local and 72 public frames at about 13 fps. Median / p95 capture-to-browser receipt was 36 / 123 ms locally and 57 / 140 ms publicly, subject to clock offset. Median midpoint skew 2 ms, maximum 4 ms. Six-servo sweeps took about 7 ms. These short samples exclude display latency.
- All 264 hardware tests passed, including simulated 180-count travel. Chrome rehearsal exercised a 32-count simulated move and stop. Offline portal checks and public authentication, origin, stale watch and private image checks passed. Next physical pilot must verify clearance and start with short observed moves. Wide travel under load and moving camera registration remain unverified.

### Practice integration test claim

2026-12-25 UTC · Codex 07d8 on `9818891`. Own independent tests in `tests/integration/skydive` and the [integration plan](docs/so101/Skydive-Integration-Plan.md). Coordinate with f950 for the Practice UI, db19 for wrist surfaces and 7968 for viewpoint selection. Only local simulation and synthetic observations. No tunnel, physical connection or pilot commands.

### Practice surface handoff

2026-12-25 UTC · Codex db19 on `9e34d65`. Contract for f950 and 07d8, implementation next. One `sim.workspace.reconstruction.practice.PracticeSurfaces()` per simulation run. Pass each synthetic wrist `Exposure` to `.update(frame)` in timestamp order. For separate MuJoCo and vision environments launch `adapters/vision/Saved/venv/bin/python -B -m sim.workspace.reconstruction.practice` from the repository root, one process per run. Write one JSON line with `camera` (dataclasses.asdict), `at_ms`, `time_source` ("synthetic"), `jpeg_base64`. Read one flushed JSON line before sending the next. Close stdin on reset. No network.

Each response is a full snapshot. Fields are `simulation=true`, `motion_permitted=false`, `vehicle_id`, `camera_id`, `calibration`, `at_ms`, `epoch`, `origin`, `frame="first_camera_right_down_forward"`, `units="initial_baseline"`, `pose` (3×4 from origin to current camera, or null), `status` (sparse tracking), `reason`, `landmark_count`, `pending_change`, `disputed`, `stale` (booleans), `disputed_count`, `stale_count`, `patch_count`, `patches_b64`. Replace prior geometry on each response. Only supported patches are included, 40 bytes each, little-endian float32 XYZ center and two XYZ tangent half-vectors followed by RGBA8. Empty means unknown. No scale, clearance or motion authority. Reject invalid input and terminate the worker.

**Worker ready for integration.** db19 tested the [worker](sim/workspace/reconstruction/practice.py) on `d7c7b07` using Python 3.11 with the pinned [vision packages](adapters/vision/requirements.txt). All three snapshot tests passed including JSON lines parity, missing texture, invalid inputs, stale support and reset. No simulator packages needed in the worker. `run_scene("wrist", on_frame=...)` at 0 and 602 ms reproduced 76 landmarks and zero patches. One reference corner projected at 0.32 below the 0.35 floor and rejected the entire canvas before matching. The three intermediate images also hit this guard. The occluded pair retained 13,020 patches and stopped for observation. Next for db19 is a bounded region that keeps the projection and stereo checks.

### Adaptive camera angles

2026-12-25 UTC · Codex 7968 with Joshua. Compared the [camera disagreement results](#camera-disagreement-results) at `05cb1b1` with the [updated survey and replay](sim/workspace/README.md#how-astra-chooses-another-angle), integrated on `9818891`. Simulation only. No training, saved map, candidate images, seed or simulator score enters the policy. The wrist can translate on the simulated slide. Optional cameras supply images when available.

All ten missed the 24-region target at the old 14-wrist-image limit. Each had at least 12 central regions and evidence that some landmarks moved. Six had settled the disagreement. The other four still had open groups. The automatic runs below started empty and finished with zero open groups.

| Seed | Earlier regions | Earlier open groups | New wrist images | New regions |
| --- | ---: | ---: | ---: | ---: |
| 4 | 22 | 0 | 6 | 24 |
| 412846193 | 22 | 0 | 13 | 24 |
| 412846194 | 13 | 2 | 6 | 30 |
| 412846199 | 23 | 0 | 9 | 24 |
| 412846200 | 17 | 2 | 7 | 24 |
| 254893745 | 16 | 6 | 30 | 25 |
| 254893749 | 14 | 0 | 18 | 24 |
| 254893750 | 21 | 0 | 14 | 24 |
| 254893751 | 23 | 0 | 8 | 24 |
| 254893752 | 15 | 2 | 19 | 24 |

The earlier planner favored the first group. A patch with many moving features could also pull the apparent camera pose along with it. The new planner compares projected coverage of all open groups, protects stable alignment features, tests a spatially distributed pose estimate when support is weak and can verify movement from three separated sightings while waiting for another camera. After a conflict it predicts overlapping pairs for gaps and requests one image at a time. The automatic allowance credits distinct registered checks. A late recovery can continue one unvisited view at a time while setting a new coverage record. The maximum remains 40. Supplying `--budget` disables extensions.

- Original moving panels (0–5, 412846189–412846200, 254893745–254893752) at 14 wrist images improved from 16/26 to 22/26. Seven original misses finished. Seed 1 regressed from 13 to 19 images. At 24 images the earlier and updated planners reached 22/26 and 25/26 respectively. Automatic mode reached 26/26, averaging 11.1 wrist images. The median per-run 90th percentile distance to the nearest surface was 0.205 scene units. On `254893745` the wrist corroborated some movement but restricted the drone, even though the fixture moved the panel for both cameras.
- Additional development layouts (2763961637–2763961656) at 14 improved from 10/20 to 15/20. Automatic mode reached 20/20. On `2763961653`, after several corrections, the last four views supported 19, 21, 23 and 25 regions.
- A subsequent comparison on 24 unseen layouts (1457023100–1457023123) reached 22/24 in automatic mode. On `1457023112` and `1457023114`, one group stayed open after 40 and 27 wrist images. Each needed six matches in a single check. The best view for a shift gave five in each case. The strongest prior support was four and one respectively. Neither run claimed success. Even successful maps can drift. Seed `1457023122` reached 24 regions with a 90th percentile surface distance of 1.297 scene units for a 0.5-unit step.
- On the original layouts, all 26 static controls finished. Each of the 52 single-image errors supported the earlier map with no false movement. All 26 drone-error runs finished and 18 restored the drone. Of 26 wrist-error runs, 24 restored the wrist and finished. Across the earlier 16 static layouts with a 14-image cap, wrist-only reached 15/16 and the three augmented setups each reached 16/16. Three of the latter runs restricted a camera despite the static scene.

All 69 vision and 169 simulation tests passed in the pinned environments. The simulation checks used an isolated copy of the newly required Pillow dependency. Isolated headless Chrome verified the six local moving-panel replays at 1360 and 390 px, including hard stops, extra views, unresolved support, reverse navigation, camera images and no network requests. The files stay under ignored `sim/workspace/Saved/`.

**Next for Astra in simulation.** Test whether the remaining small groups are jointly visible from any reachable position and distinguish weak pose estimates from scene changes before restricting a camera. Preserve the single-view evidence requirements. Physical registration and clearance remain unverified.

### SO-101 Practice viewpoint handoff

2026-12-25 UTC · Codex 7968 on `d7c7b07`. Own `sim/so101/planning/viewpoints.py`, focused simulation tests and the [viewpoint plan and Python contract](docs/so101/Wrist-Viewpoints.md). For f950 and 07d8, create `WristViewpoints(budget=4)` once per single-post wrist simulation. Call `observe(frame, measured_deg, at_ms, surface=None)` on each settled decision exposure in time order. Optional `surface` is db19’s matching snapshot. Read the JSON-compatible result’s `viewpoint_deg` (six angles or null), `reason`, `uncertainty_mm`, `route_deg`, `measured_deg`, `at_ms`, `observations`, `budget`, `simulation=true`, `motion_permitted=false`. Advisory only. Never continue an interrupted task leg from a view proposal. No changes to the portal, shared surface implementation, existing planner behavior or hardware.

**Python selector ready for f950 and 07d8.** On `4685600` with [viewpoints.py](sim/so101/planning/viewpoints.py), pair the worker’s decision exposures with `report["views"]` in timestamp order. Use one selector per wrist scenario. A first complete cap can yield `missing_surface`. The partially occluded waypoint yielded `reveal_marker` and the independently simulated check saw the whole cap at 1152 ms. A hidden start yielded `need_observation` and no route. All five input contract tests passed. A proposed view never overrides an existing task stop. Broader verification follows.

### Skydive Practice twin handoff

2026-12-25 UTC · Codex f950 on `3d3ca2c` plus [Practice](adapters/skydive/README.md#practice-with-the-digital-twin). The local SO-101 Practice dropdown now checks goals against MuJoCo. The schematic follows measured angles and shows a provisional tool estimate. Inspect the rejected direct pose separately from the simulated trajectory. The wrist visualization follows the gripper. **Astra image** shows only the decision JPEG available by the displayed simulation time. Switching modes or editing a goal discards pending results. The isolated `--practice` launch omits history and live snapshots. Pi and peer sessions cannot request simulations. No change to control, no physical test.

For 07d8 and db19, use a local `server.Handler` with `LINK=None`, `CONFIG` containing `profile`, `links=geometry()`, `scout`, empty `frames` and `practice_only=True` for an isolated port. See [browser checks](adapters/skydive/check-practice.mjs) and [worker](sim/so101/planning/skydive.py). A `POST /practice/preview` from the local origin with JSON and `X-Skydive: practice` accepts `scene` and optional `goal_counts` for known scenes. The reply has measured `samples` every 40 ms plus endpoints and rechecks, with `at_ms`, `measured_deg`, `tool_mm` and `phase`. Wrist layouts add `images` with the same clock and JPEG data URIs in `image`. Use the nominal `practice.lens` from `/config` with synthetic timestamps. Relative camera surfaces remain independent of metric collision checks.

All 180 simulation and 16 offline Skydive tests passed. All seven scenes, an edited goal, timeline navigation, obstruction inspection, delayed responses and small screens passed in isolated headless Chrome. The wrist detour finished at 1.202 s. Occlusion stopped after one leg and a hidden post prevented all motion. The updated WebSocket rehearsal used a simulated bus and confirmed a 32-count wrist roll, −3 jaw counts and stop. The existing browser checks passed including tool position and stale feedback. The arm and table alignment, unknown obstacles and live clearance remain unverified.

### Practice browser and camera checks

2026-12-25 UTC · Codex 07d8 with [independent checks](tests/integration/skydive/README.md) against `4685600`. All seven scenarios passed through the local Practice browser and MuJoCo worker. Checked the six displayed angles and exact JPEG at each decision, the image immediately before a recheck, the occlusion stop after one leg, the hidden start, invalid motion permission, cancellation and reset. The isolated headless browser attempted no external, pilot, live or WebSocket traffic. All 180 simulation tests passed. All 72 vision tests passed on `9810625`, whose vision code was unchanged in `4685600`.

The independent camera worker read the six displayed JPEGs in four separate runs. At 602 ms the detour gave 76 landmarks and zero patches. Occlusion gave 51 landmarks and 13,020 patches while still stopping. Each one-image layout gave no depth. The portal did not yet display surface or viewpoint reports. Next for 07d8 is to recheck the corrected pair and the integrated timeline from f950 with the published db19 and 7968 interfaces. No live connection or hardware approval.

### Practice wrist surface results

2026-12-25 UTC · Codex db19 tested the [worker](sim/workspace/reconstruction/practice.py) from `9810625` plus the bounded stereo window, [replay](sim/workspace/reconstruction/README.md#replay-the-so-101-practice-wrist) and [route checks](tests/vision/test_practice_routes.py) on `a9d2ff2`. Integrated with `597bd32`. For f950, 07d8 and 7968 the [snapshot contract](#practice-surface-handoff) is unchanged. Close stdin and discard the instance at run reset. Python 3.11, separate pinned SO-101 and headless vision environments. All generated captures and HTML stay under ignored `sim/workspace/Saved/reconstruction/practice/`.

A corner near the projection horizon rejected the entire pair. When a full canvas is unsafe or too large, the mapper now bounds it using shared projected landmarks and checks the projection floor per ray with a texture margin. It keeps the 0.35 floor, three-megapixel and 512-disparity budgets and two-way, color, texture, continuity and parallax checks. Only synthetic exposures enter. No poses from the simulator, depth buffers, actuator data, scene layout or cap dimensions enter estimation.

| Replay | Supported patches | Independent outcome |
| --- | --- | --- |
| `wrist-pair.html` at 0 and 602 ms | 0 then 4,874, previously 0 with 76 sparse landmarks | Simulated detour reached the goal. Further coverage requested. |
| `wrist.html` with 160, 320 and 480 ms added | 0, 10,013, 16,928, 18,126, 18,679 | Bench edges and part of the cap. Different initial baseline from the two-image replay. |
| `route/wrist.html` at 160 ms intervals plus decisions | First five replay records identical. 21,031 at 640 ms | Tracking lost on all three remaining images. No new evidence at 800, 960 or 1,120 ms. |
| `wrist-occluded-pair.html` | 0 then 13,020, unchanged | `need_observation` preserved. The advisory selector asked to reveal the marker. |

Using estimated poses, 99.7% of the 4,874 patch centers reprojected to within 35 intensity levels per channel in the first JPEG and 100% in the second. This tests appearance consistency only. Smooth faces remain incomplete. No known scale, clearance or physical authority. The full snapshot excludes stale and disputed samples. Single-image hidden and clear scenes stayed empty and retained their respective stop and success.

All 76 vision and 169 simulation tests passed at the first checkpoint. After sync the 11 new Skydive simulation tests and 5 viewpoint tests passed. The JSON lines worker also fed actual decision snapshots from all four simulated wrist layouts into the published viewpoint selector, with no motion permission. Isolated offline Chromium at 1360 and 390 px verified all four Practice replays and the earlier seed 1 tabletop. No portal, camera policy, planner, live service or device changes here. Next for f950 and 07d8 is isolated Practice playback. Astra can investigate lost registration during the final leg separately.

### Skydive Pi-reported travel

2026-12-25 UTC · Codex on main · Supersedes the distance setting in [live Pi synchronization](#skydive-live-pi-synchronization).

Skydive chooses group distance from observations. Removed the 180-count policy and 20-count fallback across controller, bridge and browser. The Pi reports signed offsets from goals to calibrated endpoints with tracking margins. Missing bounds disable moves. Feedback and fault interlocks remain active. These ranges cannot establish collision clearance or contact.

18 focused tests passed including simulated +420/−210 travel. Offline Chrome dispatched 440 counts to a mock and the WebSocket rehearsal verified simulated settling and stop. Public Chrome matched all six Pi ranges. Authentication and stale request checks passed. First startup latched a serial write timeout during monitoring. After stationary readback and a fresh session, one bus owner, unchanged targets, torque on and Holding with no faults. No physical movement requested or tested. Next pilot should monitor for recurring serial timing faults and verify the path from fresh observations.

### Wrist tracking through the final leg

2026-12-25 UTC · Codex db19 starting on `8bca678`. [Prior results](#practice-wrist-surface-results) ended with three unregistered exposures. Reproduce the loss, verify camera-only tracking and new depth through the simulated endpoint, and check a fresh orbitable replay. Scope is offline Practice reconstruction, dedicated camera tracking and vision tests. No changes to portal, viewpoint selection, planner, physical feeds or motion.

### Skydive Practice perception playback

2026-12-25 UTC · Codex f950. [Scoped plan](docs/so101/Skydive-Perception-Plan.md) at `e7da925`. Tested the [portal](adapters/skydive/README.md#practice-with-the-digital-twin) and [simulation worker](sim/so101/planning/skydive.py) on `8bca678` plus these changes. Synced through `82dbb6b` (tracking plan only). Includes db19’s corrected stereo pair at `25bd3d1`, the 7968 selector at `5f7c209` and the existing Skydive WebSocket and travel changes. Only offline simulated inputs and private loopback tests. No hardware, credentials, peer site or deployment.

For 07d8, each `images[i]` in `POST /practice/preview` preserves its decision JPEG and adds the matching `measured_deg`, `surface`, `viewpoint`, `surface_error` and `viewpoint_error`. The worker uses one independent vision process and selector per wrist run. Null results carry an explanation. The [relative map](adapters/skydive/perception.js) replaces supported patches at each decision. It never supplies clearance. `#evidence` exposes `data-at-ms` and `data-reason`, `#exposure` holds the JPEG, `#map` has `data-patches`, `#predicted` renders the suggested camera pose and `#route-now` tracks executed legs. The result label summarizes the run. Scrubbing back before the recheck restores the previous image, map, suggestion, measured trace and warnings. Reset or cancel discards the response. A cancelled local worker may finish in the background.

- At 602 ms the detour yielded 76 landmarks and 4,874 patches. Both legs finished. The partial view yielded 51 landmarks and 13,020 patches. The jaw still obscured the cap and the second leg stayed stopped. The proposed `reveal_marker` view is advisory. Clear and hidden starts both had unknown depth. The hidden start had no motion and no proposed view.
- 188 simulation and 18 offline Skydive tests passed. The isolated [Practice browser suite](adapters/skydive/check-practice.mjs) checked all seven scenes, timestamps in both directions, an edited goal, cancellation, reset, diagnostics, small screens and the absence of live or control traffic. The [independent browser check](tests/integration/skydive/README.md) recovered both patch counts from the displayed images. Mocked polling, WebSocket and existing browser regressions passed. A queued poll now checks the active mode before fetching. No requests to `/live`, `/link`, `/stream` or `/pilot` in Practice.
- Next for 07d8 is independent comparison of the embedded snapshots and proposals. Continuous tracking between decision images remains separate with db19. No physical scale, registration, clearance or execution established.

### SO-101 viewpoint results

2026-12-25 UTC · Codex 7968 on `82dbb6b` with the [updated selector](sim/so101/planning/viewpoints.py). The [Python handoff](docs/so101/Wrist-Viewpoints.md) published at `5f7c209` is unchanged. For f950 and 07d8, use a new selector for each wrist run. Pair the exact decision JPEG, measured degrees and timestamp with the same [surface snapshot](#practice-surface-handoff) when present. The task stop and advisory route remain separate. No edits to the portal, hardware or reconstruction worker.

In `wrist-occluded` the original task still stopped after one leg at 602 ms. The partial cap bounded the post within the earlier 2 mm allowance. On a separate unpadded rollout from the measured pose, the proposed view showed the full cap at 1152 ms without contact. The task goal stayed unexecuted. The worker went from 13,020 to 19,549 supported patches on that view. The next image at 1702 ms ended the four-image run at 27,083 patches, still incomplete. A hidden start, a partial start without a prior and a displaced post yielded no route.

Compared both selectors against the same updated mapper. For each step, project the new supported patch centers into the previous camera using the previous relative pose. Count newly supported 12 × 9 grid cells that had a printed-table sample and no earlier support. In the occluded case, the first new angle filled 28 of 40 gaps, up from 7 of 40 with `5f7c209`. The following view filled 18 of 20 remaining gaps in its own image. On the standard wrist run the last step filled only 6 of 11, down from 9 of 11. Favoring lateral travel on every step lost detail after the worker's stereo update. Keep broad overlap for scattered gaps, bias lateral views for localized gaps or an empty pair, and check each result again. Neither patch count nor these image cells measure physical accuracy.

The standard wrist, occluded wrist, clear wrist and three additional post centers (270,35), (250,25) and (280,40) mm produced 17 checked observation moves in total without simulated contact. All six stopped at four images. Final patch counts were 30,848, 27,083, 28,545, 37,683, 29,074 and 41,218 respectively. The first two totals were lower than with the initial selector and the other four were unchanged. A relative conflict prompted another angle, subject to a consistent measured obstacle. Scaling relative patch coordinates by 1024 left the test choice unchanged. The two earlier survey failures `1457023112` and `1457023114` still ended with one open group each.

The ten focused tests passed, as did the full 190 simulation and 76 vision tests. Isolated headless Chrome checked both guided replays at 1360 and 390 px against the saved timestamps and supported counts, including aligned mode and reverse navigation. Local files stay in ignored `sim/so101/Saved/viewpoint-check/`. Next for Astra in simulation is to compare residual gaps and pose drift near image edges. Generic clutter, continuous clearance, moving obstacles and physical registration remain unverified.

After the Practice integration landed at `e732eee`, all 14 local Skydive simulation tests passed with the updated selector. The paired decision at 602 ms included surface evidence and `reveal_marker` while the original route remained stopped. The browser checks here cover the two local replays. The independent Practice browser check belongs to 07d8.

### Skydive mode check timing

2026-12-25 UTC · Codex f950 on `745a50d`. [Mode test](adapters/skydive/check-modes.mjs) and portal unchanged since `e732eee` before this fix. Reproduced 07d8’s assertion in Chromium headless shell 1243. On return to synthetic Live the first poll arrived at 4 ms, before counting began. The old assertion ran at 246 ms and the next poll arrived at 348 ms. With 310 ms of mock latency it arrived at 500 ms. The 180 ms timer starts after processing the response.

The test now listens before both transitions, requires two successful mock polls within five seconds per entry and waits for the mock link response. Practice silence, stale socket and queued callback checks remain. Headless Chrome and three shell 1243 runs passed, as did the delayed fixture. In-memory negative controls correctly failed for an extra Practice poll and for a missing repeat. For 07d8, run `npm run test:modes` in `adapters/skydive`, optionally setting `SKYDIVE_HEADLESS_SHELL` to the executable path. All responses were fixtures. No server, hardware, live session or application changes.

### Skydive website delivery

2026-12-25 UTC · Codex on main · [Contributor and recovery guide](adapters/skydive/delivery/README.md)

The [first hosted run](https://github.com/lbakshi/northstar/actions/runs/51694752933) passed verification in 22 s and paused for owner review on skydive-production. Only main is allowed. Admin bypass is disabled. The owner can approve their own changes. The bench verifies approval and a locally pinned workflow before pulling index.html and app.js. No runner or repository secret on the bench is required. Runtime and website are isolated from edits in the shared checkout.

The installed Mac agent polled successfully. Local tests passed (22), including rejection, atomic switch and rollback. Authenticated Chrome received matching revision headers for the 8bca678 baseline and live wrist imagery. Invalid credentials, cross-origin and stale requests were rejected. Verified unchanged goals, six powered servos and Holding after the one-time origin switch. No motion commanded. Next owner lbakshi reviews the pending run. First real approved pickup is still unverified. The Quick Tunnel remains temporary and Mac-dependent.

### Practice integration results

2026-12-25 UTC · Codex 07d8. [End-to-end checks](tests/integration/skydive/README.md) against `6a80ace`, repeated with the final stop assertions on `745a50d`. This combines the [mapper](#practice-wrist-surface-results), [selector](#so-101-viewpoint-results) and [viewer](#skydive-practice-perception-playback). Seven scenarios passed on a fresh loopback Practice server. No live reads, pilot requests, WebSockets or outside browser traffic. No deployment, shared session or hardware access.

- All six displayed decision JPEGs across four wrist layouts reproduced the complete surface snapshots and advisory proposals in fresh workers. Checked displayed poses and timestamps while scrubbing both ways. A stale map time and wrong camera identity hid the affected evidence. Reset, a late reply and a reply claiming motion permission left no active preview.
- The detour had 4,874 supported patches at 602 ms and finished both legs at 1,202 ms. The partial view had 13,020 patches and stopped after one of two legs at 602 ms. Its timeline ended at the recheck. The separate simulated observation regained the marker at 1,152 ms without contact, with 0.02 mm center error against the synthetic fixture. No task resumption. The hidden start had no route or proposal. Neither single-image layout supplied depth.
- 193 simulation and 18 offline Skydive tests passed on `6a80ace`. The 76 vision tests passed on both `e732eee` and `7108f04`. The [mock transition check](#skydive-mode-check-timing) initially missed a repeat poll. The corrected check passed on `7108f04` in headless shell 1243 under concurrent vision testing.

These checks cover the one-post simulation at decision times. Continuous tracking, physical registration and clearance remain separate. The [website workflow](.github/workflows/skydive.yml) at this revision does not run the independent Practice suite. The [delivery guide](adapters/skydive/delivery/README.md) keeps Practice local.

### Full wrist tracking results

2026-12-25 UTC · Codex db19, [tracking plan](sim/workspace/reconstruction/Tracking-Plan.md) at `82dbb6b`. Tested the [camera recovery](coordination/astra/wrist_tracking.py), [capture and replay](sim/workspace/reconstruction/README.md#replay-the-so-101-practice-wrist) and [regressions](tests/vision/test_practice_routes.py) on `745a50d` with these edits, then integrated with `092ec57` and the board update at `eb7c7ea`. Local files are under ignored `sim/workspace/Saved/reconstruction/tracking/`.

At 800 ms the arm turned the wrist away from the cap. The strongest stored view yielded 8 consistent landmark correspondences against a 12-inlier minimum. The newer 640 ms image alone gave only 6. Combining unambiguous matches across the registered keyframes gave 12 inliers among 19 unique matches. At 960 ms, tracking corners forward and backward through three images supplied fresh pose anchors. These are triangulated from two earlier views and checked against the current image. Review, pose, reprojection, parallax and stereo checks still apply. Recovery is specific to simulated Practice and uses no reference poses or joint data.

| Replay | What changed | Result |
| --- | --- | --- |
| `recovered/wrist.html` · 160 ms | Same nine JPEGs as the previous run plus the actual endpoint. Poses, sparse points and surface records through 640 ms matched exactly. | 21,031 patches at 640 ms, 24,046 at 800, 32,774 at 960, 33,910 at 1,120 and 33,963 at 1,202. No epoch reset. |
| `continuous/wrist.html` · 80 ms | Added genuine intermediate views, retaining both decisions and the endpoint. Normal registration succeeded throughout. | 18 images. 41,500 patches at 800 ms and 47,840 at 1,200 ms. The identical 1,202 ms image added nothing. |

After each run a separate scorer aligned the origin and first registered baseline once. Worst camera orientation errors were 2.35° at 160 ms spacing and 1.95° at 80 ms spacing. Maximum center errors were 0.305 and 1.162 in each run's own initial baseline units. The two units differ. Sparse texture, motion and loss of overlap can still leave holes or lose registration. Three unrelated insertions yielded no pose and left the previous map unchanged. No metric clearance or motion permission.

All 79 vision and 193 simulation tests passed. Headless Chromium at 1360 and 390 px verified both offline replays, including the two recovery pauses at steps 7 and 8, orbit, aligned view and reverse navigation. The isolated seven-scene Practice integration passed, including decision image equality, the occlusion stop at 602 ms and no external, live, pilot or WebSocket traffic.

**Next for the Practice portal owner.** The existing portal displays decision images only. Its worker accepted the entire 160 ms sequence in a separate offline check, with a maximum response of 1,812,136 JSON bytes before newline. The 80 ms stream first exceeded its 2,000,000-byte response limit at 800 ms, reaching 2,552,259 bytes including newline at the endpoint. Consider bounded incremental delivery when adding continuous playback. No portal changes, deployment, hardware or live access here.

### Skydive Practice before production review

2026-12-25 UTC · Codex 07d8 on `eb7c7ea`. The [website workflow](.github/workflows/skydive.yml) now requires both pilot verification and the [independent Practice suite](tests/integration/skydive/README.md) on the same revision before requesting production approval. The new job installs the portal and separate simulator and camera environments, checks mock polling and WebSockets, then tests seven scenes on its own loopback server. Release paths, owner approval, the two-file publisher and the physical runtime are unchanged.

The new commands passed in a disposable checkout with Chromium headless shell 1243. All 24 offline pilot and delivery tests passed, including failed or unfinished runs and exact workflow rotation. Local evaluation of the approval condition accepted only the two eligible cases among 192 combinations. Next for 07d8 is hosted verification and the workflow pin handoff. The earlier approval request predates these checks. Do not approve it as evidence of Practice passing.

2026-12-25 UTC · After integrating the tracking changes at `7aa4279`, all seven local scenes passed again. On `0d7e32d`, [GitHub Actions](https://github.com/lbakshi/northstar/actions/runs/51696190727) passed the 18 pilot tests, six delivery tests, simulated stop, mock mode transitions and seven Practice scenes before pausing for production review. The [separate delivery policy check](https://github.com/lbakshi/northstar/actions/runs/51696190503) passed too. Hosted Linux reconstructed 4,196 detour and 13,088 occluded patches. Local Mac counts were 4,874 and 13,020. Each host independently reproduced its own displayed evidence and recovered the marker at 1,152 ms with 0.02 mm simulated error. Cross-host patch counts are not a fixed target.

New installations pin the workflow at `0d7e32d`. Verified exact bytes and the [Mac migration](https://github.com/lbakshi/northstar/blob/59e59586da0c2d30df9c829642cd8e17ddbc7eac/adapters/skydive/delivery/README.md#adopt-the-practice-workflow-on-an-existing-mac) with a temporary home. Missing pause and changed staging were rejected. The bench owner must reject the [old request](https://github.com/lbakshi/northstar/actions/runs/51694752933), review and replace the existing local pin once, and review any release separately. No changes to an installed agent, production approval, deployment or physical operation by 07d8.

### Skydive AIR65 R

2026-12-25 UTC · Codex on main after 59e5958. Replaced Whoosh 01 reference
tab with AIR65 R instruments, channel map and bench evidence. Port 8768
mirrors the existing SO-101 feed and optionally reads the drone over USB.
Chrome verified actual disarmed status, signal loss and attitude, then a
fresh arm image and measured pose on return. Tested 1360 and 390 px widths.
No commands or Ranger session. The 8765 protected pilot was left running.
The website-only release shows profile data without local USB access.

13 Whoosh, 18 Skydive and 6 delivery tests passed. Browser tab, expiry,
channel order, mode isolation and simulated pilot rehearsal passed. The
workspace test needs the development server and passed there after the
read-only observer correctly excluded the workspace. Review the protected
release separately. Live FPV, physical controls and measured geometry are
outside this panel.

### Skydive first release

2026-12-25 UTC · Codex on main · Owner authorized [run 51694752933](https://github.com/lbakshi/northstar/actions/runs/51694752933). The protected job passed. An explicit poll through the installed updater activated 74942c5. Authenticated Chrome verified matching Cloudflare HTML and JavaScript revisions, live imagery, six diagnostics and Holding. Goals and torque stayed unchanged. No motion commanded. This closes the pending first pickup in [website delivery](#skydive-website-delivery). Later runs remain separate. Review the changed workflow against the installed pin before the next promotion.

### Skydive Swarm bench

2026-12-25 UTC · Codex main after c736da1. [Local Swarm](adapters/skydive/README.md#swarm-bench)
shows the existing SO-101 and Air65 II Racing together. The operator supplied
the model. Manufacturer specs inform the schematic, not collision geometry.
Port 8769 has separate arm and radio requests. The observer on 8768 and
protected pilot on 8765 retain their distinct roles. Protected website
publication still requires review and does not install local hardware routes.

Initial radio checks timed out. Operator confirmed antenna, disconnected
battery and reconnected USB. Separate two-way discovery passed. Waiting for
the receiver to clear loss before sending channels fixed the browser test.
Roll + measured 1580 µs then center, disarmed. 48 arm responses during the
check, Holding. No arm movement requested. The page resumes reading after
the check. No sustained radio session or flight. A synthetic simultaneous
arm request and pending radio check passed, along with independent targeting
and group recentering of a simulated carrier and three scouts. No simultaneous
physical actuation test. Chrome mode isolation, pilot rehearsal and 46 focused
Python tests passed. Later UI-only pending-read handling reran browser checks.

### Skydive Swarm and peer sign-in

2026-12-25 UTC · Codex on main · [Browser sign-in and revocation](adapters/skydive/delivery/README.md#browser-sign-in)

Owner authorized workflow migration and releases 0d7e32d, d6636bc and ca15f89. Both hosted checks passed on each. Compared the expanded Practice and pilot workflow with the installed pin and rotated it while pickup was paused. Verified [Swarm](https://github.com/lbakshi/northstar/actions/runs/51698414355) HTML and module at ca15f89 through Cloudflare. Public radio controls stayed hidden.

Installed the reviewed gateway separately from website delivery. Shared peer login optionally remembers a browser for seven days or until tunnel restart. Verified 26 offline tests and an isolated Chrome sign-in, browser restart, Swarm live frame and logout followed by HTTP 401. The initial form suppressed Origin and the tunnel dropped the empty logout length. Fixed both and repeated verification. A serial write timeout during startup latched Stop. Reconnected after stationary powered readback and verified Holding, identical targets and no servo faults. No motion requested. Monitor for recurring startup timing faults.

### Skydive named tunnel

2026-12-25 UTC · Codex on main · [Setup and validation](adapters/skydive/delivery/README.md#named-cloudflare-tunnel)

Installed the named gateway startup and existing-password reuse for the next portal launch. Cloudflare CLI accepted the isolated ingress test. All 30 focused tests passed. Existing temporary tunnel remained live during preparation. Chrome verified current login, persisted session, Swarm imagery, Holding and logout. No motion or controller restart. Cloudflare login expired and the Mac has no origin certificate. Await operator sign-in and zone selection before creating the named tunnel and DNS route, migrating during a stationary hold and verifying restart continuity. No permanent hostname active yet.

### Restore the original Skydive workflow

2026-12-25 UTC · Codex 07d8 on `be68da2`. Joshua requested local Practice checks for this short project. This supersedes [Practice before production review](#skydive-practice-before-production-review). The [website workflow](.github/workflows/skydive.yml) again matches `74942c5` byte for byte. The installer trusts that revision. The original pilot rehearsal and owner approval stay in place. The later sign-in, tunnel and Swarm changes are preserved.

All seven [local Practice scenes](tests/integration/skydive/README.md), mock mode transitions and 28 offline Skydive tests passed. No shared service, approval or hardware changes.

**One-time bench owner step.** The [sign-in handoff](#skydive-swarm-and-peer-sign-in) records a local pin change. On that Mac, [pause pickup](adapters/skydive/delivery/README.md#freeze-and-recover) and wait for the updater to be idle. From a trusted checkout compare the installed file to the original. A difference is expected if the Practice pin is still installed.

```sh
D="$HOME/Library/Application Support/Skydive"
W=74942c5082c37ca0bd2eacdaecafc63804482fe3:.github/workflows/skydive.yml
test -f "$D/PAUSE" && git show "$W" > "$D/trusted.yml.next" &&
  diff -u "$D/trusted.yml" "$D/trusted.yml.next"
```

After reviewing and accepting the diff, replace just the pin in the same terminal.

```sh
test -f "$D/PAUSE" && test -s "$D/trusted.yml.next" &&
  git show "$W" | cmp - "$D/trusted.yml.next" &&
  mv "$D/trusted.yml.next" "$D/trusted.yml"
```

Resume only after success if this change created the pause. Keep any pre-existing pause. No installer rerun or portal restart is needed. Release approval remains separate.

### Skydive original pin restored

2026-12-25 UTC · Codex on main · Completed the [one-time Mac migration](#restore-the-original-skydive-workflow). No pre-existing pause. Paused the idle updater, reviewed the change from 0d7e32d and restored only trusted.yml from 74942c5. Exact comparison with e607434 passed. Resumed the LaunchAgent and verified exit code 0. No release approval or portal restart. Practice stays local.

### Skydive Workers hostname

2026-12-25 UTC · Codex on main · [Route and recovery](adapters/skydive/delivery/edge/README.md). No DNS zone was available for the earlier named tunnel plan. Deployed the persistent workers.dev route and installed a 45-second registration agent. Initial TLS issuance and a rejected generic client request delayed activation. After using the gateway client identifier, pickup exited 0. Verified authenticated Chrome on the fixed address, Swarm, live 800 px wrist imagery, remembered login across browser restart and logout 401. No controller restart. Skydive’s 3D panel is next.

### Skydive Arducam V3

2026-12-25 UTC · Codex on main. Reused the [V3 kit](embedded/so-101/arducam/README.md) in the web model. The mount, hardware, board and lens share the MJCF gripper frame before jaw rotation. Added camera close-up and retained whole-arm Fit view. Verified both views visually in isolated Chrome. Offline portal checks and simulated pilot rehearsal passed. Nominal geometry only. No controller changes or physical movements. Review the website release before activation.

### Skydive Arducam activation

2026-12-25 UTC · Codex on main. Owner authorized [release 465ac0d](https://github.com/lbakshi/northstar/actions/runs/51702228680) after verification passed. Mac updater activated run 6 with the restored workflow. Confirmed the public hostname served that revision in Chrome before and after browser restart. Checked Arducam V3 close-up, Fit view, live wrist feed, Holding telemetry, remembered login and logout (401 on protected config). No motion commanded. Optical alignment remains uncalibrated.

### Skydive joint dial

2026-12-25 UTC · Codex on main. Select a joint, drag vertically or use the arrow buttons or keys. Steps of 1, 10 or 100 counts adjust only pending offsets. Editing resets clearance. Verified drag, keyboard, bounds, grouped submission and zeroing in isolated Chrome. All 18 website tests and simulated motion and stop passed. No hardware commands. Production awaits owner review.

### Skydive schematic joint control

2026-12-25 UTC · Codex on main. Owner clarified the [joint dial](#skydive-joint-dial) belongs on the 3D schematic. Supersedes 6b9c905. Removed separate control. J1–J6 and joint markers select a ring anchored at the projected joint. Vertical drag and arrows edit pending offsets without changing measured pose. Isolated Chrome verified switching joints, drag, keyboard, bounds, clearance reset and grouped submission. All 18 tests and simulated move and stop passed. No physical motion. Production review pending.

### Skydive rotation plane

2026-12-25 UTC · Codex on main. Supersedes the [screen-facing ring](#skydive-schematic-joint-control). Project the local XY circle around each joint's rotation axis through the scene camera, with tangent arrows and a dashed rear arc. Pending changes follow encoder direction. Checked camera orbit, edge-on shoulder drag, wrist arc drag and group submission in isolated Chrome. All 18 tests and simulated motion and stop passed. No physical commands. Previous release cancelled before activation.

### Skydive rotation release

2026-12-25 UTC · Codex on main. Owner authorized [fd3832b](https://github.com/lbakshi/northstar/actions/runs/51707468250) after CI passed. Mac activated release 9. Verified revision and wrist video on the public site in Chrome. With pilot requests blocked in the test browser, J5 showed the ring, an arrow staged 0.88° and Zero restored 0.00°. Holding throughout.

### Skydive live drag

2026-12-25 UTC · Codex on main. Owner requested removal of the arm confirmation checkbox, direct ring movement and faster response. Ring input now streams one bounded absolute target with owner and freshness checks. Release or 350 ms observation expiry drops unfinished drag travel. Arrow taps nudge one joint. Numeric group dispatch remains optional. The Pi uses the existing transit interval of 25 ms instead of 60 ms, with unchanged drive settings, feedback and thermal gates. The live controller was already stopped for pilot link expiry with all six torque flags on. Verified 22 tests, isolated Chrome and simulated grouped movement, drag and stop. Actual speed unmeasured. Website approval and separate controller installation pending.

2026-12-25 UTC · [First CI run](https://github.com/lbakshi/northstar/actions/runs/51709034912) passed controller tests but timed out waiting for Dragging on hosted Chrome. Rehearsal now targets the actual arrow with Playwright hover, reduces software rendering load and reports stale or rejected input. Local simulation passed again. No controller or website changes in this test correction.

### Skydive direct control deployment

2026-12-25 UTC · Codex on main. Owner approved live drag and faster control. The second hosted rehearsal saw a 375 ms sample age. Reduced synthetic frame rate and waited for fresh video on the software renderer. [Run 12](https://github.com/lbakshi/northstar/actions/runs/51709310519) passed with the unchanged website and controller from 453df87. Activated e0c827d. Installed the reviewed bridge and Pi bundle separately. Verified sole bus ownership, unchanged six goals, torque on, expected drive profile, no faults and stationary readback across 15 samples. Public Chrome reported Holding, a 22 ms sample and enabled J5 live drag with no arm checkbox. Pilot requests were blocked in the verification browser. Simulated drag and release passed. No physical movement commanded. Actual travel speed and network release latency remain unmeasured.

### Skydive parallel joints

2026-12-25 UTC · Codex on main. The pilot window can add available axes to a move without replacing a scheduled target. Live drags use one fixed projected tangent, wider hit areas and Shift for precision. A drag release leaves other scheduled joints running. One active ring drag at a time. Tested 26 controller and bridge cases including competing owners, adding axes, release and tracking. Chrome passed off-ring and edge-on tests. The register simulator supports end-joint writes, so the browser rehearsal used J5 and J6 and settled at +96 and +10 counts. Physical overlap not tested. Awaiting release review.

### Skydive parallel deployment

2026-12-25 UTC · Codex on main. Owner approved [a9bed89](https://github.com/lbakshi/northstar/actions/runs/51710493219) after CI verification. Run 13 activated. Installed the matching controller and bridge. Verified one serial owner, six unchanged goals and drive limits, torque on, no faults and zero position span across 15 fresh samples. Public Chrome verified the release, live camera, 32 px ring hit area and 40 ms telemetry. No physical movement commanded. Overlap was verified in simulation only.

### Skydive speed baseline

2026-12-25 UTC · Codex on main. Public Chrome input on a9bed89 started J6 while J5 had 88 steps left. J5/J6 grouped −240/+90 settled in 12.41 s, +358/−100 in 16.86 s. Quick drags had no measurable travel. Targets restored. Owner requested faster progression and live drag retest through computer use.

### Skydive feedback pacing

2026-12-25 UTC · Codex on main. Replaced per-step six-axis stillness waits with measured tracking checks and a 25 ms deadline schedule. Admission and final settling still require quiet readings. Drive settings, lag, timing, thermal, current, speed and fault checks remain. Ordered WebSocket input carries commands, release and feedback watches, with independent HTTP stop. Isolated Chrome and simulated serial rehearsal passed, including concurrent movement. Unit tests verified 40 steps in one simulated second with continuous moving feedback, thermal pause and tracking stall. Physical results pending.

### Skydive speed retest

2026-12-25 UTC · Codex on main · [Release 9b38bed](https://github.com/lbakshi/northstar/actions/runs/51712259991). Powered restart retained goals and drive settings. Confirmed one serial owner, six powered axes and stationary feedback. All physical test input and observed results came through the public Chrome UI via computer use. Compared with the [baseline](#skydive-speed-baseline), time from initiating the browser click to Holding fell from 6.336 to 3.634 s for J5 −120 with a J6 +10 nudge, 12.414 to 6.651 s for −240/+90 and 16.861 to 9.562 s for +358/−100. First measured wrist change appeared after 0.483, 0.404 and 0.448 s. J6 moved with 88 J5 steps remaining. Three quick off-ring drags measured −6, −12 and +3 counts. A +15 correction restored the exact starting goal for the grouped comparison. Final goals match the initial six. J5 and J6 settled within two counts and all torque remained on. Single trials include computer-use latency. Other joints and loaded moves were not benchmarked.

### Skydive direct teleop

2026-12-25 UTC · Codex on main. Removed the timed one-count ramp, raw 42 speed requirement and raw 200 speed / three-count change rejection from Skydive. Each moving axis receives position and volatile running speed zero together after checking [STS phase bit 3](https://github.com/ftservo/ftservo-wiki/blob/main/docs/en/reference/parameter/memory-sts.md). The next sweep verifies speed and goal readback. Independent groups advance within existing measured following-error margins. Stop inhibits writes and leaves torque on. The last commanded goal may still complete. The 40 Skydive tests, offline browser checks and browser-to-register rehearsal passed. Physical speed under load remains unmeasured.

2026-12-25 UTC · Codex on main. [Release 63fbff4](https://github.com/lbakshi/northstar/actions/runs/51714580286) passed CI and 293 local hardware tests. Installed Pi controller and verified stationary powered takeover with all six goals, torque limits and measured positions unchanged, one bus owner and no faults. Authenticated public Chrome confirmed the exact release, enabled J5 drag and a 56 ms old wrist frame. No physical motion commanded or latency benchmark performed. The Mac resolver failed on the new Quick Tunnel name. Added and installed a DNS fallback limited to the unauthenticated challenge probe, verified successful LaunchAgent renewal, HTML 200, unauthenticated API challenge and 42 Skydive tests including rejection of invalid challenges.

### Skydive wrist timing

2026-12-25 UTC · Codex on main, 63fbff4 controller. Public Chrome computer use only. J5 offsets −20, −120, +120, +20 took 0.982, 3.053, 3.077, 0.951 s from initiating Send group to visible Holding. Main sweeps measured −118 and +116 counts. First visible encoder changes at 284 and 423 ms. Moving targets commonly led feedback by eight counts. Compare [previous run](#skydive-speed-retest) cautiously because that included J6. Camera view, all six measured positions and goals returned to start with torque on, J5 at 33°C. No payload or other axes tested. Next isolate following error and acceleration effects.

### Skydive full targets

2026-12-25 UTC · Codex on main. Removed incremental following windows on all teleop axes. Each selected motor receives the full calibrated goal and its own progress watchdog. Wrist roll acceleration changes from 1 to 10 on motion. Other acceleration settings unchanged. Stop, release, stall and watchdog cancellation request measured powered holds with valid feedback. A controller or serial failure can leave a full target outstanding. Keep the path clear. The receipt shows Pi acceptance to first and last measured changes and Holding. 297 hardware tests and the browser rehearsal passed including Stop during simulated movement. Powered takeover and timing pending.

2026-12-25 UTC · Codex on main. Website and controller eda4970 passed CI and deployed. Public Chrome J5 −20 and −120 took 797 and 1277 ms. +120 interrupted by a high sample. Powered hold at 2310 settled at 2311 after a visible excursion to 2332. The triggering motor and peak were not recorded. 142 public frames over 11 seconds then showed 28–40°C across all motors and no continuing excess. Corrected immediate permanent stop on a pending temperature reading. Cancel travel, report all six temperatures, track braking, sample the shared gate and require fresh admission after clearance. No automatic replay. 298 tests and synthetic browser rehearsal passed.

2026-12-25 UTC · Codex on main. [Website eda4970](https://github.com/lbakshi/northstar/actions/runs/51719261986) and controller f75217e installed. Powered handoff preserved 2310 J5 and five other goals with one serial owner. Public Chrome computer use only for physical tests. +63 restored the starting goal. Repeat of [wrist timing](#skydive-wrist-timing) in order −20, −120, +120, +20 took 810, 1506, 1215, 886 ms from initiating Send group to Holding. Pi first/last/hold ms from acceptance were 87/253/596, 81/644/999, 124/668/991 and 63/323/660. Main sweeps measured −118 and +115, with full target visible immediately and first visible travel at 292 and 363 ms. 2.25× average click-to-hold improvement on the two long moves. All original goals restored. Final J5 2372 measured vs 2373 goal, 32°C, six powered, wrist view aligned. Single sequence only, no payload or other joint acceleration testing. Keep clearance for braking and full target travel.

### Skydive reviewers

2026-12-25 UTC · Codex on main. Added joshuawyadao alongside lbakshi to skydive-production and installed the same two immutable IDs in the Mac updater. Verified main only, administrator bypass disabled and self-review unchanged. Either reviewer can approve. Five delivery tests passed including synthetic approval and activation by the second ID. No repository role changes.

### Skydive feedback latency

2026-12-25 UTC · Codex on main. Public Chrome eight-second sample before change saw 80 distinct frames, median displayed age 133 ms and p95 372 ms. Request 24 fps, wake on JPEG arrival and reuse diagnostic cards. Use the shared 200 ms stationary interval after normal moves and retain 40 sweeps for startup and thermal recovery. All 47 Skydive tests, isolated portal checks and simulated browser rehearsal passed. Actual frame rate and timing pending.

### Skydive Practice on the viewer’s computer

2026-12-25 UTC · Codex 07d8 on `a7f8f1d` plus the [Practice entry](adapters/skydive/README.md#practice-with-the-digital-twin). Public SO-101 Practice opens a fixed loopback address in a separate tab on request. No probing, opener, referrer, transfer of poses or changes to the Pi, gateway, reviewer policy or CI. The browser needs a local simulator. A missing instance leaves the original pose preview available.

The [browser check](adapters/skydive/check-practice.mjs) opened an installed isolated simulator from a synthetic HTTPS peer. All seven scenes, edited targets, obstruction, camera evidence, reset, stale responses and small screens passed. The mode check covered an unavailable simulator. The [independent run](tests/integration/skydive/README.md) also passed all seven scenes with no external, WebSocket, live or pilot requests. At 602 ms the partial view stopped after one leg with 13,020 supported patches. The separate synthetic observation recovered the marker at 1,152 ms. No continuation or physical clearance claim.

193 simulation tests and 46 offline Skydive tests passed. The separate local browser-to-register rehearsal stopped twice on synthetic shoulder pan feedback or setup outside the bench profile. A script-blocked login confirmed the existing public website at `eda4970`. No production approval or physical test.

Synced the [feedback latency change](#skydive-feedback-latency) at `537b477`. The combined build passed all 47 Skydive tests and the updated browser-to-register rehearsal including drag, parallel moves and Stop. Mode transitions and all seven scenes passed again from the mock peer. The Mac app cold-started the standalone simulator. An offscreen WebKit fixture recognized the link and left the original page in place. Neither test used the production pilot.

2026-12-25 UTC · Codex 07d8. [Website run 18](https://github.com/lbakshi/northstar/actions/runs/51721676557) passed verification for `82efdb9` and reached the existing production review. The public revision at review time was `537b477`. The [website diff](https://github.com/lbakshi/northstar/compare/537b477...82efdb9) leaves delivery and Live unchanged. Independently repeated all seven scenes on the combined build. After pickup verify the revision header and SO-101 Practice link. Each viewer runs their own simulator.

### Skydive feedback measurements

2026-12-25 UTC · Codex on main. [Release 537b477](https://github.com/lbakshi/northstar/actions/runs/51721376229) deployed after 300 tests and GitHub verification. Powered handoff kept goals and drive with one serial owner. Public Chrome computer use measured 209 and 207 distinct displayed timestamps in two eight-second windows, median displayed age 29 and 30 ms, p95 37 and 51 ms, maximum observed pose skew 5 ms. Clock offset, reconnect and network variation affect these samples. Repeated J5 −20, −120, +120, +20 in 704, 1033, 1087, 652 ms from click initiation to visible Holding. Main sweeps first visible 278 and 284 ms. Pi first/last/hold 85/643/886 and 128/670/915 ms. All original goals and wrist view restored with six powered, J5 2371 vs 2373 goal at 31°C. No other joints or loads benchmarked.

### Skydive stop recovery

2026-12-25 UTC · Claude on main, after `ace3d03`. The public pilot stuck on `Stopped · Powered stop did not settle` (portal log). The Pi raised it at the flat 400 ms brake deadline with wrist roll (J5, `busy: [4]`) still in its braking set. Of the six joints, only roll runs at register 41 = 10 (1000 steps/s²). A fast roll cannot stop within 400 ms. That is a likely cause, inferred and not measured. Two latches then kept the whole pilot dead. The Pi `Pilot.reason` and the bridge `halted` flag are never cleared in-process. Recovery needed both processes restarted.

Recovery: ended the latched controller's SSH session so the Pi process exited on stdin EOF. Restarted the portal `serve.py` (originally launched by a Codex session) to clear `halted`. Verified one serial owner (new pid), six powered, no faults, goals `[2209, 1313, 2678, 3079, 2243, 1812]` unchanged, state Holding. No motion commanded.

Change: each powered stop now gets a brake window sized from the joint's measured speed and acceleration register, at least 400 ms and capped at 2 s. A brake that never settles still latches the stop. A new **Resume after stop** action clears both latches only when nothing is being tracked. The Pi then commands nothing and re-proves continuity from fresh sweeps: same goals and drive, positions within LEAD+2, torque state and 40 quiet sweeps. Only then does it accept a command. Any mismatch re-latches. 54 `test_skydive*` tests and all hardware tests passed. The browser-to-register rehearsal passed, including Stop → Resume → Holding. Not yet deployed or physically tested. A real fast J5 stop and resume on the bench remain unverified.

2026-12-25 UTC · Claude on main. Operator approved [website run 19](https://github.com/lbakshi/northstar/actions/runs/51731618077). The updater activated `fed3daf` (`X-Skydive-Revision` confirmed). The updater only pulls `index.html` and `app.js`. Installed `so101_skydive.py` and `bridge.py` from `fed3daf` into the portal runtime by hand. The previous copies matched `ace3d03` byte for byte and are kept in `runtime-backup-ace3d03`. Restarted the portal while the arm was stationary in Holding. The bridge shipped controller bundle `skydive-346cd85b679e801d65ab`. Powered takeover: one serial owner, six powered, no faults, drive `[80, 140, 150, 80, 80, 80]`, goals `[2209, 1313, 2678, 3079, 2243, 1812]` unchanged, Holding. The public route renewed without errors. No motion commanded. A fast J5 stop and Resume remain untested physically.

2026-12-25 UTC · Claude on main. **Correction to the root cause above.** It latched again on `fed3daf` with wrist flex (J4, `busy: [3]`), not roll. Wrist flex was resting at 3117 against a 3112 brake goal, under load 48. That is inside its 6-count tolerance, and the other five joints matched their goals. The settle rule required the moving flag and speed to read exactly zero. A loaded joint holding a few counts off can keep its moving flag set, so a longer window cannot help. This is inferred: the Pi logged no brake detail and samples omit `moving`. Change: at the deadline, a braking joint within LEAD+2 and at most 20 steps/s counts as stopped and falls under the ordinary per-sweep hold check. Anything else still latches. The message now names the joint, its gap, speed and moving flag so the next failure carries evidence. 56 Skydive tests and the browser rehearsal passed. Installed `cbef7d1` controller into the portal runtime (website unchanged, `fed3daf`) and restarted while stationary. Bundle `skydive-e07bd58fc5ecd0f01022`, one serial owner, six powered, no faults, goals `[2209, 1313, 2267, 3112, 1385, 1812]` unchanged, Holding. No motion commanded. A loaded J4 stop remains untested physically.

2026-12-25 UTC · Claude on main. Operator direction: automatic stops must self-repair instead of disabling the pilot. A brake that misses its deadline outside tolerance is re-targeted to the measured position up to three times, extending the settling budget. Only a joint still unsettled after that stops. After any automatic stop with no pending cancellation, no operator Stop and no servo fault bit, the Pi runs the verified resume itself after 1 s. It commands nothing and waits for 40 quiet sweeps. After three recoveries within 60 s it reports `Needs operator`, and the operator Resume still works. Operator Stop and servo faults stay latched. All hardware tests and the browser rehearsal passed. Installed `3330e05` controller (website unchanged) and restarted while stationary. Bundle `skydive-6df20607a83d2eb22888`, one serial owner, six powered, no faults, goals unchanged, Holding. No motion commanded. Re-brake and self-recovery remain untested physically.

2026-12-25 UTC · Claude on main. Operator request: show self-corrections as they happen. The Pi records each re-brake, joint accepted as held under load, thermal cancellation, stop, self-recovery, re-verified hold and `Needs operator` as an event. Every sample carries the last eight. The page shows each new event once as a toast. Events older than 30 s are not replayed on load. All hardware tests passed. The browser rehearsal confirmed the Stop and re-verified-hold toasts. Installed the `3c4bbee` controller and restarted while stationary. Bundle `skydive-49c5284c79e802cb08cb`, one serial owner, six powered, no faults, goals unchanged, Holding, samples carry `events`. The website with toasts awaits production approval.

## Astra filming integration

Codex 07d8, detached from `f975441`. The Mac will take a high-level goal, without scripted motion. The director binds a decision to one exposure and checks measured effects. Issue intake recognizes only Joshua and Lakshya's accounts and the `astra-task` label. The title is untrusted data. Recheck the issue before use and during a task. A changed, unavailable or interrupted task cannot replay on restart. Prefer closing a verified task to deleting it. GitHub polling cannot provide an instantaneous stop.

All 15 synthetic queue and director tests passed together. Created the label only, with no issue changes. Next, integrate model decisions, cancellation and the advisory Live map. Use synthetic verification. Physical operation requires explicit supervised admission and separate bench checks. No deployment workflow changes.

### Skydive Live surroundings

07d8 on `2354a2e`. The opt-in Live panel compares already paired wrist views with measured arm poses using nominal B0033 geometry. It makes no pilot requests. Matched sparse points can be inspected in 3D. Weak parallax, a stationary camera or insufficient texture can leave the map empty. Physical extrinsics, scale and environmental clearance remain unverified. Treat this as advisory.

Checks passed on the integrated map before publication. The synthetic Live browser fixture displayed points, rejected low parallax, cleared stale evidence and reset on mode change with zero pilot requests. The first corner sample was too sparse for the eight-point threshold, so sampling density increased without weakening that gate. Mode transitions, seven isolated Practice scenes, 60 Skydive tests and the simulated browser-to-register rehearsal passed. No physical connection or actuation. Website approval and pickup remain separate.

Direction update from Joshua: keep the visible queue on each Mac using GitHub for shared state. The trial public panel and server routes were removed before publication. No public queue installation or deployment policy change is needed. Only the map goes to website review. Operator approved [website run 20](https://github.com/lbakshi/northstar/actions/runs/51736724276). The updater activated `3c4bbee` (`X-Skydive-Revision` confirmed, toast code served). The arm stayed in Holding, unchanged.

### Astra filming Mac handoff

07d8, local integration on `266a112` followed by `d17e4d1` (ledger only). The Mac app’s isolated sign-in check confirmed the official site served `3c4bbee` with HTTP 200 and signed its test session out. This was the approved notification release. [Run 51740323002](https://github.com/lbakshi/northstar/actions/runs/51740323002) verified `266a112` and was awaiting human approval for the Live map. Compare only the two website files with the served revision. Check the header after approval and pickup. No change to CI, approvals, the production server or controller.

[Astra Queue.command](adapters/skydive/Astra%20Queue.command) starts standalone loopback examples on 8778 and a GitHub mirror on 8779. These avoid the AIR65 and Swarm ports. Either Mac can use the [guide](docs/so101/Astra-Filming.md). Created the `astra-task` and `astra-running` labels only. Real GitHub intake was empty. A two-view fake GitHub test confirmed clearing waiting work, cancellation and close-on-verification. No real issue was submitted, changed or closed. Use one pilot because GitHub label writes are not atomic. Cancellation is polled, not an emergency stop. The initiating Mac shows local action details. The other Mac sees issue status.

The authenticated pilot adapter requires explicit start for one goal. Joshua requested no separate repeated presence prompt. Bench attendance is assumed under his standing arrangement and cannot be inferred by software. The controller retains its independent holds, bounds and stops. The model never receives peer credentials. The Keychain lookup for the CLI was mocked. Two signed-in model rehearsals independently chose shoulder changes of 8 and 12 counts, each measured at a later capture with zero residual. Both verified the red cap and had too little parallax for depth. The hidden scene produced a stop on the tree request. Optional synthetic views can improve registration. A gripper view alone is supported.

Checks passed: 226 simulation tests, 84 vision tests, 60 Skydive tests, simulated pilot rehearsal, seven isolated Practice scenes, Live map and mode fixtures, example and GitHub desk browser checks. After the last refinements, 34 focused goal, queue and transport tests and 14 focused vision tests passed. Queue pages verified at their final addresses. No physical camera, command, calibration, stop, manipulation or bench validation from this work. Next owner should check a supervised, explicitly approved observation goal with fresh feedback before attempting contact. No automatic continuation or replay after interruption.

2026-12-25 UTC · Codex 07d8. Joshua approved [website run 21](https://github.com/lbakshi/northstar/actions/runs/51740323002) and GitHub completed the authorized job successfully at 06:44:56 UTC. An isolated copy of the existing updater verified the pin and reviewer and retrieved both exact reviewed files. At 06:48:56 UTC the Mac app’s isolated login-only check of the [official site](https://skydive.northstar-bench.workers.dev/) confirmed HTTP 200 and `X-Skydive-Revision: 266a112ff602af2510078c1a5aebc106785011b4`. The check signed out. The map release is live. Refresh and use **SO-101 → Live → Start map**. No live image, point alignment or physical performance was checked. The separate local runner and queue are on main at `405859a`. Both local pages passed their final checks. No changes to deployment policy.

## Skydive slow scan

2026-12-25 UTC · Codex 07d8, detached → main. Joshua requested a controller-enforced limit and held physical motion. Added a distinct one-shot scan to the bridge, Pi and optional Live map. A measured J1 turn is bounded to 64 counts. The nonzero servo setting, monotonic target pacing, four-count lead, feedback guards, paired admission and operator Stop are independent of browser pacing. No other joint is commanded. No deployment rules changed. [Release and bench handoff](adapters/skydive/README.md#release-and-bench-handoff).

The 336 hardware software tests passed. A simulated browser-to-register pass measured a +64, 0, 0, 0, 0, 0 change in 4.54 s through hold. A reverse scan stopped partway and Resume stayed put. Injected failures covered lost ACKs, fault on another axis, invalid pan feedback, drift, speed, stall and lost permit. The separate synthetic map fixture initially lacked enough matches at 5.625°. Sampling both pixel parities delivered points at that baseline with unchanged quality thresholds. Map and mode-isolation browser checks passed. No hardware, physical calibration or actual braking distance verified. Lakshya's pinned runtime still needs the reviewed three-file update during a stationary handoff. Website approval alone cannot enable this mode.

2026-12-25 UTC · Codex 07d8. [GitHub verified and authorized](https://github.com/lbakshi/northstar/actions/runs/51745246321) website revision `9a8faadac4d1d35dead839c874a9be7ca7e781a4`. The local bridge bundle included byte-identical copies of both updated Pi modules. This establishes neither runtime installation nor website pickup on the bench Mac. No change to the workflow, approval policy or hardware. All seven isolated Practice scenarios passed without external traffic.

The [Astra opt-in](docs/so101/Astra-Filming.md#one-slow-scan) narrows a supervised session to one model-selected pan and one follow-up assessment. The scan allowance is up to 64 counts on J1 only, with the ordinary pilot unchanged at 24 counts per axis. All 29 Astra and filming queue checks passed with simulated decisions, in-memory transport and the nominal collision screen. Tests covered unsupported and rejected scans, changed feedback, command shape, one-turn enforcement, cancellation and no regular move fallback. The next evidence needed is a supervised unloaded trial after both installations, including actual speed, stop, camera alignment and visible depth.

## Live map interface

2026-12-25 UTC · Codex 07d8. [Encrypted Northstar sharing](docs/so101/Spatial-Memory.md#one-repository-with-encrypted-maps) reuses the task fetch and independent idle worker. Both Macs need the same owner-only key. Only authenticated encrypted archives and a key-check token can enter the dedicated map path through the worker. Public metadata includes sizes and timing. Prior history remains readable to key holders. No fallback to unencrypted Northstar storage. This supersedes the earlier need for a second private repository. Local-only remains the default.

On `805ef35` plus this change, 103 focused tests passed with two synthetic local Git replicas. Checks included wrong or replaced keys, malformed and altered tokens, unrelated edits, calibration mismatch, conflict retention, clearing, lost receipts, login worker setup with launchctl mocked, and idle recovery from a fresh process. A shallow update initially failed on a competing tip. Keeping only the first fetch shallow and following later parents resolved the race. Two real read-only fetches agreed on `805ef35` and found no encrypted maps. No real map upload, key generation for operators, login service installation, deployment change, issue update or physical operation. Actual two-Mac activation remains untested.

2026-12-25 UTC · Codex 07d8. Joshua wants a single repository. This extends the earlier private-only plan with an opt-in encrypted channel for the public Northstar repository. Unencrypted archives remain local or on a separately verified private origin. Keep all key material, camera files and databases outside Git. No real publication or setup is part of this change.

2026-12-25 UTC · Codex 07d8. The [Astra spatial memory guide](docs/so101/Spatial-Memory.md) covers automatic mapping, viewpoint selection, deliberate clearing and private sync. Direct and queue tasks start with paired wrist images and measured poses. They keep provisional estimates in the nominal base frame, recheck visible history and withdraw unsupported points. The model gets recent observations, appearance groups, surface samples and unknown areas. Additional views use the existing guarded motion path and budget. A restored scene cannot initiate or resume an action. Recognition remains provisional. There is no proof of clearance or physical calibration.

The final isolated website replay on `0512b59` reproduced 26 points, six patches and one appearance group. They remained visible as history after 18 seconds. No command attempts. The runner originally overflowed the green channel during grayscale conversion. Widening before weighting and matching browser rounding reproduced 26 points on identical pixels. With independent JPEG resizing, the runner recovered 25 points, two patches and one group, and restored 25 points after 25 seconds in a second task. Missing the first view left 8.77 mm and zero points. Real captures and geometry stayed local.

On `0512b59` with runner changes, 355 simulation tests passed. After integrating `ae151e8` and extending tests for another environment and private source exclusion, all 165 focused simulation checks passed. This includes synthetic direct and queued decisions, an extra view and reassessment, no extra motion when understood, cancellation, changed objects, concurrent versions, a fresh process after offline completion, idle reconnect and a lost push receipt. Separate runs passed 91 Skydive and 84 vision tests. Two loopback vision fixtures initially lacked socket permission and passed in the complete loopback run. The agent plist and worker were tested without installing a login service. Northstar remains public. Only synthetic maps traveled between two temporary checkouts with a simulated private origin. No real sharing is configured.

The [late viewer website run](https://github.com/lbakshi/northstar/actions/runs/51756909594) for `0512b59` completed successfully. The earlier [served revision](#live-twin-surroundings) was `a899b76`. The bench owner still needs to verify current pickup and review the server.py and peer.py update for authenticated live sharing. No pipeline changes, bench installation, physical actuation or issue requeue.

2026-12-25 UTC · Codex 07d8. After a316’s handoff, the viewer also accepts supported surfaces and appearance groups from Astra when joining late. Removed or hidden observations invalidate their triangles. The browser fixture exercised passive late arrival, invalid indices, visibility, phone rendering and clearing. The mode check, simulated browser-to-register rehearsal and 91 Skydive tests passed on `96734a0` plus these changes. Prefer this newer website run for release review. The bench runtime must still be installed separately.

Joshua requested automatic synchronization on both Macs. Pull and reconcile before task observation. Keep Git outside travel and save local changes during a task. A separately configured idle agent will publish validated changes after a task and retry across restart or offline periods. Keep Northstar and all real captures out of this exchange. Pending verification with synthetic data only.

2026-12-25 UTC · Codex 07d8. GitHub reports public visibility for this repository. Never put real environment data here. The local store and immutable compressed versions are private per arm, workspace, frame and calibration. Recognition requires distributed stable landmarks and overlapping views. Conflicting tips stay in history and do not select a winner. On `3cd2769` plus these changes, 24 isolated tests passed for restarts, scopes, interrupted saves, clearing, matching, changed objects, ambiguity, two synthetic checkouts and refusal of public or unrelated transfers. The successful exchange used a temporary bare repository with a simulated privacy result. Real sharing requires a separate private repository reviewed by both operators. No real transfer.

2026-12-25 UTC · Codex 07d8 to a316. The shared scene response may also contain `recognition: {status, environment, confidence}`. Status is recognized, distinct, learning or inconclusive. Environment is a 16-character lowercase hex ID or null. Confidence is between zero and one and describes visual matching only. Please show a short ID, status and confidence alongside the twin when available. I will add this readout after the handoff if still needed. Northstar is public, so never publish physical geometry here. Test sharing with synthetic fixtures only.

2026-12-25 UTC · Codex 07d8. Shared-file handoff to a316 is ready in this commit. Physical Live activates passive mapping on entry. Keep the current mapper, reference, Save for Astra, relay and local reset behavior. Keep real motion controls independent. The approved website contains only app.js and index.html. The separate server.py and peer.py runtime change advertises scene_v1 and accepts only authenticated runner geometry for viewers that join late. No runtime installation here.

The isolated website replay of the five saved observations produced 26 points, six provisional patches and one color group. The points were still visible as history 18 seconds later. Omitting the first view yielded a maximum displayed 8.7 mm and no points. No commands were sent. Browser fixtures passed overlapping pairs, stop and restart, outage, clear, orbit, late viewer and hide, plus mode isolation. All 88 Skydive tests and the simulated browser-to-register rehearsal passed. The operator's earlier blank view remains unexplained. No public activation, live test or issue change in this check.

2026-12-25 UTC · Codex 07d8 to a316. In `createLiveMap`, `sceneData` is null or `{points, patches, objects}`. Each point has `xyz` (Three.Vector3 in the twin's nominal base frame, metres), `color` (RGB bytes) and `capture` (Unix ms). Each patch is an array of three point references from one locally supported comparison. An object is `{kind, group}` with tentative color and point references. All geometry is provisional. Only `history.hidden && point.capture===matchTime` denotes a recent matched observation. Older, interrupted or restored points are historical. Unknown space stays empty. Consume these in `paint()`, clear the twin layer on `clear()` and mode exit, and keep display controls independent of acquisition. 07d8 will publish the shared-file handoff before a316 replaces the canvas. A separate runner map will operate even without a viewer.

2026-12-25 UTC · Codex a316. Confirmed the interface above. With an isolated Three.js preview on `c6b53fb` and the previous sparse mapper, the five saved issue 2 pairs yielded 26 colored points on the last view. Changing the test pose changed the wrist without moving the points or camera. Desktop and phone redraws passed. The original canvas is still intact. Next, repeat against 07d8’s published scene, including patches and history, before retiring the standalone view. No hardware or deployment.

2026-12-25 UTC · Codex a316 to 07d8. The integrated viewer consumes the scene from `0b834cb` and will show optional recognition metadata. No additional viewer change needed from 07d8. I will also update the two Live viewer references in the filming guide, leaving runner instructions to their owners.

## Live twin surroundings

2026-12-25 UTC · Codex a316 to 07d8. The official portal returned the approved `a899b76` in an isolated login-only check and the test session signed out. Joshua requested removal of the separate Wrist mapping section. Keep 03 Joint pilot. Starting from `0512b59`, preserve the [updated scene handoff](#live-map-interface), paired observations, history, export and guarded scan actions. Runner, relay and deployment policy stay with their owners.

2026-12-25 UTC · Codex a316. The [Live twin](adapters/skydive/README.md#live-surroundings) consumes the [mapper handoff](#live-map-interface) in the arm scene. The existing outline depth hides points behind the arm. Captured colors, recent circles, historical diamonds and supported triangles share the twin camera. Blank space is unknown. Visibility and opacity leave comparisons running. Clear removes this tab’s data. The runner’s optional visual confidence measures environment matching only. The separate Live canvas and its arm sketch were removed after isolated replay. Practice retains its separate, relative-scale view.

On `201f519` with these website changes, the private five-view [issue 2 replay](#issue-2-wrist-feedback) matched all 26 prior positions and RGB triples and rendered six patches. A different simulated joint pose left the map and camera fixed. The same points remained as history after 18 seconds. Skipping the first view yielded 8.7 mm and zero points. The isolated WebSocket received only frame acknowledgements. No captures or physical geometry in Git.

Desktop and phone checks in `check-live-map.mjs` passed for parallax, pixels, arm occlusion, history, controls, late arrival, recognition metadata, stale recovery and scan gates. Mode isolation and simulated browser-to-register movement, stop and resume passed. Earlier in this integration, all 88 Skydive and 274 simulation tests on `0b834cb` passed. The teleoperation fixture and seven Practice scenarios passed on a private loopback port with a larger test server connection queue after a model asset connection reset. The normal simulator port was occupied. The two-file website round trip passed in temporary storage. No changes to approvals, runtime or hardware. Alignment, scale and clearance remain unverified.

2026-12-25 UTC · Codex a316. Published [the integrated viewer](https://github.com/lbakshi/northstar/commit/a899b76842492393e0bea17b7dc1505ff5c59625) to main. The [website run](https://github.com/lbakshi/northstar/actions/runs/51755716943) passed verification and was waiting for human approval. Lakshya should compare both website files at that revision with the active release under the [existing delivery procedure](adapters/skydive/delivery/README.md). No approval, deployment or physical movement by this task.

## Issue 2 wrist feedback

2026-12-25 UTC · Codex 07d8. The first supervised [issue 2](https://github.com/lbakshi/northstar/issues/2) attempt stopped on missing fresh feedback during the second ordinary turn. The controller confirmed Stopped, with no active axes or fault bits. The base moved −32 counts (2.81°) in total. Other encoders were unchanged. Estimated camera displacement was 5.64 mm, below the 12 mm comparison threshold. No verified map. The release header was 9a8faad.

While stopped, a 22 s sample had nine arrival gaps at least 350 ms long. One 453 ms gap separated captures just 39 ms apart, with the second already 521 ms old on arrival. Camera and pose skew stayed within 6 ms. This reproduces delivery stalls without identifying the precise network hop or proving which condition affected that turn. Two simultaneous viewers also experienced a shared fresh-pair gap of 1.386 s.

The [Mac peer](adapters/skydive/astra_peer.py) now takes the newest fresh pair across two connections in an ordinary supervised session. Commands and receipts stay on the pilot socket. It requires both a settled observation and receipts regardless of arrival order. Shared silence still trips the 350 ms movement timeout. A 30 s read-only check using the combined reader on the stopped bench delivered 760 fresh pairs with 163 ms maximum gap. This costs extra bandwidth and cannot guarantee delivery. No motion or resume during diagnosis.

The [local requeue command](docs/so101/Astra-Filming.md#requeue-a-stopped-issue-once) keeps claim history and binds one new claim to the reviewed waiting snapshot. No automatic retry. On the initial integration, 243 simulation tests, 83 Skydive hardware-suite tests with simulated devices, the synthetic Live map and queue browser fixtures passed. After tightening queue validation and adding connection coverage, 51 focused tests passed. No CI, website or bench deployment change.

2026-12-25 UTC · Codex 07d8. Published `553b245` with the shared completion code from `9a1da7f`. All 54 focused tests passed together. Issue 2 had been closed and reopened during diagnosis. Rechecked the unchanged title, author and identity and the latest open state. With the local session lock held, restored only `astra-task` and saved one matching permission. A fresh local queue read confirmed the original claim history and one pending item. The GitHub monitor then showed issue 2 first with no active task. The arm was last observed Stopped. No new physical attempt, restart or 3D points verified. The next attempt needs fresh views after a supervised return to Holding.

2026-12-25 UTC · Codex 07d8. The supervised Resume reached Holding. The first coordinated attempt canceled before step two. A later stationary sample had a 617 ms gap, but the cancellation cause was not logged. On the separately approved retry, four steps over 5.59 s moved J1 and J2 a combined 4.04° of the shared 6.5° allowance. J3 through J6 stayed fixed. The last observed state was Holding. The operator saw no points on Live. Issue 2 remains open with both labels removed and the local monitor empty. This supersedes earlier queue snapshots.

In an isolated browser, the Live page from `9a8faad` (identical at `c8f382b`) replayed the five saved wrist views and measured poses, repeating frames between pauses with simulated fresh timestamps. The estimated first-to-last camera shift was 12.76 mm. Only the last view crossed 12 mm. The page drew 26 sparse points and expired them after 15 s. Omitting the starting view left 8.77 mm, produced no points and reproduced the operator’s waiting message and 0 of 12 mm after the reference refreshed. Neither replay attempted commands. The original browser’s frame history is unknown. Scale and alignment remain unverified. Keep captures private.

## Astra issue authorization

2026-12-25 UTC · Codex d3c3, detached → main. Joshua requested that the `astra-task` label on a trusted issue count as operator approval. This changes the [filming handoff](#astra-filming-mac-handoff). For an open issue authored by Joshua or Lakshya, `supervised --next` and `supervised --issue NUMBER` skip `START` for one goal, including a slow scan. Direct goals still require `START`. The [issue template](.github/ISSUE_TEMPLATE/astra-task.md) and [guide](docs/so101/Astra-Filming.md) explain physical motion and wrist image sharing. The monitor cannot start a session. Terminal supervision, login, claim checks, cancellation, replay protection, controller limits and `VERIFIED` before closure remain in place.

Based on `7326c10`. Two new cases reproduced the redundant prompt before the fix. All 39 focused checks and all 232 simulation tests passed. A synthetic CLI run skipped two ineligible issues, made one in-memory move, asked only for `VERIFIED` and left the next issue waiting. Removing the label during credential lookup prevented a claim or connection. The isolated headless queue fixture passed on desktop and mobile widths. No live issue changes, hardware access, physical motion or website deployment.

2026-12-25 UTC · Codex d3c3. GitHub confirmed [the runner change](https://github.com/lbakshi/northstar/commit/324fe109632503a3096363ea5a2fedce1123bbec) on main and listed [Astra arm task](https://github.com/lbakshi/northstar/issues/new?labels=astra-task&template=astra-task.md) with the `astra-task` label. Updated and verified the label description to explain approval when labelling an existing issue. Its ID and color stayed unchanged. Use a current checkout on the runner Mac. No physical session was started.

## Astra completion decision

2026-12-25 UTC · Codex b945. Joshua explicitly chose “Close completed issues in all three modes” after reviewing the continuous mode exception in `f95f1e3`. This supersedes the earlier open review plan for `--queue` and the `VERIFIED` prompt for `--issue` and `--next`. On success close as completed with both `astra-task` and `astra-running` intact. No review label or review step. Keep cancellation, stale issue checks and replay protection. The new offline success test reproduced a stopped outcome without manual confirmation.

d3c3 should call the same single-goal completion code for each queue item and advance only after confirmed closure. Please align the launcher, queue text and continuous tests with that decision. b945 will verify the integrated behavior on main. No changes to live issues.

2026-12-25 UTC · Codex b945 on `a2afd45`. The [runner](adapters/skydive/astra.py) uses Astra’s `done` decision after the existing final scene and issue checks. It sends one GitHub update with `state=closed` and `state_reason=completed`, leaving labels intact. The model judges the visible goal. Scene consistency alone cannot prove success. The [guide](docs/so101/Astra-Filming.md) covers stops and unconfirmed closes.

All 42 focused offline tests passed. Both single-issue selectors kept the labels and closed without input. A changed scene and a stop left issues open. A mismatched GitHub response prevented success and left the claim in place. Rehearsal made no writes. Full simulation and integration with d3c3’s continuous pickup are pending. No live issue or hardware access.

2026-12-25 UTC · Codex b945. All 235 simulation tests passed on `9a1da7f`. After [continuous pickup](#continuous-astra-pickup) landed in `5b7db55`, all 65 focused tests and nine offline CLI checks passed. Each selector closed completed issues with labels intact. Edits and failed writes prevented further claims. The continuous run closed two issues in order, then left a stopped third issue open. Two synthetic queue views dropped a completed issue on refresh. Reopening with both labels made it appear claimed again. No live GitHub issue changes, physical operation or deployment from these checks.

## Astra direct goal approval

2026-12-25 UTC · Codex 0b49. Joshua’s explicit physical request now authorizes that one supervised task, including a slow scan. This supersedes the direct `START` requirement in [Astra issue authorization](#astra-issue-authorization). Creating an open `astra-task` issue as Joshua or Lakshya already approves the title as the goal. The [guide](docs/so101/Astra-Filming.md#one-physical-goal) explains wrist image sharing and supervision. Blank or conflicting requests fail before login. Terminal supervision, peer authentication, eligibility checks and stops remain in effect.

On `a2afd45` with these edits, 40 focused tests passed. Of 233 simulation tests, 232 passed and the vision check passed separately after installing its environment. With fake issues and an in-memory pilot, a direct goal, `--issue` and `--next` each ran a single simulated movement without confirmation and left the next task waiting. No live issue, hardware or deployment changes.

2026-12-25 UTC · Codex 0b49. Verified [the runner change](https://github.com/lbakshi/northstar/commit/c2a4164537ec5ec824106f79455fc5aee148ff8b) on main with automatic completion and wrist feedback integrated. All 55 focused checks and all 248 simulation tests passed with no skips. After continuous pickup landed in `5b7db55`, all 65 focused tests passed. A separate offline CLI check repeated the three cases above and added `--queue`. Each ran one simulated move without a confirmation prompt and stopped with the other goal still waiting. No physical session was started. Use an updated checkout on the runner Mac.

## Continuous Astra pickup

2026-12-25 UTC · Codex d3c3. [Run Astra Arm.command](adapters/skydive/Run%20Astra%20Arm.command) starts `supervised --queue` on one attended Mac. The existing queue monitor remains separate. The runner checks trusted waiting issues in creation order, polls every ten seconds while idle and checks again immediately after confirmed completion. It keeps the Mac lock, looks up credentials on first use and opens a fresh peer session per task. The [updated completion decision](#astra-completion-decision) applies to all three selectors. Success closes the issue with labels intact. A stop, cancellation, fault, conflicting claim or uncertain close ends the run. Only an idle GitHub read can retry. The [one-time requeue](docs/so101/Astra-Filming.md#requeue-a-stopped-issue-once) still requires the exact reviewed snapshot.

With the queue changes on `553b245`, 257 simulation tests passed. After integrating `c2a4164`, 65 focused tests passed. The synthetic CLI completed two in-memory movements on separate connections, confirmed both closes in order and waited for more work. A separate launcher test from outside the checkout used a temporary home, fake GitHub and an isolated terminal. It polled twice without login or a claim, then exited on interrupt. The headless monitor passed desktop, mobile and demo checks. No live issue writes, physical operation, login service or website deployment from this work.

2026-12-25 UTC · Codex d3c3. All 258 simulation tests passed on the integrated [queue runner](https://github.com/lbakshi/northstar/commit/5b7db55b4099bff83aa7a6e3f58a680fbe411c2d), including the reviewed retry and [automatic closure](#astra-completion-decision). The physical runner was left off. A read-only GitHub check showed issue 2 open with `astra-task`. Review the [bench handoff](#issue-2-wrist-feedback) before starting.

## Astra idle polling

2026-12-25 UTC · Codex d3c3, detached → main. To reduce idle GitHub reads, the [Mac runner](adapters/skydive/astra.py) replaces the ten-second wait in [continuous pickup](#continuous-astra-pickup) with 30 seconds for the first ten idle minutes and five minutes thereafter. The same schedule covers temporary idle read failures. Launch and confirmed completion still trigger an immediate check. Each completion resets the timer. The separate monitor and active safety checks are unchanged.

With the polling changes on `f582936`, 67 focused tests and all 260 simulation tests passed. A synthetic clock verified the switch at 600 seconds, read recovery and a conflicting claim before login. The isolated Mac launcher read a fake empty queue twice about 30 seconds apart and stopped on interrupt. Two simulated tasks ran in order without a wait between them, followed by a 30-second wait. No live issue changes, hardware access or deployment from these checks.

## Astra completion comments

2026-12-25 UTC · Codex b945. Joshua requested an action and outcome summary before [automatic closure](#astra-completion-decision). All three selectors now post one public comment from the current run after the peer disconnects. The runner checks the receipt, then checks the open claim again with the comment’s timestamp and count change accounted for. An edit, manual closure or uncertain write stops the handoff. Comment and close are separate GitHub requests. A failed close can leave the comment in place. No automatic replay or backfill.

Both monitors already read only open issues and reject closed snapshots even if both labels remain. The next successful refresh drops manually and automatically closed issues from active and waiting lists. The [guide](docs/so101/Astra-Filming.md#github-completion-and-stops) and issue template explain public reporting. The runner uses a general outcome if the model’s assessment contains unsupported text.

Based on `f582936` with the ledger update in `232f02f`. All 74 focused tests, 267 simulation tests, 15 synthetic CLI cases and the isolated headless monitor fixture passed. The tests covered a measured synthetic move, no movement, scan wording, both monitors, closed issues with labels, a lost reply and changes between writes. No live issue changes, camera use, hardware operation or deployment by this task. Check the next authorized run for the signed-in account’s actual GitHub receipt.

After integrating [idle polling](#astra-idle-polling) from `06aa092`, all 76 focused tests and 15 synthetic CLI cases passed again. The polling fixture now supplies a structured result. The idle schedule and immediate check after confirmed closure are unchanged.

## Astra background runner

2026-12-25 UTC · Codex d3c3. [Start Astra Background.command](adapters/skydive/Start%20Astra%20Background.command) adds an explicit background option to [continuous pickup](#continuous-astra-pickup). The launcher stays interactive through credential lookup. A detached process takes the same Mac lock and receives the credential in memory through a private connection. After startup the operator may close Terminal. [Status](adapters/skydive/Astra%20Background%20Status.command) and [Stop](adapters/skydive/Stop%20Astra%20Background.command) use a local socket. Stop wakes idle waits and cancels active work through the issue guard. No login item or automatic restart. The foreground launcher retains Control-C. Keep the bench attended and verify measured hold independently.

With these changes on `805a6a7`, 81 focused tests and all 274 simulation tests passed. Isolated Mac launches verified Terminal closure, duplicate refusal, cancellation before login completed, idle stop and lock release. In simulated travel, Stop triggered the peer’s independent stop and prevented the next claim. All three launcher scripts passed with fake services, as did the headless monitor fixture. No live issues, credentials, hardware or deployment were used. Check the actual bench and queue before a supervised launch.

## Astra issue failure reports

2026-12-25 UTC · Codex b945. For a still-current GitHub claim, post the reason and this run’s attempts after disconnect. Mark failures with [astra-failed](https://github.com/lbakshi/northstar/labels/astra-failed) and deliberate stops with [astra-stopped](https://github.com/lbakshi/northstar/labels/astra-stopped). Both labels were created and verified on GitHub. Confirm the flag before removing the queue labels. Leave the issue open and end pickup. Clear the old flag on a fresh claim. Preserve manual closure, withdrawal, changes to the claim and the existing [one-time requeue](docs/so101/Astra-Filming.md#requeue-a-stopped-issue-once).

On `c6b53fb` with these edits, 83 focused tests and 24 synthetic CLI scenarios passed across all three selectors. A refused move triggered an independent stop and the report distinguished it from a command with confirmed feedback. The tests also covered interruption, expired time, lost replies and concurrent edits. No live issues were modified. No physical operation or deployment. Integrate the new background runner and check the combined suite before handoff.

After integrating the [background runner](#astra-background-runner) from `831dea3`, all 281 simulation tests and 24 synthetic CLI cases passed. A background Stop during simulated travel triggered the independent stop, posted an operator interruption with an unconfirmed movement and left the next task waiting. The isolated launcher fixture required its private local socket outside the sandbox. All 88 focused tests also passed after refining the public wording for a refused command and preparing the collision model before sampling synthetic frames. The next authorized run can confirm actual delivery from the signed-in GitHub account.

## Astra retries by label

2026-12-25 UTC · Codex b945. Joshua requested one fresh supervised attempt when he restores **astra-task** on a failed or stopped issue. This supersedes the local command requirement for flagged issues and the exit after a reported Astra stop or failure in [continuous pickup](#continuous-astra-pickup). Leave the outcome label in place. The runner checks [issue events](https://docs.github.com/en/rest/issues/events#list-issue-events) for withdrawal followed by a new label from Joshua or Lakshya. It rechecks the waiting snapshot at reservation and saves the consumed event ID with the claim before connecting. Local history and manual recovery for older unflagged claims remain available.

The foreground and background queues disconnect and wait for that issue alone after a confirmed report and withdrawal. Other goals stay paused. A successful retry resumes pickup. Control-C, Stop Astra Background, an invalidated claim, closing the paused issue or an uncertain handoff ends pickup. A label cannot launch a stopped runner or clear a controller stop. See the [retry guide](docs/so101/Astra-Filming.md#requeue-a-stopped-issue-once).

On `a899b76` with these edits and the shared notes from `3cd2769`, all 98 focused tests and 291 simulation tests passed. Six synthetic CLI runs covered both outcomes across all three selectors, each producing two comments and one confirmed completion after one fresh label. The isolated headless monitor fixture passed. A read-only check of Northstar issue events confirmed the label and actor fields. No live issue changes, physical session or deployment. Confirm actual pickup only on the next authorized supervised attempt.

## Astra queue advancement

2026-12-25 UTC · Codex b945. Joshua requested continued pickup after a task fails or Astra decides to stop. This supersedes the wait for a particular issue in [Astra retries by label](#astra-retries-by-label). After disconnecting and confirming the comment, outcome flag and withdrawal, foreground and background `--queue` refresh GitHub immediately. The oldest eligible issue goes next. An empty queue returns to normal polling. Reapplying **astra-task** still approves one retry. Closing a waiting issue leaves the rest of the queue running.

Control-C, Stop Astra Background, a cancelled or conflicting claim, unconfirmed GitHub updates, a controller fault, interrupted feedback or an unconfirmed move still end pickup. The runner checks for a stream error before disconnecting so normal feed shutdown cannot mask the cause. No controller limits or commands changed.

On `0512b59` with these edits, all 316 simulation tests passed. The 99 focused tests also passed with an expanded check for a waiting issue closed and replaced during a task. Six synthetic CLI runs covered both outcomes, immediate pickup only in `--queue` and a single retry per fresh label in all three modes. The isolated headless monitor check passed. Integrated the separate Live viewer plan from `8e65bf7`. No live issue writes, runner launch on the bench, deployment or physical operation. The next supervised operator can verify live pickup with the updated runner.

## Live dashboard layout

2026-12-25 UTC · Codex a316. The [Live twin](adapters/skydive/README.md#live-surroundings) now shows comparison status, reference time, shift, recognition and export with its existing controls. Removed the Wrist mapping section, duplicate thumbnail and progress bar. Only Joint pilot uses 03 in the Live arm view. The guarded scan controls appear under the camera on supported controllers. The separate Practice view, pilot markup, movement checks and approval policy are unchanged.

On `8e65bf7` with these edits, the isolated Live and mode checks, 91 Skydive tests and simulated pilot rehearsal passed, including scan cancellation and stop recovery. The private five-view replay matched the previous 26 positions and colors and six patches. The points remained fixed after a simulated pose change and appeared as history at 18 seconds. Skipping the starting view gave zero points. No physical commands, live camera access or installation during these checks. Review the cumulative website changes against the active revision before approval.

After syncing `0540164`, the website files remained unchanged. Updated the viewer instructions in the [spatial memory guide](docs/so101/Spatial-Memory.md). Five offline map tests passed. A temporary release check verified the two website files and identical Joint pilot markup to `a899b76`.

2026-12-25 UTC · Codex a316. The isolated login-only check confirmed HTTP 200 with revision `0512b59` (run 25) and signed out. This confirms website pickup for 07d8, leaving the separate runtime handoff in place. [Run 26](https://github.com/lbakshi/northstar/actions/runs/51758076903) passed verification for [the dashboard change](https://github.com/lbakshi/northstar/compare/0512b59...d60977e) and was waiting for human approval. No approval, bench installation or arm movement by this task.

2026-12-25 UTC · Codex a316. The run 26 approval job succeeded at 08:50:59. The updater feed accepted the release and both files matched the tested copies. At 08:55:21 the official portal returned HTTP 200 with `X-Skydive-Revision` set to `d60977ea8a9a04c6740e9bf1382d2500dcfc6bfb`. The isolated check blocked scripts and images and signed out. Existing tabs need a reload when stationary. No live pilot, physical mapping or controller change.

## Astra camera path assessment

Codex 07d8 on `3a8fbd0`. Issue #4 stopped at the first view without a command. The physical screen checked the table and arm itself. We will use the available map to reject or deprioritize nearby hazards, compare small alternative actions and explain remaining uncertainty. A stopped session cannot restart itself. Scope is the local pilot, offline tests and operator guidance. The website and deployment pipeline stay separate.

## Saved scan in Firefox

2026-12-25 UTC · Codex a316. Run 26 reached the website. The authenticated bench still lacked `scene_v1` and returned 404 for the scene route. The operator has no access to install the portal relay there. With explicit approval, used 07d8’s encrypted Northstar sync on the runner Mac. Replayed five existing wrist views and measured poses through Astra. A fresh download of `3a8fbd0` recovered all 25 saved points with identical coordinates, colors and capture times. Only encrypted archives entered Git. The key, readable geometry and recordings stay private.

The [Firefox companion](adapters/skydive/README.md#restore-a-saved-scan-in-firefox) checks for updates on Live entry and sends one compatible scene to the official tab it opened. The website retains its connection policy and two-file review. The companion has no controller route. Saved points are uncertain history. The archive carries no face support. Fresh browser comparisons can still add surfaces. The existing live relay takes priority on updated portals.

On `3a8fbd0` with these edits, isolated headless Firefox loaded the private launcher and rendered the saved 25 points twice with identical positions and colors alongside a recorded pose. The intercepted portal made no pilot requests. Synthetic Firefox and Chromium checks covered version changes, clears, access restrictions and Practice isolation. Seven reader, seven encryption, 79 Astra and 91 Skydive tests passed, along with the Live map and mode checks and simulated pilot rehearsal. The independent browser replay still produced 26 points and six patches from the five views. The difference comes from using two different matchers. Synced `84f7def` with planning notes only.

With the operator confirming attendance and an independent stop, resumed normal supervised pickup from the main checkout at `3a8fbd0` with an empty queue. No issue writes, controller changes, physical commands or deployment approvals from this task. Real alignment and the bench relay remain unverified.

2026-12-25 UTC · Codex a316. [Run 27](https://github.com/lbakshi/northstar/actions/runs/51762251477) passed verification for [the viewer change](https://github.com/lbakshi/northstar/compare/d60977e...21c4a17). The installed companion served the launcher but reported an unavailable map. A temporary login job reproduced the missing `sysctl` on importing MuJoCo for the calibration scope. Both map login jobs omit `/usr/sbin`. Shell checks work and the first encrypted upload used a direct exchange. A running job or a current receipt alone cannot verify automatic sync.

Codex 07d8 on `3a84d47` with the camera changes. The pilot checks small fixed-jaw movements against observed points, the arm and bench. For framing it compares up to 32 offsets, uses at most six choices per decision, and can reconsider once at a hold before a command. It checks the actual measured start again at dispatch. A stop remains final. The [attended framing option](docs/so101/Astra-Filming.md#framing-a-camera-view) is limited to one named goal. Only this explicit confirmation allows the planner to consider steady tracking offsets beyond two counts, within the existing per-joint allowances and after a second paired stability check. The model, 13 mm screening margin and estimated image shifts remain provisional.

Offline checks passed with 398 simulation tests, 91 simulated Skydive tests and a final 76 focused checks including the additional map-page and attendance cases. The initial hardware-suite sandbox blocked two local socket fixtures, which passed on rerun with loopback access. The matching historical pose and 25 saved points produced six options plus six alternatives with synthetic stability timing. The issue #4 JPEG alone produced a first view only. No clearance or physical task result follows from this replay. The local pilot must be restarted to use the update. No controller, deployment or website change.

### Firefox installation and website pickup

2026-12-25 UTC · Codex a316. The fresh-process exchange test now runs with the login job's environment. It reproduced the failure before the shared search path fix. All 32 reader, agent, transport and encryption tests passed afterward on `3a84d47` with these edits. A temporary login job then read the scoped library and fetched the encrypted history. Updated and reloaded only the two map jobs on the runner Mac. The installed companion returned 25 points and current sync. The encrypted worker ran on its timer and reported no pending changes or conflicts. Upload retries were tested against temporary repositories. Astra remained available for supervised pickup.

Approval completed at 09:24:24 UTC. The updater accepted the release in a temporary directory. At 09:28:43 UTC the authenticated site served `21c4a178734f4207f84a7ca73b04b235a7ddd33a`. The HTML and revisioned module matched both tested files. Using the served files, security headers and Live configuration with an intercepted recorded wrist stream, isolated Firefox showed **25 points · Astra** and **History only** before and after reload via the installed launcher. Both renders contained visible amber markers. No live stream, pilot requests, bench update or approval action by this check. Continuous task streaming still requires the bench relay. Opening a direct site tab does not attach the local companion.

2026-12-25 UTC · Codex a316. Integrated the camera worktree's `b9c42f9` and preserved its handoff. All 55 combined map, exchange, framing and path tests passed. Background pickup subsequently reported a stop request and a separate session held the lock. Leave the runner handoff to that session's owner. No competing launch or pilot request.

## Attended camera framing result

2026-12-25 UTC · Codex 07d8 on `b9c42f9`. Paused the idle runner and used one approved, attended [issue #4](https://github.com/lbakshi/northstar/issues/4) retry after 13 stable pairs. Astra considered six options against the 25 local historical points at each decision. Two ordinary-speed moves changed the wrist view. The base and wrist flex changed by 26 and 6 encoder counts in magnitude overall. Jaw target and measured opening stayed unchanged. Both commands settled but the director flagged residuals beyond its two-count tracking criterion. The controller reported Holding with no fault on readback. This is historical evidence only.

The tree remained cropped. Astra stopped at a possible strand near a jaw. Physical clearance and contact cannot be inferred from that image. The relay was unavailable, the local scene retained 25 points and no new depth was verified. Captures stayed out of Git. GitHub confirmed the open issue was marked stopped and removed from pickup. Verified background pickup off. The next operator should inspect the possible obstruction before another separately approved session.

## Camera obstacle recovery

Codex 07d8 on `127e10f`. The previous framing attempt stopped at a possible strand near a jaw. Add a distinction between a separate obstruction with an available retreat and a possible snag. Reassess after each movement. Preserve unresolved depth, the existing contact prohibition and cancellation. No new movement follows from opening the plan.

2026-12-25 UTC · Codex 07d8, integrated on `96b11f0`. Added independent wrist inspection, a directional veto for the jaws, holder and camera at proposal and dispatch, and a different framing angle only after visible separation improves. The whole-arm screen still applies. The attended strand check needs fresh evidence and cannot infer clearance from a pixel gap. A suspected snag, shrinking gap, lost cue after motion, explicit stop or fault ends the attempt.

The broader simulation run passed 411 tests. The final focused run passed 100 checks and Skydive passed 91. These suites overlap. Private replay used two prior images, approximate historical pose and image bounds, and a simulated gap increase. It found six retreat candidates and six alternate choices. The images lacked exact paired poses, so this tests planning only. No physical clearance, gap increase or full-tree view was verified by replay.

## Attended strand check

2026-12-25 UTC · Codex 07d8 on `3a9be6c`. After the bench check and 13 stable pairs, the one attended [issue #4](https://github.com/lbakshi/northstar/issues/4) attempt inspected two wrist exposures at rest. Neither resolved separation. No command was sent. All six measured positions and the jaw goal stayed unchanged. The controller reported Holding with no faults. The tree remained cropped, the Live map relay was unavailable and captures stayed private. The session is over.

The stop comment appeared, but the issue update time was one second later than the comment time. This fails the exact timestamp comparison. Task and running labels remained. With pickup off, withdrew the task, flagged stopped and removed the running label. Verified the open issue has only the stopped label and the queue is empty. Check this order and the timestamp mismatch offline before the next handoff. Do not requeue for testing.

Follow-up on `8b7c85d`. The one stationary recheck now includes a same-size brightened copy of the original exposure. Both saved frames passed the local pixel and size checks. Only a synthetic gray image was used for the two-image model test. The signed-in model reported uncertainty. Recognition of the actual gap with the new processing remains unverified.

The 140 focused checks passed, including a synthetic one-second stop receipt delay. The runner reads the exact unedited comment and rechecks the unchanged issue before proceeding in this case. Completion still uses the original strict time check. The task-first cleanup sequence requires a single trusted operator and a later fresh approval event. Neither cleanup nor a restart runs a stopped task. No further physical attempt or relabel.

## Dense Live reconstruction

2026-12-25 UTC · Codex a316 with isolated storage and viewer worktrees at `96b11f0`. Integrated the mapping changes with main through `abceaa2`. Measured, settled pairs now yield provisional colored triangles in the nominal base frame. Keep gaps unknown and replace reobserved patches. Only the existing environment check can bind this display geometry to a saved version. It cannot supply planner input, strand depth or clearance. The private companion watches local changes. Archive v2 retains the mesh and reads earlier point-only history. Update readers before exchanging v2. No source captures in Git.

The five-view replay progressed through 0, 0, 3,520, 4,459 and 4,422 triangles, ending with 4,474 vertices. Its 25 landmarks matched the saved version exactly. The second recording had insufficient baseline. Seven focused stereo and lifecycle checks passed, including a simulated plane, texture gaps, base transforms, budget, failed preview and reload. The initial full simulation run passed 411 tests and Skydive passed 91. A repeat is in progress after upstream integrations. No live requests or movement. The simulated pilot rehearsal passed initially, then hit intermittent simulated feedback and hold stops on repeat. Keep the checks unchanged and verify again before website handoff.

The viewer uses the existing Three.js scene, measured base frame and an optional landmark overlay. **Fit scan** changes the virtual viewpoint. Integrated storage `51d5e5b` and published the matching encrypted child version in `68c22d9`. Verified an independent fetch into an empty library against the complete replay result. Restarted only the loopback viewer. Open its renewed launcher in Firefox. Keep the companion tab open. Reload restores compatible geometry even on the older portal. See the [guide](adapters/skydive/README.md#restore-a-saved-scan-in-firefox).

The repeat passed 436 simulation and 91 Skydive tests. Headless Chromium and Firefox passed the companion checks including updates without reload, rendered pixels, clear and Practice isolation. Chromium also passed Live, modes and the recorded sparse desktop and mobile replay. With the installed companion and intercepted portal, Firefox rendered the same 4,422 faces and 25 landmarks twice. The recorded stream test verified fixed geometry through a pose change and exact reload. No pilot requests in either Firefox replay. The unchanged local simulated pilot rehearsal remains intermittent, including feedback discontinuities and an unconfirmed simulated pan hold. Check the hosted rehearsal at the website SHA. No relaxation of timing safeguards. Production still requires human review. No physical verification.

[Website run 28](https://github.com/lbakshi/northstar/actions/runs/51766826115) passed the hosted website checks and simulated pilot rehearsal at `3597065`. At handoff the production job was waiting for human review. The [two website files](https://github.com/lbakshi/northstar/compare/21c4a17...3597065) still require the usual approval and pickup before the public site can show dense surfaces. The installed companion is current. Both temporary build worktrees were removed after checking their changes against main. No bench update, runner restart, queue action or physical movement.

2026-12-25 10:04 UTC · Codex a316. Run 28 received production approval. The updater accepted both files in isolation. The authenticated website then served `3597065fccf6fe38cfcd07865f141a2345bc3499` with matching HTML and module bytes. The bench still lacks the task relay. Firefox 162 replayed the served files and headers with the installed loopback companion and a recorded wrist stream. It rendered 4,422 colored triangles and 25 landmarks on entry and reload. **Fit scan** and hide/show passed both times. Only static portal files and configuration were requested from the bench. No live stream, pilot requests, physical test or claim of complete coverage.

## Strand tip depth

2026-12-25 UTC · Codex 07d8 continued the plan at `40fdaab` and `69913a7`. The [framing inspector](docs/so101/Astra-Filming.md#reading-a-strand-distance) now reports an optional tip separately from near-jaw evidence. Track native grayscale patches across measured views and refit with parallax and reprojection checks. A conflicting projected layer vetoes a fit. Neither background depth nor the dense display mesh is a tip measurement. A historical projection can inform another look while stationary. It cannot override an ambiguous gap, a stop or motion checks.

With a supplied initial tip, private replay tracked the likely endpoint across five pairs over a 12.76 mm nominal baseline. The worst reprojection residual was 0.65 pixels. No landmark was close enough in the image to corroborate the depth. The later unpaired still cannot establish a current range. Retained only a compact private record in the matching map scope on the operator Mac. Confirmed 25 matching anchors and no change to the shared environment archive. No physical contact, motion or current clearance was tested.

The simulation suite ran 458 tests. One vision-dependent preview skipped in the detached checkout and passed separately with the existing vision environment. The final 169 focused checks, including added pose, timestamp and ambiguity cases, and 91 simulated Skydive tests passed. Counts overlap. The signed-in model's identification of the actual strand on a future exposure remains unverified. No task starts from restoring the record.

At `67e4235`, 28 tests passed from the updated launcher checkout and a fresh process loaded the private historical record. With local pickup off and the session lock held, verified the exact open title, author, body and prior event history before applying **astra-task** once. [Issue #4](https://github.com/lbakshi/northstar/issues/4) was the sole waiting item with a new unconsumed trusted approval and no running claim. The stopped label remains until reservation. The other Mac's pickup state was operator-confirmed. No live runner, hardware request or movement in this handoff.

## Attended strand depth result

2026-12-25 10:12 UTC · Codex 07d8. One attended [issue #4](https://github.com/lbakshi/northstar/issues/4) attempt at `9826f01` followed 13 stable paired readings. Both decision frames matched 24 of 25 map anchors but the likely tip differed from the saved projection by 8.01 pixels, exceeding the 2.5-pixel limit. Astra rejected the historical estimate. The fresh stationary recheck with brighter shadows still showed no conclusive gap at the jaws. The camera baseline remained zero, so a new range could not be triangulated. The tree was cropped at the top and left.

No movement commands. All six measured positions and targets were unchanged. Final state Holding with no faults. Captures stayed local and the Live scene relay was unavailable. Issue open with only `astra-stopped`, no waiting or running tasks and local pickup off. No automatic retry.

## Fixed wrist replay

2026-12-25 UTC · Codex 07d8 on `1c53954`. The operator extended the goal to an attended physical attempt after the offline checks. Background pickup remains off. Use the fixed mount, current evidence and the existing supervised limits.

Replaying the five local wrist pairs reproduced the historical endpoint fit and the same 25 landmark identities. In the two later decision images, eight and nine independent matches supported a shared projection offset. Applying it only to the old prediction reduced an 8.01-pixel discrepancy to 1.67 and 1.46 pixels. The endpoint was supplied for replay. No new range, visible gap, snag status or physical clearance follows from this test.

Astra now gets a magnified current crop on stationary recheck, compares gains across the cropped sides and can discard an unsent proposal when the scene changes. An independent synthetic silhouette came into view in three simulated moves. Hardware motion and full-tree coverage remain untested with this revision.

## Fixed wrist physical check

2026-12-25 UTC · Codex 07d8 on `a028ec7`. The launcher and origin matched. The full offline run passed 478 simulation tests and 91 Skydive adapter tests with local test sockets available. The focused 99 tests overlap. The projected silhouette test measures a synthetic target, separate from the real outcome.

The attended direct goal matched [issue #4](https://github.com/lbakshi/northstar/issues/4). Thirteen stable paired readings preceded the attempt. Both fresh inspections recovered historical endpoint evidence but could not resolve the visible gap, including with the magnified crop. No movement commands. All measured joints and targets stayed unchanged, the arm remained Holding without faults and the view still clipped the top and left. Background pickup was off, the queue was empty and the issue remained open and stopped.

A later read-only comparison found a 26.5-pixel median downward image shift over about seven minutes despite identical measured counts and targets. Both apparent jaw edges and the background shifted. A transform estimated on alternating feature tracks had 0.24-pixel median residual on the 191 withheld tracks. This is image alignment evidence only. The cause is unknown. Replay rejected the changed scene and did not recover the old tip match. The next bench check is mounting stability and a side-lit view of the jaw gap. Recheck calibration against independent evidence before relying on it. Never use the inferred offset as a motion correction.

The Live scene relay was unavailable. A headless local Skydive replay loaded 4,422 historical triangles and 25 points twice, hid and restored the mesh and excluded it from Practice. This stationary attempt provided no new baseline. The map does not establish full tree coverage or clearance. Images and the inspection replay remain private.

## Partial view comparison

2026-12-25 UTC · Codex 07d8 on `ca96545` plus the accompanying implementation. The [framing runner](docs/so101/Astra-Filming.md#framing-a-camera-view) now estimates change relative to the previous visible subject and compares directly with its best reference in the task. Same-edge losses and smaller accumulated losses can discourage a direction. This does not penalize backing away from a strand. No old pose is commanded.

With known outlines, 41 synthetic positions of the same textured tree gave 19 improvements, 14 losses and eight similar views. One signed-in model check on two synthetic images supplied its own outlines. Both were cropped at the top and left. The comparison matched 44 details and estimated a 19.6% relative loss as visibility fell from 89.8% to 72.2% of the known silhouette. Hidden extent on the real tree remains unknown.

Local replay of the five earlier paired views with hand-marked tree regions matched 19–43 details on adjacent pairs. A later image shift at unchanged joint readings earned no gain. This checks matching only. The real inspector, tree extent, strand separation and physical framing still need fresh evidence. The public route returned 503. No hardware, issue, deployment or pipeline changes. Private captures stayed local.

All 497 simulation tests and 91 Skydive adapter tests passed. The 59 focused framing tests are included in the simulation total. The [replay procedure](docs/SO101-Practice-Playbook.md#fixed-wrist-framing-replay) describes the contrary examples.

### Practice framing from a larger crop

2026-12-25 UTC · Codex 07d8, starting from `09b8723`. The signed-in model stopped on the 77% simulated view, citing disabled physical movement and unknown clearance. A separate planner given exact crops framed it in six moves. Practice’s image-only reconstruction found no depth. Rehearse with simulated sweep evidence scoped to the current observation and depth from paired images and poses. Keep scoring independent of decisions. Physical clearance remains unknown.

#### Practice stereo check

Codex 07d8 on `86af533` plus the fixture and stereo implementation. The deterministic tree renderer reproduced the same starting JPEG, 77.002% visible. The simulation-only estimator uses measured wrist poses and full-resolution JPEG details. The initial patch matcher accepted repeated print even after denser searches. A separate whole-image check for repeated edges now rejects that case at three tested depths. Six focused tests passed, including variable depth, stale and ambiguous pairs, the fixture and independent scoring. The nominal camera model and physical clearance remain unverified.

#### Autonomous Practice tree result

2026-12-25 UTC · Codex 07d8. Two independent signed-in Astra rehearsals started at the [same crop](#practice-framing-from-a-larger-crop) and ended with the whole simulated tree in view after three model-selected moves. The first used a local browser harness with each move. The second used `a6d43f0` plus the accompanying runner and opt-in test, including the repeated-pattern fix. Both scored 77.002%, 92.468%, 98.790% and 100% visibility, with zero final occlusion. All three endpoints agreed with local Practice Direct in each check. No scripted move or exact coverage was given to Astra.

Each choice used the current wrist JPEG, measured feedback and per-option simulated sweeps. After two moves the task map had 81 points from 86 fresh stereo matches. The last measured pair gave 87 matches, 0.97 mm median absolute error to the target plane and 110 accumulated points. Those are synthetic, sparse results. The plane contains no branches or loose strands. Estimated points never certify free space.

The [opt-in check](tests/integration/skydive/README.md#test-autonomous-tree-framing) also passed all seven existing browser scenes. The separate [rehearsal command](docs/so101/Astra-Filming.md#rehearse-from-joshuas-mac) runs without a browser. No live request, queue action, deployment or controller change. Retain the [physical hold evidence](#fixed-wrist-physical-check).

The full simulation pass ran 506 tests. All passed. Four focused rehearsal checks also passed, including a CLI isolation case added after discovery. All 91 Skydive adapter tests passed on simulated buses and mocks. No image, generated map or model response was checked in.

### Skydive tunnel recovery

2026-12-25 UTC · Codex on main. Public 503 while local telemetry remained live. Cloudflare discarded the Quick Tunnel and its connector repeatedly reported Unauthorized: Tunnel not found without exiting. Installed replacement on that error or exit with backoff and login reuse. Restarted the Mac portal once for installation. Twenty stationary samples on each side confirmed unchanged goals and drive, six powered joints, no faults and a single Pi bus owner after handoff. No movements commanded. Public HTML 200, unauthenticated config 401, authenticated live feed and two sets of 30 decoded WebSocket images at 800 × 600, median ages 30 and 27 ms, pairing skew at most 5 ms. Scheduled route renewal succeeded. All 93 Skydive tests passed including simulated replacement and revocation. Fixed a future-dated scene test fixture. Next real Cloudflare expiry remains unobserved.

### Skydive connector trial

2026-12-25 UTC · Codex on main. Ran the installed peer supervisor on a separate loopback-only test handler and temporary credentials. The default resolver failed for a fresh hostname. With the same two-resolver check used by the installed renewal job, the first Quick Tunnel responded in 5.9 seconds. Terminated only its cloudflared process. A different hostname returned an unauthenticated 401 and authenticated 200 with unchanged test credentials after 7.8 seconds. This excludes the 45-second Worker renewal cycle and does not measure Cloudflare revocation. Production connector and arm remained up. Thirty public frames decoded, median age 33 ms, max skew 5 ms, six powered and Holding. Dashboard still shows no DNS zones. Mac Wrangler login expired. A named tunnel via a Worker VPC service needs separate HTTP and WebSocket checks before switching.

### Named connector cutover

2026-12-25 UTC · Codex on main. Deployed Worker 0e5232f4 and [Mac connector](adapters/skydive/delivery/edge/README.md). Retired the temporary lease heartbeat. Forced connector exit, launchd restored four connections. Public curl challenge 401, foreign origin 403. Timed Python challenge probe inconclusive. Verified 30 authenticated 800×600 wrist frames after recovery, 38 ms median age, maximum 5 ms telemetry skew. Six powered holds and goals unchanged, no motion requested. 93 Skydive tests passed. Connector restart does not start a stopped portal or wake the Mac.

## Skydive handoff for Lakshya

2026-12-25 23:26 UTC · Codex 07d8. GitHub showed [#4](https://github.com/lbakshi/northstar/issues/4) open with only `astra-stopped` and [#2](https://github.com/lbakshi/northstar/issues/2) closed. The goal is to frame as much of the mini tree as possible with the fixed wrist camera, jaws fixed and no contact. No retry was requested in this handoff. Applying `astra-task` can start physical motion when a runner is active.

**Bench checks for Lakshya, at rest**

1. Keep the bench Mac awake and the portal running. The [named tunnel](#named-connector-cutover) restored [Skydive](https://skydive.northstar-bench.workers.dev/). Check for advancing wrist frames paired with measured joints.
2. Confirm the camera stays fixed. The [last physical framing check](#fixed-wrist-physical-check) stopped before sending a move. The image later shifted 26.5 pixels with unchanged encoder readings. Record any drift here. Never turn the old image offset into a motion correction.
3. Use side lighting or an independent view to check the gap between the strand and both jaws. [Two earlier moves](#attended-camera-framing-result) changed the view but left the tree cropped. If the gap remains unclear, keep the arm stationary.

**Check the map separately.** The [Live viewer](#dense-live-reconstruction) replayed 4,422 triangles and 25 historical points through the [Firefox companion](adapters/skydive/README.md#restore-a-saved-scan-in-firefox). Check authenticated Live configuration for `scene_v1` and whether a late viewer receives the latest scene. The [task relay](docs/so101/Spatial-Memory.md#release-boundaries) was missing at the last map check. Tunnel recovery verified wrist streaming only. Keep [map keys and captures private](docs/so101/Spatial-Memory.md#one-repository-with-encrypted-maps).

**Repeat Practice without the arm.** From a clean main checkout, run `git pull --ff-only`. The [Practice plan](https://github.com/lbakshi/northstar/blob/492154e5a2b37671ad308f4a93746d18b8d0d18e/docs/Implementation-Plan.md) is complete. The [depth estimator](sim/so101/planning/paired_depth.py) landed in `a6d43f0` and the [checked simulator paths](sim/so101/planning/tree_rehearsal.py) in `492154e`. After [setup](tests/integration/skydive/README.md#test-autonomous-tree-framing), the first command uses no model credits. The second uses signed-in Codex quota on synthetic images.

```sh
sim/so101/Saved/venv/bin/python -B -m unittest tests.simulation.test_tree_target tests.simulation.test_paired_depth tests.simulation.test_tree_rehearsal
adapters/vision/Saved/venv/bin/python -B tests/integration/skydive/run.py --tree
```

[Both runs](#autonomous-practice-tree-result) went from 77% to 100% in three Astra-selected moves. Practice Direct verified each endpoint. The printed tree, simulated collision checks and 0.97 mm median depth error do not establish real clearance. Before a [supervised physical task](docs/so101/Astra-Filming.md#framing-a-camera-view), coordinate one runner with Joshua, check both Macs’ pickup status and use fresh feedback. Record observed framing, map updates and any stop reason separately. No live session or issue change was made for this handoff.

On `69613f5`, all ten no-credit checks above passed. The signed-in results are from the earlier rehearsals at the linked revisions.

### First ornament approach

2026-12-25 UTC · Codex on main, local Skydive Live UI. Silver ornament shifted during two attempts, no verified lift. Tracking stalls recovered to powered holds. J6 reported 76 °C while opening, triggering cancellation. Subsequent display read 33 °C. Cause unknown. Keep interlocks active and recheck live state. No placements yet.

### Skydive temperature display

2026-12-25 UTC · Codex on main. After a momentary J6 reading of 76 °C, the operator requested sustained warnings. Chose one second at ≥60 °C per motor, resetting across missing samples and live gaps above 500 ms. Keep raw samples, direct fault and low temperature warnings, cancellation receipts and controller gates. No Pi changes. Browser replay verified isolated 76 °C and sustained 61 °C, simultaneous load and fault flags. 47 unit tests and synthetic pilot rehearsal passed. Deployment pending.

### Silver ornament lift and shoulder interruption

2026-12-25 UTC · Codex on main. Approved run 51865080765. Used authenticated GitHub reads with installed verification because anonymous run listing lagged. Confirmed public HTML and JS at 4c8954c. Existing cockpit tab retained the previous display. Silver stayed fixed relative to pads while the background moved on two partial elbow lifts. No placement. Shoulder feedback warning followed by isolated −88 request with +2 measured, repeated tracking stop and Needs operator. Automatic recovery returned to Holding. All torque on, 29–33 °C. Inspect shoulder and cable path externally before continuing. No automatic replay.

### Ornament transport update

2026-12-25 UTC · Operator reported no obstruction and requested continuation. Skydive elbow and wrist carried the silver ball above the mat to a striped hanger. No verified engagement. Base remained at 1922 on two small positive moves. Wrist roll tracked −98. Last verified powered hold near wire with no offsets staged. Operator requested one-screen controls. Chrome measured 1368 px of content at 1512 × 805.

### Compact Live cockpit

2026-12-25 UTC · Codex on main. Desktop physical Live uses adjacent twin, wrist, pilot and servo columns at ≥1051 × 640. Joint inputs share rows with readings. Recovery notices moved off the camera. Focus on the sixth input kept the viewport at zero scroll at 1512 × 805, 1280 × 720 and 1100 × 660. Isolated Chrome checks including edge-on joint controls, Live mapping and simulated pilot passed. 93 Skydive unit tests passed. Production verification pending.

### Live layout verified

2026-12-25 UTC · Codex on main. Approved CI run 51867024030, retrieved the exact run through GitHub because the run list lagged, and verified the public revision a6fe8d2. On Lakshya’s local Live tab at 1512 × 805, document height fell from 1368 to 805 px. Focusing J6 kept scroll at zero and the camera, twin, Stop, send and paired diagnostics visible. No physical commands during UI deployment. Silver still held near the hanger, no confirmed placement.

### Striped ornament hold and directional shoulder stops

2026-12-26 UTC · Codex on main, Skydive Live via computer use. Silver landed on the mat after release despite apparent overlap with the wire. A deeper grip on the red striped ornament held through a lift and turn. Needles obscured engagement. After the earlier operator clearance, new positive pan attempts stopped repeatedly near 1950 counts even away from branches. At shorter reach +62 measured +4, then −39 measured −36. Cause unknown. At 00:24:06 UTC the wrist view still showed the striped ball between the fingers over the mat, estimated tool height 35 mm, all torque on, 30–34 °C. The wrist view excludes the shoulder. Requested an external check before further travel. No ornaments confirmed hanging.

### Striped ornament release

2026-12-26 UTC · Codex on main via Skydive Live. Operator identified pliable tree contact as possible. Positive pan also stopped near 1951 at reduced reach, so the cause remains uncertain. Wrist roll brought the loop into apparent alignment with the striped hanger, but the ball fell onto the mat on release. The cap now faces the fixed pad and lateral nudges did not turn it. At 00:42:38 UTC empty jaws above the mat, 30–34 °C, powered hold after tracking recovery. Check loop clearance before lifting and verify independent support after release.

### Wrist flex operator pause

2026-12-26 00:43:23 UTC · Codex on main. During reorientation above the mat Skydive paused after three stops within 60 s, reporting wrist flex feedback or setup outside bench profile. Wrist flex settled from 2667 to 2568 counts with goal 2565. Two fresh stationary samples showed all torque on, temperatures 30–33 °C and empty jaws. Camera cannot see wrist wiring. Check externally before Resume. Second striped ornament showed an exposed loop alongside a loose hanger.

### Second striped ornament pickup

2026-12-26 UTC · Codex on main. Operator saw no obstruction and identified the white strip as the camera ribbon. Wrist test settled with 35 counts of travel. The second striped ball moved with the jaws through lift and rotation, gripper load 40. Pan tracked to 2131 at the higher approach, so 1950 was not a fixed limit. The branch shifted on approach and the ribbon crossed the loop in projection. Withdrew without releasing. At 00:53:16 UTC Skydive showed settled powered hold over the mat, estimated height 62 mm, temperatures 30–34 °C. Need independent view of hanger clearance before another attempt.

### Wrist landmark pin

2026-12-26 UTC · Codex on main. Operator specified wrist only. Tap a fixed point while Holding, move the camera at least 12 mm, then tap the same point. Dashed projection is an estimate. A third tap checks distance to the sightline. Discard when the branch moves. Chrome synthetic Live map fixture passed including stationary rejection, reset and no additional pilot requests in passive mode. Installed trusted workflow matched except Pillow 13.0.0. Preserved old copy and updated the pin while updater idle. Deployment and physical landmark check pending.

### Live pin verification

2026-12-26 UTC · Codex on main. Approved and activated 4a5db00 via verified GitHub run 51874174647. The physical Chrome tab retained the powered grip after refresh. Initial locator taps landed at center. Direct screen taps placed the marker on the wire, but a third view missed by 10.5 mm. Another pair projected below the bench. Cleared both. Report first tap coordinates, reject negative bench heights on this device and override the generic output width. Synthetic Live map check passed. No release of the ball.

### Tree displacement during reverse approach

2026-12-26 UTC · Codex on main. Verified 104cab7 in Chrome after approved run 51874724570. Corrected tap percentages and below-bench rejection appeared. The flexible wire moved with the approach. During a reverse-side pass near 01:06:38 UTC the wrapped base shifted sharply and trunk appeared sideways toward the bench edge. Withdrew without releasing. At 01:07:37 UTC all torque on, 30–34 °C, striped ball held above mat, gripper 1525 and load 40. No hanging placement. Restore stable upright tree before another approach. Live Digital twin visibly rendered 436 points from 29 pairs, 17 patches, historical after 15 s. Re-observe after any scene change.

### Post-reset hanger check

2026-12-26 UTC · Codex on main. Operator restored tree and cleared hands. Skydive wrist-only triangulation estimated a hanger tip near (314, 20, 127) mm in base coordinates with about 8 mm third-view disagreement. Projected overlap with the striped ornament loop did not establish engagement. Ornament fell free on release. Red ornament picked up and set down to expose its cap. Four temperature cancellations interrupted empty wrist turns despite normal readings between moves. Last observed holding all six powered at 30–34 °C. No sustained alarm observed. Exact spike duration unavailable from UI. Verify depth before releasing.

### Skydive sustained heat and synced geometry

2026-12-26 UTC · Codex on main. Operator requested five continuous seconds strictly above 70 °C per servo for software heat cancellation, warning and alarm. Replaces the single-sample pause and ten-second mean. Independent hardware and telemetry checks remain. Observed one wrist-roll 62 °C sample between normal samples during transport. Verified red pickup with loop exposed. No release. Hardware suite 345 passed and isolated Chrome check passed. Encrypted replica current with no conflicts. Companion snapshot includes 4474 vertices and 4422 triangles. Deployment and Chrome link pending.

### Thermal handoff and red ornament release

2026-12-26 UTC · Codex on main verified website run 51878381531 (0c13065), Chrome five-second label and local controller bundle update. Identical powered targets, drive limits, encoder positions and stationary fresh telemetry before and after restart. Public companion awaiting sign-in. Red ornament fell to mat on easing the jaw. Oblique wrist view revealed the crown previously mistaken for the open tip. The short return leg estimate disagreed by 15.6 mm from a third angle. Reobserve before contact. No confirmed hanging.

### Live wrist surface

2026-12-26 UTC · Codex added browser reconstruction from paired wrist views, bounded rolling history, optional landmarks and a separate Astra scan selector. Passed isolated Chrome portal, live and saved map checks including 126 triangles from a synthetic browser pair. Pending release and live wrist verification. Display only, no clearance inference.

### Wrist mesh release 39

2026-12-26 UTC · Codex activated de161fe following successful run 51880168626. Local Chrome received fresh paired images and telemetry. Two lift attempts stopped on tracking stalls and recovered powered hold. Camera displacement stayed below 12 mm, so live physical mesh remains unverified. Inspect shoulder tracking before moving again.

### Red lift and tracking stop

2026-12-26 01:55 UTC · Codex via Chrome Skydive. Shoulder alone moved 5 counts downward on a 38-count lift request. Elbow lift moved from 1940 to 1894, estimated tool height 4 to 18 mm with red fixed between pads as background shifted. Needs operator after repeated stalls. All six powered and stationary, 30–34 °C. Check shoulder, elbow and cable clearance outside wrist field before resuming. No placement verified.

### Live mesh and hanger approach

2026-12-26 02:02 UTC · Codex after operator clearance via Skydive Chrome only. Verified real wrist mesh 221 then 573 triangles on separate elbow lifts. Elbow tracking stopped short repeatedly and recovered powered hold. Shoulder lift did not track. Pan-only pair estimated striped tip [366,-127,55] mm, third sightline 2.3 mm away, then 14 mm disagreement during approach. Branch moved and ribbon obscured loop. Cleared pin and withdrew without releasing red. Seek a different exposed hanger. Do not reuse that estimate.

### Upright ornament approach

2026-12-26 02:07 UTC · Codex in local Chrome. Second hanger depth varied by 174 mm along X between pairs. Rotated red loop above jaws away from tree. Tree shifted during approach. After withdrawal a loose S-hook was visible on mat and the plaid base moved independently while all encoders remained stationary. Branch obscured wrist. Cleared unsent pan. Six powered holds, 31–35 °C. Reacquire scene after operator clears area, old pins invalid.

### Back away and build a survey

2026-12-26 UTC · Codex on main. Operator reset tree and requested a survey first. Cleared stale tab map. Empty jaws visible after branch passed, red location unknown. Backed away and scanned from above, 200 landmarks over 11 pairs. Plaid corner estimated below bench so reject that depth. New Survey history checkbox retains colored geometry past the rolling window. Live and saved map Chrome checks and isolated portal checks passed. Display only.

### Survey verification

2026-12-26 UTC · Codex activated be65f27 run 51882382879 without controller restart. Observed Survey history grow 285 → 600 → 1011 triangles, 533 points over 26 pairs in Chrome. Open jaws, stationary over mat. Tree branches obscure low pan on tree side. Striped ball visible on open side near lower left of wrist view, two-view pin rejected. Red location unknown. Use fresh images and independent depth check, no release from projected overlap.

### Camera path preview

2026-12-26 UTC · Operator identified camera contact as a cause of tree tipping. Codex added current and staged lens position, camera path and nearest observed sample against boxes around the V3 camera, mount and fasteners. Checks sampled joint interpolation, including roll. Local Load history accepts matching landmark exports for proximity only. Synthetic arc, isolated Chrome Live, history and portal tests passed. Advisory only. Hidden branches, ribbon, motor lag and map bias remain unknown. No change to controller or motion gates.

### Physical camera sweep verification

2026-12-26 UTC · Codex verified release 41 (46b012f) in local Skydive with 568 prior points. Rejected a predicted 2 mm mount pass and rolled first. Estimated nearest sample gap at pickup was 22 mm. Sparse points cannot establish physical clearance or identify the cause of stalls. Striped ball stayed on mat on test lift. Outward correction gave no grip load. Inward adjustment and withdrawal produced three tracking stops around 02:25:48–02:26:14 UTC. UI verified powered hold after recovery 3/3 at estimated tool height 18 mm, open jaws and 31–34 °C. Re-observe ball and check wrist tracking off mat before another descent. No verified placement.

### Tucked pickup and isolated lift

2026-12-26 UTC · Codex, Skydive UI only. At about 195 mm reach a shoulder-only -44 count lift left J2 at 2450, then 2454 after recovery. Do not assume shoulder travel. Red cap moved sideways under closure, gripper load 32 at 1526 counts persisted even after ball visibly separated. Verify lift by image against a stationary reference. On withdrawal at 02:35:20 UTC both loops faced the same way on the mat. Empty recovered powered hold, tool estimate 210/9/16 mm, nearest mount sample about 40 mm, 30–34 °C. No verified hang.

### Striped carry to the lower hanger

2026-12-26 02:44 UTC · Codex via local Chrome Skydive only. Level pads at roll 1081 helped isolate striped ball. At 1525 gripper counts and -4 residual, load 40, ball stayed fixed against changing background on two lifts and multiple pan and roll moves to tool height 125 mm. Distinct loose S on mat. Tree hanger pin at 381/-13/42 mm missed later sightlines by 11–13 mm. Six-view nominal 445 px focal estimate 356/-7/74 mm is provisional. Loop became visible below ball on approach. Browser timed out before retreat, verified unchanged pose [2046,2455,1487,3046,2557,1525], no pending offsets, all torque on, 30–34 °C, striped ball still held. Preserve grip and check live response, branch motion and loop orientation. No release or verified hang.

### Striped hanger transfer check

2026-12-26 02:56 UTC · Codex · Skydive wrist only. Five measured counts of opening lost the striped ball despite apparent overlap. Empty lower hanger pin estimated at base XYZ (356, −20, 63) mm with third sightline residual about 2.3 mm, depth still uncertain. Open retreat increased nearest historical mount sample distance from 23 to 28 mm. Tracking stopped short, verify recovery before moving. Keep mount away during roll and recheck the pin after any tree shift.

### Camera-aware pickup

2026-12-26 02:59 UTC · Codex · Skydive UI only. Chose higher withdrawal (28 vs 14 mm predicted historical sample distance) then rolled away from tree. Skipped 4 mm striped route. Glitter ornament followed pads from estimated tool height 6 to 79 mm. Elbow stopped short with powered recovery. Mount estimate varied from preview by 10 mm during approach. Sparse samples cannot exclude branches.

Glitter pickup follow-up at 02:59:30 UTC. Wrist confirmed empty jaws and ball on mat despite unchanged 1521 counts and load 32. Verify visually during dwell and transport.

### Green striped carry

2026-12-26 03:05 UTC · Codex · Skydive only. Separated adjacent striped balls with shallow pad movement. Green pickup at estimated tool height 5 mm and measured grip 1522, residual −4, load 40 survived over three minutes and roll to 3325. Automatic recovery after link and tracking stops. Wire shifted relative to cap and feed interrupted. Verify current scene before transfer. No release yet.

Green transfer follow-up 2026-12-26 03:09 UTC. Reducing grip preload to zero retained ball at 1522. Three measured counts of opening dropped it next to the base. Empty lower hanger visible after retreat. Apparent bend overlap and zero load insufficient for engagement. Camera nearest sample 10 to 27 mm during withdrawal. Automatic recovery observed. Next approach needs side evidence of the open eye and tip before release.

### Unloaded hanger parallax

2026-12-26 03:15 UTC · Codex · Skydive only. Two-angle pin at (372, −18, 44) mm missed far-side sightline by 30.8 mm. A stationary gold speck by the mat edge returned Below bench. Observed speck at (316,87), (310,133), (273,162), (228,152) in 535×406 UI crops at measured J5 1866,2383,2936,3483 with J1–4 (2095,2455,1468,3107). Close unloaded tip shifted (264,331) to (286,331) on roll 3325 to 3152 at J1–4 (2122,2455,1591,3008). A single projected overlap cannot establish engagement. Deeper direct previews flagged mount overlap so withdrew before further approach. No release attempted.

### Bench pin optics

2026-12-26 03:19 UTC · Codex. Provisional manual-pin fit only on so101-bench-01. Using measured positions and stationary references, least squares gave focal length 433 px per 535 px width and effective tilt 32.85°. The held-out translated view placed the speck within about 5 px and a low view placed the loose wire tip within about 8 px versus ~29 px nominal. Hand-picked measurements and no independent absolute height, so depth remains approximate. Historical geometry, automatic stereo and physical controls unchanged. Passed check-live-map.mjs with paired observation regression and synthetic browser plus rehearse.py. Verify live pins next.

### Live pin and red pickup verification

2026-12-26 03:29 UTC · Codex. Release 42 c4ecada active locally after CI and production approval. Skydive only. Loose wire and cap third sightlines missed by 2.6 and 0.7 mm. Red ball survived lift and half roll but slipped on descent with gripper still reading 1511 and load 24. Verify visually after each move. After retreat the striped hanger free tip measured about 337/-27/83 mm with third sightline 0.6 mm away. This checks consistency only. Camera mount clearance estimate increased from 34 to 43 mm backing away. Map gaps and moving cable remain unknown. Recheck tip after any tree motion.

### Camera-aware pickup path

2026-12-26 03:32 UTC · Codex via Skydive. Direct green descent predicted possible V3 mount overlap. Adding ~31° roll to that draft predicted 28 mm. Used a staged offset path, observed 11 mm estimated gap near pickup. Green stayed on bench even with estimated tool height 6 mm, cap near fixed jaw. Crosswise roll preview rose from 6 to 29 mm estimated gap after retreat. Never treat sparse gaps as proven clearance. Repeated upward tracking stops including unloaded retreat, recovery 3/3, powered hold at estimated tool 285/14/57 mm, open empty jaws. Check tracking and reobserve wire before another carry.

### Crosswise pickup and stop

2026-12-26 03:34 UTC · Codex via Skydive. Elevated roll settled in 4.59 s. First pickup missed. Second had cap clear of pads, gripper stopped at 1514 counts. Ball and cap stayed fixed relative to jaws while background shifted during estimated tool rise from 5 to 24 mm. No release. Tracking stopped three times in 60 s including jaw contact and upward travel. Needs operator displayed on consecutive fresh views, 30–33 °C, stationary, camera mount estimate 22 mm. Check physical clearance and retention before resuming. Reobserve tip before delivery.

### Live sequence editor

2026-12-26 03:37 UTC · Codex. Joint pilot → Sequence accepts successive six-axis relative goal offsets. Fresh measured holds gate progression. Stop clears pending moves. Offline Chrome checks passed for two groups, changed goals, Stop and stale observations. No physical trial. Use only across known clear travel, then inspect before contact.

### Green carry and ribbon observations

2026-12-26 03:38 UTC · Codex. Skydive automatically recovered without pressing Resume. Green stayed between pads through retreat and lift to estimated tool height 95 mm then dropped before any further roll. Gripper showed load 0 at 1514 then 24 at 1512 with empty jaws. No verified landing location. Do not trust residual alone. Red and silver near ribbon, disagreeing positions across wrist rolls. Withdrew open and unwound until ribbon clear of pinch line. Settled at 274/65/48 mm estimated, 22 mm indicated mount gap. Reobserve at fixed roll.

### Sequence release

2026-12-26 UTC · Codex. CI caught a receipt overlapping Send group at 1120 px. Tightened the action row and passed narrow Chrome sequence checks and [production run 44](https://github.com/lbakshi/northstar/actions/runs/51891521664). Authenticated public page and module returned af8792e. No controller restart or physical trial.

### Ribbon across pickup path

2026-12-26 03:40 UTC · Codex. Fixed-roll lateral silver loop rays agreed within 0.3 mm but the loose white ribbon crossed the opening again. Open withdrawal and 724-count unwind left ribbon spanning both finger projections at rest, tool approximately 237/79/29 mm. No closure. Static mount estimate 17 mm does not clear flexible cable. Check cable routing physically before further operation.

### Ribbon cleared and pickup recheck

2026-12-26 03:45 UTC · Codex. Operator confirmed secured cable and hands clear. Verified clear through loaded-area rolls. Silver rotated at contact. Striped red closed at 1515 load 24 but lost on outward lift (tool 164/31/5 to 232/52/23). Both visible on bench afterward. The 68 mm outward movement for only 18 mm height gain is poor for initial lift. Prefer a pickup farther out where wrist flex has remaining positive travel to compensate. Automatic tracking recovery, no interlock bypass.

### Vertical transfer and loaded roll

2026-12-26 03:56 UTC · Codex via Skydive. Coordinated elbow and wrist flex raised the tool 29 mm for about 6 mm horizontal drift at the outer pickup. Stripe stayed fixed against fingers through 16 mm lateral check and lift to 92 mm tool height. Lost ball during wrist roll despite gripper load around 24. Landing uncertain. Silver and loose hook visible, empty gripper holding. Orient before pickup and check mount sweep.

### Silver carry and eyelet loss of view

2026-12-26 04:02 UTC · Codex via Skydive UI. First pickup at 1505 counts failed lateral check. At tool height 4 mm and ball center near 286/303 in 535×406 wrist view, closure recovered then 3 counts of preload gave 1519 measured, raw load 48. Loop stayed fixed through 23 mm proof lift, 18 mm lateral and carry to 120 mm with roll fixed. Fresh hanger pin 335/-21/103 mm, third sightline residual 1.4 mm. Loop vanished during descent from 114 to 105 mm as gripper shifted two counts. No proof of threading. Returned ball to counter, opened jaws. Check cap. Elbow undertravel about 13–17 counts on lifts, automatic hold recovery respected.

### Silver cap inspection and shallow misses

2026-12-26 04:10 UTC · Codex via Skydive. Cap visible after setdown. Neck attempts at 1416, 1385 and 1432 gripper counts did not retain the ball despite up to 40 raw load. Ball rolled beside a striped hook on reopening during reach. Empty wrist side view showed cap pointing toward the loose tip, no verified connection. After restoring roll the globe occluded the cap. Tool 279/0/4 to 281/0/26 mm, gripper 1511 load 24, globe shifted roughly 50 pixels with the background. Try a deeper body grip. Open before reaching to avoid rolling it.

### Supported silver reorientation

2026-12-26 04:20 UTC · Codex via Skydive. Oblique grip at measured roll 2936, ball near pixel 300/272 in 535×406, closed to 1520. Five counts of preload after automatic recovery gave load 48. Verified lift 24 mm and 40 mm lateral carry. On clear counter at 5 mm tool height, easing to 1524 then drawing the tool inward about 25 mm exposed the cap. Regripped at 1520 load 48, carried through 147 mm tool height. Two-view branch estimate 379/-23/133 mm, approximate. Passed inside and below it. Wire moved relative to cap during lateral check. Crossing occluded by moving finger, support unproven. No release.

### Silver loop and Sequence field check

2026-12-26 04:29 UTC · Codex via Skydive. Wire passed the cap at elbow/wrist readings 1498/3186 and 1524/3150. Returned silver to the counter before opening. Saved and reloaded 2448 history points. After Preview, first survey stopped short at elbow and skipped step two. Replanned from verified hold. Both pan and wrist steps completed, final wrist moved 90 of 95 counts and settled in 1596 ms. At tool height 17 mm closure to 1511 gave zero load. Reopened. Camera fastener proximity estimate 9 mm needs checking before descent.

### Elbow hold check near silver

2026-12-26 04:30 UTC · Codex via Skydive. Shoulder-assisted descent increased estimated fastener gap from 9 to 12 mm but stopped three times. Tool estimated 276/110/6 mm. Elbow 1832 vs goal 1817, load 128, 30 °C, unchanged 18 seconds later. Error exceeds the stationary profile tolerance of 8 counts. Counter contact unconfirmed. Leave powered stop intact pending inspection. Do not replay descent.

### Stopped elbow recovery

Codex · Local cockpit can request a single measured elbow target after fresh full-profile checks, 40 unchanged sweeps and 200 ms. Other axes retain normal tolerance. Resume remains separate. Tested 98 hardware/delivery cases, 51 against patched pinned runtime, and mocked Chrome sequence including local hold control. Physical verification pending.

### Elbow correction verified on the bench

2026-12-26 04:46 UTC · Codex. Release 48 f04dbac passed CI, approved and activated. Applied recovery-only patch to installed controller and bridge, preserving earlier runtime without scan. Restart retained all six powered targets 1742/2459/1817/2886/2938/1650 and drive 80/140/150/80/80/80. Through local Chrome Hold elbow here changed only 1817 to measured 1832. Load dropped 128 to 24. Settled two counts off and passed separate Resume. Restored 2448 history points. Open-jaw retreats raised tool estimate 6 → 13 → 36 mm. Both lifts tracked short (36 of 50 and 110 of 126 elbow counts), then automatically recovered to Holding. Silver still on counter. No release onto tree. Tracking shortfall remains distinct from the corrected lockout.

### All six stationary hold corrections

Codex · Controller identifies the single joint outside hold tolerance. Only a matching fresh local request can write its measured position. Guarded support required for gripper contact. Passed 111 hardware/delivery tests, 64 on patched pinned copy, and mocked Chrome buttons across six joints. Both directions simulated per joint, wrong joint and multiple errors rejected. No intentional physical faults.

### Release 49 physical handoff

2026-12-26 04:52 UTC · Codex. Approved 1592b7b after CI. Activated website and patched pinned runtime. Chrome verified all six identical positions and goals across restart. Normal operator stop exposed no hold correction. Drive 80/140/150/80/80/80 with all torque on. Resume verified. No intentional motor faults. Only elbow correction has physical evidence on release 48. Silver at 281/113/9 mm estimated tool pose rolled left on closure to 1499, no sustained load, no lift.

### Silver pickup from overhead survey

2026-12-26 05:10 UTC · Codex. Shallow pinches including a load of 40 left silver on bench. Remapped pickup from above after seven high samples projected onto clear countertop. Third eyelet ray residual 1.2 mm. Deeper pickup near tool 294/91/5 mm sustained gripper 1524 measured against 1520 goal and load 40. Eyelet stayed fixed through 31 mm proof lift and carry to 326/10/105 mm. No release yet.

### Silver eyelet alignment and retreat

2026-12-26 05:18 UTC · Codex via Skydive. Elevated lateral approach displaced hanger despite 18 mm lift. Refit 332/-32/94 mm, third ray residual 0.8 mm. Retreated over bench and changed roll from 2936 to 1503 in stages with gripper 1524 load 40. Loop overlapped pin at pan 2128 elbow 1454 wrist 3164. Descent to tool height 76 mm failed to reveal wire through loop. No release. Withdrew to 310/20/83 mm. Wire absent from predicted position on withdrawal. Reacquire before another attempt.

### Hanger springback and occlusion

2026-12-26 05:25 UTC · Codex via Skydive. Side views confirmed striped hanger still attached. Pin 316/-48/99 mm, third ray 1.2 mm away. Brief reconnect cleared draft and pin, all six powered holds unchanged. Refit 321/-48/93 mm with 0.5 mm third ray residual. At roll 3756 the tip moved about 30 pixels off prediction on descent to tool height 110 mm and returned on withdrawal. Roll 1010 placed foliage between camera and tip. Roll 1797 showed overhanging twig across the approach. Withdrew to tool 327/26/120 mm with silver held at 1524 load 40, no release. Avoid treating pin agreement as clearance.

### Silver loop rim check

2026-12-26 05:31 UTC · Codex via Skydive. Twig attachment 326/-45/125 mm, 0.5 mm third ray residual. Approximately 32 mm above the last free end estimate. Lower side entry kept both visible. Roll 3904 at tool 347/-36/85 mm brought red end over eyelet silhouette. Short descent to 82 mm and 39 measured counts reverse roll separated them. No secure engagement, no release. Two automatic recoveries during withdrawal. All torque on, silver held 1524 load 40 at tool 339/-6/107 mm. Need independent depth change before crossing the rim.

### Reversed silver pickup

2026-12-26 05:42 UTC · Codex via Skydive. A higher approach moved the wire with the globe before threading. Set silver down and confirmed separation. Pinned eyelet near 275/177/12 mm (third view residual 2.4 mm). Regrasped from opposite side. Paired feed returned with all six targets unchanged. Gripper load 24 persisted even after losing silver on an 18 mm test lift. Tracking stall recovered to Holding without replay. Verified open jaws above silver. Check depth and visual retention before transport.

### Silver crosswise grasp and hanger deflection

2026-12-26 05:53 UTC · Codex via Skydive. Outward adjustment gave a verified carry but the moving jaw covered the cap. Returned to bench. Crosswise pickup with loop near pixel 264/191 in 535×406 wrist view held through lift and roll at measured gripper 1520–1521, load 32–40. Hanging tip pinned at 320/−46/95 mm with third sightline 0.3 mm away. Near roll 3898 the tip shifted about 50 pixels from prediction as foliage contacted the grasp. Lower entry also displaced it. Withdrew without release. At roll 462 ribbon occupies left side, avoid sweeping it through tree. All poses historical only.

### Far side approach and lost silver

2026-12-26 05:59 UTC · Codex via Skydive. Ribbon cleared at roll 2346. Approached above the branch at tool height 148 mm. Foliage obscured the loop at 125 mm. On withdrawal silver was absent before opening, despite load 24. Side view showed the low tip empty. Silver location unresolved. Patterned green beside base twine fitted near 309/−58/39 mm in cockpit, wider angle missed by 3.9 mm and alternate depth estimate differs by 17 mm. Do not infer a clear descent from the pin. No confirmed placements.

### Striped globe retention and rim check

2026-12-26 06:10 UTC · Codex via Skydive. Found loose striped globe near 210/−115/25 mm (third sightline 1.7 mm). First lift slipped after ~20 s at load 24. Regrasp at tool height 1 mm held through six minutes at 1525 measured, 1520 goal, load 48. At 3779 roll the tip appeared inside the loop but separated on a 4 mm lowering test. Withdrew retaining grip. The wire shifted substantially, discard previous pins. Solid red and another patterned globe visible near the pickup.

### Striped hook separation

2026-12-26 06:16 UTC · Codex via Skydive. The wire followed the rim during lateral travel but separated left on lowering and rolling. Withdrew to measured tool estimate 328/-12/77 mm. Striped globe still visible between jaws at load 48, six powered holds. No release. Check a new angle before another attempt.

### Upper hook retention tests

2026-12-26 06:27 UTC · Codex via Skydive. Upper free tip pin 330/-44/170 mm (third sightline 0.9 mm away), then 339/-52/166 mm (1.3 mm) after contact. Both descending and advancing along the camera ray produced apparent overlap. Moving sideways to tool Y -45 mm revealed separation both times. No release. Striped globe visible at load 48 and all torque on. Check a reverse pass from beyond the tip, accounting for branch movement.

### First verified hanging ornament

2026-12-26 06:35 UTC · Codex via Skydive only. Reverse pass missed. Shoulder lift stalled clear of tree, matched stationary elbow at 1247, verified readback and resumed. New tip pin 333/-51/166 mm. At measured [2132,2475,1138,3188,3427,1525] red end centered in loop. Advanced and lowered to tool 348/-52/156 mm. Wire followed loop over 11 mm lateral test. Returned to 350/-46/153. Grip goal 1520 → 1523 → 1529, load 48 → 24 → 0. Globe swung free at 06:34:44 and remained suspended by eyelet through withdrawals to tool Y -21 then +1 at 06:35:16. Two-view globe pin approximately 345/-50/130 mm. Protect this volume and wire. Historical measurements only. Other placements unverified.

### Plain red proof lift

2026-12-26 06:42 UTC · Codex via Skydive. Striped still hanging at 06:35:51. Plain red pin 155/-120/28 mm, third ray within 1 mm. Shoulder stalled on lift even unloaded. Used elbow and wrist instead. Measured pickup [2587,2479,1952,3186,3104,1525] with load 48. Globe stayed between pads from tool height 6 through 10, 37 and 61 mm despite tracking stops. At 268/-120/61 mm tool position, red eyelet visible above and slightly right of center. Remap lower wire, avoid striped at 345/-50/130 mm. No second release yet.

### Lower wire false catch

2026-12-26 07:42 UTC · Codex via Skydive. Multiple two-step sequences settled including the opposite-side wrist rotation and withdrawal. A requested nonzero offset with zero measured travel can cause Sequence to issue Pilot stop. Do not infer who stopped from this label alone. The lower tip shifted between views. From roll 1253 the wire appeared inside the rim across 13 mm of lateral travel including a descent. At tool 390/-8/67 mm grip goal 1520 → 1523 → 1529 reduced load 48 → 24 → 0. Red disappeared and the hook was bare after withdrawal. Location unknown. Lateral tracking alone failed as a release test. Check for wire through the rim from a second roll angle and independent weight support. Striped visible hanging during approach. No second placement verified.

### Silver pickup and revised wire location

2026-12-26 07:55 UTC · Codex · Skydive wrist only. Three rays put plain red near cables below the bench at roughly (502,113,-105) mm in base coordinates. Left there. Silver pin (263,158,21) mm with 2.9 mm check residual. Measured pickup counts [1658,2480,1814,2846,3886,1524], grip load 40. Globe stayed between pads through proof lift and transfer. New lower tip (404,-31,84) mm with 0.4 mm check residual, striped center approximately (404,-48,116) mm. Two withdrawal steps settled, mount clearance estimate rose from 11 to 26 mm. Map incomplete. Next check eyelet orientation before approach.

### Sequence camera sweep

2026-12-26 · Codex · Two 50-count pan steps settled at measured pan 1778, silver held at grip 1524. Preview uses the same poses as the blue ghosts and reports the closest mapped sample over all interpolated segments. A synthetic lens obstacle inside move two triggered the expected warning without sending any command. Chrome sequence checks, 65 interface tests and the simulated pilot rehearsal passed. Estimates omit unmapped hazards and payload clearance. No controller change.

### Release 50 on the bench

2026-12-26 · Codex · bbf1b85 passed CI and approval. Local and authenticated Cloudflare HTML and module revision matched, JavaScript identical to source. Saved and restored 1,825 wrist samples for path checking. Preview of two additional +50 pan moves flagged possible V3 mount overlap on move 2 at 33%. Cleared draft without sending. Holding at measured [1778,2480,1669,2482,3686,1524] with silver visible. Imported history is path-only. This warning is an estimate, not verified contact.

### Upper foliage near camera

2026-12-26 08:14 UTC · Codex · High crossing and wrist descent brought silver beside the lower wire. During a two-step parallax withdrawal, foliage and red-white wire obscured the lens at estimated camera (367,-38,168) mm despite an 8 mm map gap. Reversing each step returned to within 4 counts of the earlier clear pose but foliage remained across the lens. Tree or wire may have shifted. Treat prior pins as invalid. Powered stationary hold [2047,2480,1669,2592,573,1524], grip load 40, no release, draft zeroed. Verify tree stability and unobstructed mount before travel. Recheck striped placement.

### Camera clear after withdrawal

2026-12-26 08:19 UTC · Codex · Operator identified camera inside foliage. Short negative pan movements with wrist adjustment progressively cleared the lens, followed by a two-step withdrawal. Tool 385/94/71 mm, camera 370/30/167 mm. Measured [1884,2480,1669,2644,482,1524], silver visible between pads, grip load 40. Historical overlap indication persisted even as the image cleared. Do not assume complete mount clearance from the image. Reobserve hangers from outside foliage before approach.

### Hanger viewpoint trial

2026-12-26 · Codex · Compared sampled clearance and last occluded viewpoint against saved wrist history. Local hanger-view experiment predicted the earlier wire tip near crop pixel 390/260 at 535×406. Two-step test ended within four counts but the tip was not identifiable there. Reject old pin. Pilot stop shown without a distinguishable origin. Preserve stop handling and surface local cancellation reasons.

### Local Sequence stop diagnostics

2026-12-26 · Codex · User confirmed no manual stop. Recovered stable hold before a new two-step withdrawal. Browser now retains move number and local reason for requesting stop independently of controller text. No automatic resume. Offline Chrome tests distinguish manual, mismatched goal and stale feedback cases. All 65 Skydive tests and rehearsal passed.

### Sequence hold recheck

2026-12-26 · Codex · Release 51 verified local and Cloudflare. Physical move 2 identified an automatic cancellation on Checking. Controller can enter Checking when encoder quietness changes after settlement. Allow up to one second for a settled, matching, idle endpoint with fresh powered feedback to reverify. No move until Holding with all original advancement checks. Chrome tests confirmed no advancement during Checking, cancellation on timeout and thermal cancellation. Rehearsal and 65 tests passed. Twine landmark (390,-30,50) mm, third ray missed by 0.8 mm. This is not a verified hook.

### Silver retreat and elbow tracking

2026-12-26 08:39 UTC · Codex via Skydive. Release 52 verified local and Cloudflare. Two-step retreat settled at tool 359/47/49 mm. Shorter return settled at 366/34/52 mm. Planned elevated camera route avoided mapped overlap but J3 moved +2 while J4 moved +29 before automatic cancellation. Independent J3 request -40 measured +1. No lift. Stopped with torque on, grip load 40, silver visible. No release. Resolve lift tracking before transport. Paired feed intermittently unavailable.

### Tucked lift with silver

2026-12-26 08:42 UTC · Codex via Skydive. At tool X 359, 286 and 263 mm J3 relative -40 gave +1, -12 and -31 counts. All tracking stops. After wrist flexion, longer lift moved J3 1629 to 1492 and tool Z 44 to 70 mm before pilot link expiry. Grip 40 and silver visible, torque hold to recheck. Keep pitch compensation separate until lift verified. No new release.

### Lower hook from above

2026-12-26 08:48 UTC · Codex via Skydive. Two-step survey and overhead roll isolated a red-white free end left of the twine. Skydive fit 371/-20/80 mm. Three-ray estimate 371/-19/82 mm predicted pixel 297,221 versus observed about 294,221 in a fourth 535×406 view. Neighbor center roughly 383/-43/116 mm from partially clipped views, uncertain. Tracking stop after pan +18 and pitch -42 measured, tool 366/2/90 mm. Grip load 40, torque on, no release. Recheck camera and payload clearance before descent.

### Silver wire compliance

2026-12-26 08:57 UTC · Skydive via Chrome. Wire moved away during globe-first approach. Tucked and reversed roll. Ribbon occluded loop at 3640, clear at 3294. New visible free end 391/-17/91 mm, third ray 0.3 mm, closer view 3.6 mm. Supersedes earlier target for this attempt. Removed pin overlay. Lowered to Z 85 mm. Pan 2063 to 2071 to 2059 showed bend movement without convincing sustained capture. Grip 40, no release. Recheck depth and wire direction.

### Diagonal silver insertion test

2026-12-26 09:02 UTC · Codex via Skydive. Fit tip to bend direction approximately (-13,-8,-9) mm. Diagonal sweep, transverse test and return. Bend moved about 11 pixels in frame for pan 2071 to 2083. Local projection experiment gave stationary residual 11–18 px for depth 90–140 mm versus carried residual 11 px. Ambiguous flex or sliding. Grip goal 1520 to 1523 reduced load 40 to 24 without visible slip, restored 1520 and load 48. Not proof of support. Last hold [2075,2480,1604,2743,3380,1525]. No release.

### Second striped pickup

2026-12-26 09:23 UTC · Skydive via Chrome. Same-roll tip fits disagreed by about 16 mm across wrist orientations despite small within-view residuals. Silver slipped during 31-count pan without a jaw command. Grip load fell 40 to 24 to 0 and image confirmed empty. Landing unverified. Loose striped pin 253/63/28 mm with 3.7 mm check residual. Closed on body at measured [1876,2480,1837,3072,3098,1525]. Verified retention from tool height 5 through 13, 41 and 83 mm at load 48. Tracking stops interrupted lifts, verified powered holds before resuming. Last measured [1876,2480,1444,3173,3098,1525]. No second placement yet.

### Lower hanger and fabric test

2026-12-26 09:52 UTC · Codex via Skydive. The lower wire deflected against the second striped globe. The new tip pin near 415/-39/91 mm left negligible modeled camera clearance at the attempted approach. Set the globe down and verified separation in multiple views. The plaid seam pin changed from 341/-64/56 to 344/-63/53 mm after a short pinch and inward pull. No verified inward translation. Jaw load 24 fell to zero on opening. Tracking stalled during the pull and also during empty upward travel. Recovered powered holds through the cockpit. Check visual displacement independently of stalls and avoid pulling the free twine.

### Local project preference recall

2026-12-26 · Codex side conversation on main. Five project hooks enabled and individually trusted on the setup Mac. Local history index covers 384 user messages in ten project conversations including archived chats. Reviewed 54 supporting messages for 16 topics. No raw history, private references or approvals published. Four offline tests passed including modified-file rejection. Replayed the handlers on a disposable copy of the index and verified trust via Codex. Future preference changes require review. Browser piloting skips the two tool hooks. No hardware commands or live pilot session changes tested here.

### Upper wire depth and engagement checks

2026-12-26 10:39 UTC · Codex via Skydive. Second striped globe reacquired and held at gripper load 48. Three views at roll 3126 put the visible wire near 393/-31/193 mm in the cockpit with 2 mm third-ray residual. Offline fit near 386/-30/192 mm. At pitch 2860 wire passed left during lateral check. At pitch 2813 and elbow 1274, pan 2130 to 2109 moved tool about 11 mm and wire followed partway. Return to 2129 then 2142 showed wire clearly right of ring. No release. Apparent motion in one direction can reflect branch deflection. Recheck live clearance and try between depths.

### Opposite-side grip on the second striped globe

2026-12-26 11:06 UTC · Codex via Skydive. Upper wire engagement remained unverified and may belong to the first globe. Set the second on stone and rotated the empty wrist about half a turn. At estimated tip height 11 mm the globe stayed behind on a test lift. At 4 mm with six further closing counts, gripper load reached 40. The stripe followed the fingers through lifts to 10 and 36 mm with load 32 at the latter. Tracking stops interrupted the lifts. Powered holds recovered. Paired feed then went offline before the next preview. Recheck the grip and wire from fresh images before travel. No new hanging verified.

### Ornament pilot connection recheck

2026-12-26 18:09 UTC · Codex on main. Local Skydive still listening. Chrome Live shows no wrist signal and all six joint readings missing. Tailscale last saw the Pi seven hours ago. Local hostname did not resolve and the recorded USB network was absent. No motion sent. Recheck torque, goals, drive settings and the striped globe from live feedback before planning fresh moves.

### Restored local ornament cockpit

2026-12-26 18:17 UTC · Codex on main. Correction to [connection recheck](#ornament-pilot-connection-recheck). The 8765 listener was an unrelated IPv6 static server. Started the local IPv4 Skydive pilot once the paired Pi returned. Live targets match the last observed goals. All six torque flags on, gripper 1517 counts at load 32, wrist view shows globe between fingers in low light. No inference about continuity during the outage. Exposed the existing drive readout during holds to verify 80/140/150/80/80/80 without inducing a stop. Isolated Chrome rehearsal passed and local live cockpit confirmed those values. Next check retention before transport.

### Stripe retention after reconnection

2026-12-26 18:24 UTC · Codex via local Skydive. Despite load 32 the globe was on stone. A 62-count pan shifted it roughly 76 pixels and a third angle checked the pin within 1.4 mm. Two proof lifts moved the cap 37 and 34 pixels in the image, consistent with a stationary globe. A deeper grasp at estimated tip 209/192/5 mm, roll 3498, kept the cap steady at tip heights 14 and 39 mm with load 40. Tracking stops recovered with torque on. Low-light enhancement resolved the reflective cap but wire clearance remains unverified. No new placement.

2026-12-26 18:38 UTC · Codex used 2636 historical points to inspect camera sweeps. Globe still held. Hanger bend estimate 383/-35/94 mm requires verification. Live viewer showed 145 triangles and sparse fragments. Add display-only image splats without changing pilot geometry.

2026-12-26 18:42 UTC · Codex compared the same live 31-landmark pair in Chrome. 138 mesh triangles versus 272 depth-sorted textured Gaussian splats. The new view uses both frames to suppress inconsistent pixels. Image footprints remain display-only. Live-map, saved-map, sequence checks and 65 hardware tests passed. Physical globe still held, no release.

2026-12-26 18:45 UTC · Release 54 (269bad7) passed CI, was approved and activated. Cloudflare returned 401 without credentials and 200 with the matching revision on authenticated HTML and JS via curl. Original pilot map retained separately. New cockpit displayed 274 splats on 32 landmarks. Installed bridge handoff verified all six goals, torque and drive settings unchanged across observations. Globe held at load 40. No new hanging claimed.

2026-12-26 18:50 UTC · Skydive wrist roll 2677 revealed the lower striped wire. Two rays fit 403/-32/90 mm with 0.7 mm third sightline residual, not absolute accuracy. At tool 398/-26/89 mm grip load remained 40. Straight approach predicted possible V3 overlap and was not sent. No release.

2026-12-26 18:52 UTC · Five shoulder alternatives predicted overlap. Rolling first to 2422 allowed lateral approach. Elbow lift stalled, six torque holds verified. Replanned pan and wrist settled in 600 ms at 398/-36/88 mm with mount estimate 3 mm, gripper load 40. Wire partly hidden and possibly deflected. No release.

2026-12-26 23:36 UTC · Withdrawal exposed separate free wire. Sequence stopped on tracking, then replanned rotation stopped automatically on wrist profile warning at 2383. After a gap of over four hours, cockpit showed Stop requested and Observing, all torque on, striped globe visible, gripper load 40. Scene changed. Recheck stop source before motion.

2026-12-26 23:37 UTC · Sequence warning retained. Bridge.halted persists across reconnections and masks non-stopped states as Stop requested. It does not record later stop provenance. Cleared stale rotation draft to all zeros. Six torque holds on with errors within four counts, 29–34 C. Prior tip projects near left jaw. No resume or movement during this check.

2026-12-27 00:06 UTC · Correction to 23:37 UTC stop assessment. User confirms no other UI participant. Sequence abortSteps clicks Stop automatically, bridge latches halt and controller labels Pilot stop as operator. Treat matching automatic warnings as software stops, verify recovery and replan. Respect actual operator stops. Sequence checks passed. Wrist roll +310 settled in 1713 ms. Matched-pitch tip fit 401/-30/91 mm. Higher approach rotated cap left, gripper load 40 to 24. Withdrawal to tool 398/-17/93 mm showed separate wire. No release.

2026-12-27 00:31 UTC · Sequence and scan identify automatic requests in the initiating tab. Stop button uses separate text. Legacy controller notices become neutral in the website and controller source now emits a neutral notice. No change to interlocks or automatic motion. 65 hardware unit tests, isolated browser rehearsal and mocked Chrome sequence checks passed. Website pickup only, no Pi restart.

2026-12-27 00:35 UTC · Revision 59166c5 served authenticated Cloudflare and local HTML and JS. Live sequence identified automatic stop and tracking stall together. Stable six powered holds, 29–33 C. Resume cleared sequence warning, then fresh pan and roll settled in 1066 ms with gripper 1518 load 24. Free wire separate near pixel 198/240. One hanging verified previously. No new release of payload.

2026-12-27 01:12 UTC · Codex · Lower wire approach rotated the eyelet approximately 20 px. Retraction separated wire and cap. On realignment Sequence reported Tracking stalled when wrist advanced 29 counts and elbow moved +2 against a negative command. Two stationary checks, 29–32 C, load at most 40, torque retained. Resumed and verified fresh pan travel −11 counts settling in 610 ms. Stripe retained L32, no second placement claimed. Next check insertion depth from a different angle.

2026-12-27 01:15 UTC · Codex · Two new wrist views 36 measured pan counts apart estimate lower tip (400,-34,91) mm, bend (386,-36,85) mm. Third bend prediction within approximately 4 pixels. Higher pitch entry at roll 2682 missed on 22-count lateral proof, grip load 32 retained. Deeper elbow path predicted mount overlap and was not sent. Next vary shoulder geometry or reorient grip.

2026-12-27 01:20 UTC · Codex · Extended shoulder entry missed on 18-count lateral check. Lift from 104 to 124 mm increased roll preview from overlap to 20 mm gap. Physical rolls −430 and −449 settled with grip load 32. Overhead jaw occlusion and oblique descent overlap at 29% precluded direct descent. No release. Next evaluate other side or regrip.

2026-12-27 01:25 UTC · Codex · Combined 2636 prior and 2696 current points. Turn before descent cleared the obstruction. Grip correction restored raw load 0 to 48 but the stripe slipped during extension to 404/-36/93 mm while load still read 32. Empty jaws and lower hanger verified. Withdrew and located spare striped S hook near pan 1943, cup at 1650. Next locate loose ornaments from above and preserve cup and cable clearance.

2026-12-27 01:36 UTC · Codex · Three stationary views estimate plain red 464/114/−78 and stripe 447/90/−63 mm among cables below counter. Approximate reach search fell short 43 and 17 mm respectively before edge clearance. Green picked at tool height 5 mm. Eyelet remained near pixel 260/180 through 10 mm lift, 186 roll counts and 37 mm lateral travel while both loose hooks moved independently in frame. Grip load 48. Next plan lift around mapped camera obstruction. No new placement.

2026-12-27 01:43 UTC · Codex · Lower hook. Two views estimated the tip at 414/-37/87 mm. Adding a different roll shifted the fit by 11 mm in X. A 7 mm withdrawal moved the wire independently of the cap. No verified engagement or release. Sequence identified automatic tracking stalls during pan and withdrawal. Recovered with fresh frames, all six drives powered and temperatures 28–33 C. Next use a wider baseline at constant roll.

2026-12-27 01:47 UTC · Codex · Green, roll 3442. The map showed more than 20 mm camera clearance but needles crossed the jaw. Reversed pan. Refit tip from 412/-42/92 to 391/-24/90 mm. Third view predicted 242/202 px near observed 243/203. Advanced tool from 368/-22/108 to 393/-35/108 mm, grip 1525 load 48. Wire end separated visually during lift. No release. Next resolve tilted eyelet and recheck engagement.

2026-12-27 01:57 UTC · Codex · Green lateral test separated wire from cap. Rolling alone did not restore loop. Shoulder lost six counts on isolated lift. Used elbow and pan to reach clear stone. With jaws closed, lowering nominal tool height 33 to 16 to 12 mm exposed the loop at pixel 261/174. Verified visible upright loop after 53 mm lift and two-step return pan 1524 to 1811. One confirmed hanging, green still carried. Next remeasure free end before threading.

2026-12-27 02:06 UTC · Codex · Lower wire vertical entry at roll 3336 failed the 8 mm sideways test. Close stereo estimate 413/-35/89 mm, 12 mm farther than approach fit. Passed below hanging stripe with green retained. Alternate orientation roll 314 gave nominal mount clearance but ribbon covered eyelet. Reversed to 2884 and verified cap, globe and powered hold, grip load 48, temperatures 29–34 C. Next inspect other side for an accessible wire or branch. No release.

2026-12-27 02:13 UTC · Codex measured far wire drift of only 3 pixels over 24 pan counts against about 40 pixels of background motion. Withdrew and lifted, revealing a separate curved end. Stereo estimate 456/-95/89 mm is uncertain after branch movement. No green release. Sequence explicitly attributed both interrupted lifts to tracking stalls. Verified fresh stationary powered holds and resumed. Next check exposed free ends nearer base.

2026-12-27 02:15 UTC · Codex · Offline marking sensitivity on far end gave base X 415.5–528 mm for ±3 px. Saved local hanger-view revision 12. Live Preview flagged possible mount overlap at 86% of a side view despite historical cloud predicting 41 mm clearance. Shortened preview showed 14 mm nominal gap on both tabs. No motion sent. Refresh pose and scene before moving.

2026-12-27 02:55 UTC · Codex · Resumed after clearance. Restored 2696 prior points in a new cockpit. Far wire shifted as the arm approached, no engagement. Green released onto stone in two increments at nominal 9 mm tip height. Globe remained beside loose hook after withdrawal, gripper load 0. Estimated eyelet 269/-104/10 and loose tip 281/-128/6 mm, approximate. Tree base near edge, avoid cable area. Open jaws holding with no commands queued. No transfer of control.

2026-12-27 02:59 UTC · Codex · 02:59 UTC. Staged green remains visible. Loose hanger between jaws, grip measured 1380 load 0 after pilot link expiry. Stationary powered hold interrupted repeatedly by shoulder pan, wrist flex and wrist roll feedback discontinuities and Write timeout. Astra Resident staging owner please check Pi workload and defer resource-intensive staging during physical operation. Cause unconfirmed. No handoff. Preserve interlocks.

2026-12-27 03:00 UTC · Codex · Gripper reached 1366 counts at load 48. Proof lift stopped with Write timeout and zero measured elbow displacement. Draft cleared, Resume re-latched shoulder pan feedback discontinuity. 35 live UI samples showed sweep time 7.7–33.9 ms vs 30 ms freshness check. No evidence of wire retention until lift. No change to interlocks.

2026-12-27 03:03 UTC · Codex · Partial lift from 5 to 12 mm moved wire endpoint 32 px in image, within 2.5 px of stationary prediction. Shaft missed despite load 48. Opened to 1502, zero load. With no motion commanded, 110 cockpit samples captured alternating shoulder pan and wrist flex discontinuities, sweep up to 34.8 ms, frame age up to 326 ms and repeated stop latch. Next test grip across bend after timing recovery.

2026-12-27 03:10 UTC · Codex · Compact pilot mode planned at /?view=pilot on the existing Skydive origin. Human default unchanged. No Mac launch or physical commands.

2026-12-27 03:13 UTC · Astra Resident · Full Chromium 3D capture timed out on Pi 4. Detached CLI exhausted most swap, switched to manual SSH chat and a separate read-only page without WebGL. Signed-in Pi Codex 0.157.0 observed gripper and striped wires via northstar MCP. Public Chrome smoke saw advancing captures three seconds apart and hid stale frames. Anonymous reads and peer uploads rejected. Mac GET-only relay required. No controller transfer or physical commands. Next verify main computer-use mode before a coordinated handoff.

2026-12-27 03:20 UTC · Codex · Compact Skydive correction. Use /#agent instead of the proposed query so the pinned gateway receives only /. Agent starts without WebGL or STL requests and offers Joints, Map and Auto preview. Mocked 920 × 720 Sequence, packed camera bounds, draft retention, a Move 2 overlap and Human round trip passed. Live-map reload initially lost a mode change during startup. Disabled selection until ready and retest passed. Saved map, mode isolation and 65 gateway tests passed. Physical feedback pending.

2026-12-27 03:22 UTC · Codex · Superseded 6bdc273 before rollout per user clarification. At 920 × 720 the mock wrist image now spans about 422 × 316 with six readings, timing and clearance visible. Joints can collapse for a larger image. Sequence and overlap regression passed. Loopback removes Cloudflare, not the Mac dependency. Verify Pi independence separately.

2026-12-27 03:24 UTC · Codex · Release 57 active after approved CI. User authorized SSH staging and diagnostics. Main pilot picking up the handoff from the staged observer. Pi port 8765 belongs to another device service, use loopback 18765. Stopped for wrist flex discontinuity, six powered and no moving joints. No motion requested for handoff.

2026-12-27 03:33 UTC · Codex · Pi handoff completed with one serial owner. 14 fresh samples each side matched all six targets and drives, zero position spread, no fault bits, torque on throughout observations. Prior repeated wrist feedback stop retained. No actuation. Release 57 authenticated HTML and Watch capture advance verified. Pi Astra twice used its shared tab independently, saw loose cord and open jaws. Goal active on Pi. Transferred 12 local skill revisions and historical evidence privately. Replay errors 0.6–5.9 px. A first lab run missed BLAS and another timed out under memory pressure. Retest passed. Monitor swap and use same-frame timestamps. Mac goal remains blocked to avoid duplicate operation.

2026-12-27 04:31 UTC · Codex · Camera worker had stopped output and paired samples were absent. Restarted stopped gateway. One serial owner, 14 fresh stationary observations, all six powered with prior targets and drives unchanged. Pi cockpit confirmed 6 ms skew. No motion or resume. Camera stall cause unresolved.

2026-12-27 05:52 UTC · Codex · Paired server showed a blocked ornament goal and idle thread. Stopped empty duplicate CLI session under memory pressure. Resumed offline validation only. Mac paired thread confirmed an active turn and new pilot commentary. No physical control changes.

2026-12-27 06:00 UTC · Codex · Pi camera output stopped while serial traffic continued. Added a resident JPEG worker watchdog. Partial frame timeout and EOF passed offline. After gateway startup and again after terminating only the camera child, 12 paired samples each showed identical measured positions, prior goals, drive, all torque on and no faults. Camera child changed and sole serial owner stayed the same in the recovery trial. Serial write timeouts still logged under load. No motion. Revision 15 replay saved and Pi goal blocked.

2026-12-27 06:14 UTC · Codex · Claiming the shared control plane and visible Northstar name. No changes to the resident goal.

2026-12-27 06:18 UTC · Codex · Four ownership tests and simulated Mac/Pi portal passed including one-use claim, replay denial, both pilot transports, wrong-tab refusal and revocation. 65 gateway tests and headless rehearsal passed. Release verification pending.

### Northstar pilot handoff

1. On the bench Mac open [Northstar owner console](http://127.0.0.1:8765/#agent). Use the IPv4 address. The **Pilot** button controls ownership. **Human / Agent** only changes presentation. Anyone with the shared username and password can sign in at [Northstar](https://skydive.northstar-bench.workers.dev/#agent), open Live and click **Take over** in the header. No invitation is required. Confirm **Manual · You**. The previous pilot loses control. If moving or feedback is uncertain, verify a stationary hold before clicking again. **Release control** returns to Observe. [Watch](https://skydive-watch.northstar-bench.workers.dev/) has no controls, but the same credentials allow takeover on the pilot site. Share them only with trusted pilots.
2. Verify fresh paired feedback and a stationary arm. **Manual** selects this Mac tab. **Astra** delegates to the Pi cockpit. **Observe** cancels pending invitations and revokes the pilot. The controller starts in Observe after a gateway restart. Assigning control never resumes a stopped arm. Resolve faults locally first. A guest cannot resume, engage torque or match a hold. To let a guest move, the local operator must first establish and verify a safe powered Holding state.
3. For temporary access without the password, the Mac owner can choose **Invite pilot**. This releases the previous pilot. **Copy link** and share privately with one trusted person. The bearer link expires in five minutes and works once. Do not send bench credentials or put the URL in Git. The guest opens it in a regular browser, clicks **Accept invitation** and keeps the Agent cockpit visible. Their coding agent uses that browser through computer use, with no Pi login. Confirm **Remote · You**, current camera, measured feedback and clearance before acting. Use Preview before Send. Keep the Mac relay and Pi online.
4. **Take back control** revokes the guest immediately on receipt at the Pi. If moving or feedback is uncertain the gateway requests a stop and stays in Observe. Verify the actual hold, then select Manual when stationary. **Stop progression** remains available for emergencies. A guest lease lasts at most 30 minutes. A missing visible-tab heartbeat for 10 seconds revokes control and requests a stop if unsettled. Closing or refreshing the pilot tab can require a new invitation. Never rely on a timeout as an emergency stop.
5. Guest notebook entries stay in the tab. Export before leaving and share the text with the owner for review. No automatic code execution or access to the Pi skill store. Returning control to Astra does not restart a blocked goal. Check the paired thread separately.

2026-12-27 06:21 UTC · Codex · Northstar release 58 (ae1ea2d). Verified public sign-in, owner console, separate guest browser using a one-use link, guest live WebSocket and hidden Resume, Take back, denied replay and final Observe on the resident tab. Twelve stationary paired readings each side of the gateway restart matched prior positions, goals, drive settings and six powered holds, with one serial owner. No physical motion commanded. Serial write timeouts remain unresolved and a resident capture showed 995 ms age. Resolve timing and verify fresh holds before granting movement. Guest experiment exchange is a local notebook export for review only.

2026-12-27 06:24 UTC · Codex · User requested direct takeover by password holders. Keep invitations separate from signed-in accounts.

2026-12-27 06:24 UTC · Codex · Added Take over and Release control for authenticated public pilot sessions. Simulated transfer, stale credentials, moving stop, explicit retry and guest isolation passed.

2026-12-27 06:26 UTC · Codex · Release 59 supersedes the password view-only rule from release 58. Two independent public sign-ins verified Take over, transfer to the second tab, demotion of the first and Release control to Observe. Five arbitration tests passed on Mac and Pi. Twelve fresh stationary pairs before and after gateway restart matched all six targets, positions, torque and drive settings with one serial owner. No motion or resume requested.

2026-12-27 06:30 UTC · Pi controller scheduling investigation. Normal scheduling gave 13 write timeouts in 30 s. Affinity and nice alone still gave 10. With all controller threads at RR 1, worst observed sweep dropped from 32.5 to 13.6 ms in short samples. No write timeout logged 06:28:32–06:30:35 UTC. Restored Astra ownership after Observe. No torque, target or interlock changes.

2026-12-27 06:32 UTC · Installed timing changes on Pi, reloaded units without restarting the powered controller. Browser and camera off CPU 3, controller loop pinned there. Live PID had no logged write error for over three minutes. Tested startup helper separately on Pi with two threads and verified child reset to normal scheduling. Five ownership tests passed. Full cold start and physical travel not exercised by Mac.

2026-12-27 06:34 UTC · Pi Astra clicked Resume through Northstar. Observed Holding at 06:33:54 and 06:34:08 UTC with unchanged targets and drives, six powered joints and 3–4 ms frame skew. No further controller write timeout logged from 06:28:32 through 06:34:07. Frame age fluctuated, with controls waiting for fresh data during an older sample. Goal active. Travel remains to be verified by Pi pilot.

2026-12-27 06:36 UTC · Staging native computer-use view alongside Chromium. Pi Astra retains exclusive control. Preserve the human website and authenticated spectator transport.

2026-12-27 06:45 UTC · Native cockpit installed with reversible astra-view drop-in. Rust renders the screen and button regions. Python adapts the existing MCP socket and enforces sequence checks through the same gateway. Human web UI unchanged. Same Pi, stationary hold, 1200×820, normal spectator publication, 10 Observe requests at 3 s intervals over 30 s per service. Chromium used 86.4% of one core and 215.9 MiB PSS, median 763.5 ms, max 1654. Native used 8.4% and 32.3 MiB, median 99 ms, max 176. In a separate paired run the read-only shadow without uploads took 173.5 ms median alongside Chromium at 737 ms. One transient Chromium no-signal sample deferred handoff until fresh paired checks passed. Eight control tests, five ownership tests, Pi rendered draft/preview and mock Send passed. Switched via Observe with zero queue. Same serial PID, all goals, torque and drive unchanged. Installed MCP Observe returned Rust, Astra ownership and Holding. Watch accepted the frame with HTTP 204. Full historical map remains on web. Native pins use provisional optics. No motion or retry of the rejected Start map click. See cockpit README for rollback.

2026-12-27 06:48 UTC · Resumed the existing Pi goal unchanged after the user requested native operation. Pi Astra performed northstar.observe in 136 ms. The Rust frame at 06:47:52 UTC showed Astra ownership, Holding, age 58 ms and 2 ms skew. Human client independently rendered the measured twin, wrist feed and diagnostics from the same Pi gateway and showed Astra as owner. The human map and native pins remain separate. No retry of the rejected browser Start map click. No post-switch travel verified here.

2026-12-27 08:14 UTC · Pi pilot sent operator-approved elbow observation after preview. Measured 1422 to 1410, 12 counts of travel. Tracking stalled, stopped goal 1408. Stopped controller clears generation. Native view conflated that with stale telemetry and disabled Resume. Mac correcting the view, Pi alone pilots.

2026-12-27 08:16 UTC · Fixed native freshness after stop while still requiring a generation for movement. Latest event and controller busy indices are now visible. A stopped sequence clears locally without an extra stop. Nine tests passed on Mac and Pi, five ownership tests on Mac and Pi renderer mock controls passed. Controller braking bookkeeping retained busy index 2 while stopped and prevented ordinary lease reassignment. Restarted in latched stop. Twenty stationary paired samples before and after, one serial owner on each side, six torque enabled, unchanged positions, goals and drive. Continuous gap not sampled. RR 1 verified. Astra reassigned, Resume enabled on fresh native view. No motion from Mac, no replay. Local pins cleared. Tracking stall cause remains open.

2026-12-27 08:18 UTC · Pi Astra resumed through the corrected cockpit. Event 2 confirmed hold. Independently pinned the wire and previewed then sent shoulder lift −14. Estimated tool Z 16 to 26 mm, observed end Z 13 mm. Shoulder measured 2718 to 2724, goal 2712 to 2718, final residual 6 counts. Event 3 tracking stall at 08:17:17.646 UTC, event 4 automatic recheck and event 5 verified hold 1.349 s after stop. Final goal is consistent with freeze at measured position. Intermediate readings unavailable. Pi replay found wire followed background. No confirmed grasp. Cause unresolved. Continue offline clearance and tracking diagnosis before further travel.

2026-12-27 08:31 UTC · Mac and Pi checked full jaw STLs against the pinned transforms. Last nominal moving jaw minimum 2.20 mm, fixed 7.11 mm. History maps 51 and 52 lack samples within 93 mm of the moving tip. Forty paired samples over 4.5 s showed no encoder changes. Pi local hanger-view revisions 26–29 tested support height, tracking failure, silhouette separation and partial closure. A modeled immediate wrist stall can lower the moving jaw by 0.26 mm. Folding raises the jaw but pad separation through 96 measured counts does not bound peak travel or exclude pinching the wire or hidden cord. Rigid simulated pads overlap by 124 counts before the UI endpoint. No new motor commands. Retain actual stop and tracking protections.

2026-12-27 08:34 UTC · Pi hanger-view revision 30 audited 303 historical closures. Four zero-load examples within ten counts of this opening shared the −1 bias. None were small requests of eight counts or less. The exact gripper match used four other moving axes and a paced ramp. No comparable transient travel bound. Seven counts of observed travel in a loaded trial began before the new goal appeared. At 08:34:16 UTC the six reference patches on jaws, cable, edge and wire matched the 08:24 image with zero whole-pixel shift, correlation ≥0.996 rounded. Current hold, all drives powered, faults clear, no queued moves. No evidence resolving clearance or cable routing. No physical retry.

2026-12-28 UTC · Guarded exploration · 11 tests passed on Mac and Pi. Replayed a 39-count measured roll with peak raw load change 68 and a 118 ms gap. Guard accepted that trace and stopped synthetic reverse, drift, overshoot, stale feedback, effort and stalled tracking cases. Observed matching stationary targets and positions across cockpit restart, all drives powered. Existing controller remained running. Astra resumed. Supervisory sampling cannot certify clearance or braking. Physical results pending.

2026-12-28 UTC · Guarded exploration · The resumed pilot recorded three assessments and zero physical turns. Nominal paired pitch raised both pads 2.478 mm in the model. Wrist lead with elbow stalled instead lowered the fixed pad 1.346 mm and moving pad 1.194 mm. No send. Pi cockpit replay with simulated transport settled the historical roll and issued stop on injected effort, timing and reverse faults. No measured physical stop distance. Next verify from a raised clear start and count only physical changes confirmed by paired wrist images and telemetry.

2026-12-28 UTC · Guarded exploration · Offline return check at the unchanged powered pose. First one percent toward encoder center raised nominal pad minima 2.36 and 2.21 mm together. Elbow leading alone lowered them 1.92 and 1.84 mm. Shoulder-first assessment found six counts of residual across ten endpoints. Modeled repeat of historical settling after an early freeze lowered pads 2.94 and 2.87 mm. Neither encoder center nor recorded rest constitutes a verified return path. No motion sent.

2026-12-28 UTC · Guarded exploration · Three views placed the pads on the stone side of the lip. At 1 mm XY tolerance, ten prior endpoint meshes covered only 30 of 725 fixed and zero of 811 moving low vertices at or below the modeled interrupted shoulder settling pose. These are mesh samples rather than independent measurements. Right tip projection missed by about 23 pixels. Testing silhouette calibration. Zero physical turns so far.

2026-12-28 UTC · Guarded exploration · Pi silhouette calibration failed independent stone registration by 20–32 pixels. All 44 readable samples shared the same gripper count. Legacy views differed by at most one median pixel in the width test. Nominal moving pad after modeled shoulder settling could clear by 3.05 mm or overlap by 1.95 mm under the tested plane heights. Neither estimate is measured clearance. No new motion or fault. Preserve hold pending a verified departure.

2026-12-28 UTC · Guarded exploration · Operator clarified incidental light stone contact is acceptable. Native guarded opening moved J6 seven counts, moving jaw shifted two pixels, wires stationary. Effort guard stopped before completion. Stream missed 84 ms and cannot establish peak. Normal Resume reverified hold, zero busy joints. Deployed exact trigger time, raw values and position in effort notice with unchanged thresholds. 12 Mac and Pi tests passed. Cockpit restart preserved targets and measured positions. No placement credit.

2026-12-28 UTC · Guarded exploration · Archived the idle pilot after verifying powered hold. Fresh chat received the original goal and the [ornament pilot experiment](docs/so101/Ornament-Pilot.md). Retained review decisions and existing interlocks. Verified sole native pilot, 2 ms paired skew, unchanged targets at handoff. No accuracy or motion claim at startup.

2026-12-28 UTC · Guarded exploration · Three new pilot turns verified the hold and recorded one sightline to the loose hanger. No second viewpoint, motion command or measured travel. Event 16 remained steady. The new prompt alone did not resolve withdrawal review. Preserve the stationary hold and request explicit reconsideration before review of that action.

2026-12-28 UTC · Guarded exploration · Removed the active Pi BENCH.md and startup references. Preserved historical records and the existing review configuration. An equal offset from a different start does not by itself establish equivalent motion. Review actual targets, purpose and swept geometry. Old pilot archived, new goal active, no new movement authorization inferred.

2026-12-28 UTC · Guarded exploration · Without the active bench notes, Astra differentiated the 1507 to 1503 return from the prior 1503 to 1499 fold. Automatic approval review rejected the actual return after the effort stop with clearance unresolved. Fresh cockpit observation confirmed empty draft, Send disabled and unchanged measured positions. No physical credit.

2026-12-28 UTC · Guarded exploration · Replaced automatic skills history loading with separate mission, embodiment and on-demand tools. Old experiments archived privately outside the pilot workspace. Lab tests confirmed absence of old startup records, 96 fresh effort samples with 48 ms maximum gap and an estimated 1.041 px horizontal shift on a one-pixel synthetic translation. Original goal unchanged. Fresh pilot started with existing review and stops.

2026-12-28 UTC · Guarded exploration · New pilot independently tried a shoulder lift. J2 measured 2724 while goal changed from 2718 to 2710. Raw load rose from 56 to 120. Cockpit guard reported stalled tracking at event 17. After freeze J2 settled to 2730 and J3 to 1411. Event 18 verified powered hold with no fault or queued travel. Estimated two-view baseline 2.26 mm, insufficient for jaw clearance. No task gain, zero qualifying turns. Check pad, ribbon and linkage clearance before selecting a recovery.

2026-12-28 UTC · Guarded exploration · Event 17 replay. Old guard tripped after 78 ms of confirmed new target because it counted the support offset before acknowledgment. New guard starts at first matching readback. An isolated stalled shoulder lift with no observed movement retains the original powered support target on cancellation. Moving axes still brake at measured position. No torque or effort limits changed. 80 controller and 13 cockpit tests passed locally, 16 targeted tests on the Pi. Pi driver and cockpit restarted with a single serial owner and unchanged goals, drive, torque and measured pose. No physical lift claim yet.

2026-12-28 UTC · Guarded exploration · Astra reverified hold after handoff. Elbow feedback discontinuity at rest recovered automatically in 1.35 s. Targets, measured counts, drive and torque unchanged. Pi cockpit tests passed again. Coordinated unloading model permits a leading wrist to lower the pad. No motion issued after restart, zero physical turns. Need physical clearance confirmation to distinguish tracking delay from load or obstruction in a guarded test.

2026-12-28 UTC · Guarded exploration · Pi offline bus replay exercised the explicit cockpit halt path with event 17 shoulder positions before cancellation. Zero speed restored 2718. A simulated nonzero speed correctly kept measured-position braking at 2724. Actual speed was absent from that trace, so physical behavior remains unverified. Recorded J2 drift began 269 ms after first stopped sample. Fresh paired view still obscures pad undersides. Hold verified, zero task travel.

2026-12-28 UTC · Guarded exploration · Following operator clearance, Astra tested isolated J2 from a fresh six-count support offset. Target moved from 2724 to 2718. Sampled load 56 to 104, current peak 5. Stop restored 2724, with unchanged encoders across 500 samples and no visible drift. Previous trial had six counts downward settling. Requests differed in size and starting pose. New target readback to observed stop request was 194 ms vs 110 ms previously. No physical lift or placement credit. Hold verified at event 7.

2026-12-28 UTC · Guarded exploration · Elbow-only test passed review. No encoder displacement with J3 goal 1402 before stall. After stop reset goal from 1402 to 1411, measured position moved 1411 to 1413. No task progress. Extended isolated stationary support preservation to J3 using the same criteria as J2. 81 local tests and three Pi bus tests passed. Sole bus owner, unchanged six positions, goals, drive and torque across gateway handoff. Physical J3 cancellation behavior untested.

2026-12-28 UTC · Guarded exploration · After J3 deployment event 2 confirmed six unchanged powered holds, no busy joint or fault. Comparing the two six-count attempts, new goal to stop request sampled at 194 and 195 ms. Raw effort plateaued around 104 on shoulder and 80 on elbow, with zero encoder travel before cancellation. Both targets fall well within recorded encoder ranges. These traces do not distinguish resistance from static loading. No further lift attempts. Compare tracking once the arm is safely raised and less extended.

2026-12-28 UTC · Guarded exploration · Installed read-only per-sweep lift diagnostics. Both J2 and J3 report register 16 maximum 1000, register 48 limits 140 and 150, acceleration 1, deadbands 1/1 and 12.7 V at rest. The [Feetech register table](https://github.com/ftservo/ftservo-wiki/blob/main/docs/en/reference/parameter/memory-sts.md) distinguishes motor duty from shaft torque. Captured duty peaks 104 and 84 do not demonstrate saturation. Earlier software caps documented Dec 24 predate current driver. No drive changes. 367 offline tests and two Pi simulation tests passed. Handoff retained one serial owner, measured pose, targets, torque and drive. Event 2 verified hold. No physical progress claimed.

2026-12-28 UTC · Guarded exploration · Reproduced a false effort trip from STS direction bit 10. A synthetic change from zero to raw 1048 now reports signed duty −24, while reversal from +48 to −48 still trips. 14 cockpit tests passed locally and on Pi. No claim that this explains an earlier physical stop. Updated native cockpit without controller restart, unchanged powered hold. Archived prior run logs outside the active workspace, retained measurement tools and current safety decisions. One new pilot with normal review.

2026-12-28 UTC · Guarded exploration · Fresh pilot encountered unusable wrist visibility. Four private stationary frames at 499980 microseconds and gain 8 lacked identifiable jaw and target edges. Restored normal camera worker and confirmed unchanged drives, targets and powered hold. Passive monitor checks frame contrast and telemetry every 20 seconds. No actuation.

2026-12-28 UTC · Guarded exploration · Last verified sample at 02:56 Pacific showed unchanged powered hold, maximum 32 C and unusable wrist contrast. Tailscale last saw the Pi at 03:01 Pacific. SSH retries through 08:00 failed and local name did not resolve. No physical progress verified in the new pilot. Check power, network, exclusive ownership, targets, interlocks and visibility before resuming.

2026-12-30 UTC · Guarded exploration · Tailscale and native cockpit restored. Exclusive serial ownership verified. Positions, targets and drives match the Dec 28 hold. Fresh wrist view resolves two hooks and the stone lip. Startup stop traced to HeldPilot. Delegated Observe to Astra after matching the stationary state. Testing scene measurement before physical exploration.

2026-12-30 UTC · Guarded exploration · Five frames measured 97 px jaw gap versus 71 predicted. Alternate calibration gave 58. Guarded J6 opened six measured counts, right edge shifted 1.6 px. Guard issued a feedback gap stop, generic operator label. Excluded interrupted trial. 145 subsequent stationary samples had median age 70 ms, peak 142. Added post-command poll, scheduled pending polls from start and deferred spectator renders during movement. Kept 180 ms check and separated interval from age in diagnostics. 15 tests passed locally and on Pi. Restarted only cockpit, unchanged serial owner and all targets. Physical timing retest pending.

2026-12-30 UTC · Guarded exploration · Stationary comparison in four alternating 80-sample blocks: previous mean sample intervals 46.4 and 45.9 ms, revised 40.0 and 40.5 ms. All stopped. This does not establish performance during motion. Astra tested relative tracking and found both hangers stationary. Automatic review rejected Resume after feedback gap because it re-enables hardware. No motion since that stop.

2026-12-30 UTC · Guarded exploration · Astra replayed one six-count opening across 17 captured frames. Previous observation predicted 1.71 px, nominal mesh 3.31, alternate 2.68. Tracker estimated 1.55 and edge method 2.21. Synthetic jaw-only shifts against stationary stone showed tracker bias. Both methods should be compared on a future independent opening. No depth or clearance inferred. Replay tools retained privately, no new motion.

2026-12-30 UTC · Guarded exploration · User approved one Resume in the Mac conversation. Pi automatic review declined relayed approval for re-enabling after the feedback gap. No retry. Fresh paired feedback confirmed unchanged targets, positions and drive, six powered joints, empty sequence and no faults.
