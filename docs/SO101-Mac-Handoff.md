# SO-101 handoff for Lakshya and Astra

**Joshua and Lakshya are moving one calibrated SO-101 between two Macs.** Pull the same revision to give Astra the same measured travel, calibration, failure history and procedures. No need to repeat the hand sweep or simulation lessons. The [physical adapter](../adapters/hardware/README.md) can check readings, compare saved observations and publish linked training lessons. The separate [one-movement controller](SO101-Supervised-Movement.md) adds an offline demo and an operator-confirmed physical path for an unloaded end joint. Matching physical behavior on both Macs remains unverified.

**No desk setup is needed now.** Leave the arm unplugged for the offline checks. It [dropped twice after torque release](../ledger.md#so-101-box-3). Never use a small commanded motion as a way to determine whether a space is clear.

| What travels with Git | What must be established locally |
| --- | --- |
| [Practice procedure](SO101-Practice-Playbook.md), frozen worker guidance and the [results](../ledger.md#so-101-training-results) | A fresh session must read the guidance and observe its current state. Chat history, model weights and live sessions do not transfer. |
| [Upright model](../sim/skyarm/upstream/arm.xml), simulator, pinned dependencies and tests | A Python environment for this Mac. Raw runs, worker IDs and channels stay local. |
| [Physical record](../adapters/hardware/so101-northstar-v1.json), [original follower calibration reference](so101/northstar-2026-12-21.reference.json) and [bench observations](../ledger.md#so-101-bench-lessons) | Physical unit identity, device port, current pose, targets, torque and fault state. The file cannot establish any of these. |

## Use main on both Macs

The ledger and playbook now travel together on `main`. For an existing checkout, run `git status -sb` first. If it shows `main...origin/main`, pull with `git pull --ff-only`. Compare `git rev-parse HEAD` on both Macs when checking the same results.

**Moving from the retired training branch?** Keep the checkout that holds your local observations. Save any unrelated work before switching. In a clean clone, run the following once.

```sh
git fetch origin && git switch main && git pull --ff-only
git status -sb
```

Confirm `main...origin/main`. If another worktree already has `main`, use that worktree for new sessions. Pending records live under `adapters/hardware/Saved/observations` in the original checkout. Keep them there and [retry publication](../adapters/hardware/README.md#recover-a-pending-update) once that checkout is on the updated `main`. Never repeat a read to recover an unpublished lesson.

**New Mac?** Use a new destination directory.

```sh
git clone --branch main https://github.com/lbakshi/northstar.git northstar-training
cd northstar-training
```

## Pick up the latest training

Read the [physical session lessons](SO101-Practice-Playbook.md#physical-session-lessons) and their linked [ledger](../ledger.md) entries after pulling. Each approved stationary `train` session automatically publishes measurements and a next check together, including stopped attempts. Astra records additional findings through [the same workflow](../adapters/hardware/README.md#automatic-training-records). A verified push makes the update available for the other Mac to pull. Ordinary `observe` diagnostics stay local.

If a session reports `pending`, Astra should run `python3 -m adapters.hardware.so101 sync-lessons` in the original checkout on `main` when Git access returns. It can do this with the arm unplugged. The next training session also retries pending entries. See [recovery](../adapters/hardware/README.md#recover-a-pending-update) for conflicts. No physical session can authorize a later one.

## Start a physical arm session offline

Use the same commit on both Macs. These commands use Python 3.11 and the standard library. They need no USB board, calibration cache, original recordings or simulator.

```sh
git rev-parse HEAD
python3 -m adapters.hardware.so101 reference
python3 -m unittest discover -s tests/hardware -v
```

Expect six joints in calibrated encoder counts, the same two profile hashes and `motion_permitted: false`. The [hardware guide](../adapters/hardware/README.md) explains the checks, the original physical evidence and its limits. Give a fresh Astra session this prompt if its client does not load [AGENTS.md](../AGENTS.md).

> Read docs/SO101-Mac-Handoff.md, adapters/hardware/README.md, the physical session section of docs/SO101-Practice-Playbook.md and its linked evidence in ledger.md. Run only the offline reference check. Report the arm identity, recorded evidence, any newer reviewed measurements and what is still unverified. Treat every recorded pose as historical. Do not open a device, access a camera, write a profile or command motion.

### Moving between Macs

| Available setup | What can be checked |
| --- | --- |
| No equipment | Read the physical record and reviewed lessons. Run offline checks and simulation. |
| USB board alone | With the operator, use [board inventory](../adapters/hardware/README.md#optional-board-inventory) to identify a candidate port. This cannot verify the six servos. |
| Same assembled arm, independently supported with clear space | With fresh approval for the read, follow the [supervised check](../adapters/hardware/README.md#later-with-supervision-and-independent-support) on each Mac. Verify that the operator has identified the same unit. Use `train` for an Astra session and `observe` for private diagnostics. |
| Two reviewed observations | [Compare](../adapters/hardware/README.md#compare-and-share-a-lesson) poses, goal gaps, settings and variation. Record what changed, including mechanical setup and power cycles. A comparison cannot certify motion. |

**Checking all six motors while connected?** On the Mac with the USB cable, use the [local six-motor diagnostic](../adapters/hardware/README.md#check-all-six-connected-motors) after fresh operator confirmation. It checks later IDs even after silence. An interrupted or disconnected session distinguishes untested IDs from silent ones. Keep raw reports local. No result authorizes movement.

**Investigating a previous failure?** Use the [offline startup checker](../adapters/hardware/README.md#check-a-previous-mac-startup-offline) with the saved capture in the original checkout. It leaves the serial port alone. A confirmed ordinary rejection is distinct from an inactive goal in an observation. Missing replies prevent goal validation entirely.

**After power-up**, check `review.unset_goals` in the [stationary report](../adapters/hardware/README.md#later-with-supervision-and-independent-support). An unset target has a `null` tracking gap. Use the measured position for observation only. A complete read can coexist with blocked motion. Never enable torque against a zero goal or write a saved pose to clear a startup check. The separate [Mac gripper option](SO101-Supervised-Movement.md#mac-gripper-startup-from-fresh-feedback) treats the first measured goal as actuation. It has only been tested offline on the Mac.

**Current shared evidence.** The [physical record](../adapters/hardware/so101-northstar-v1.json) and [bench lessons](../ledger.md#so-101-bench-lessons) cover the original manual travel, empty gripper and unsuccessful approach. At the initial handoff, there was no reviewed pair of Mac observations. Check the playbook for newer evidence. Neither host should restore RAM targets or assume a saved reading describes the arm now.

## Verify the simulator without a device

Run from the repository root. The setup script uses the `python3` on your PATH. Use Python 3.11 and an environment with compatible wheels for the [pinned packages](../sim/so101/requirements.txt). Setup needs access to the packages once per checkout.

```sh
python3 --version
./sim/so101/practice setup
sim/so101/Saved/venv/bin/python -m unittest discover -s tests/simulation -v
./sim/so101/practice demo
printf '%s\n' '{"op":"observe"}' | ./sim/so101/practice session
```

Expect the tests to pass and nine demo replies ending at zero targets. The last command starts a **new** session at time zero. Look for `simulation: true`, `arm_id: so101-bench-01`, six measured angles, six joint limits and no contact. The reference run used Python 3.11.2, MuJoCo 3.4.0 and NumPy 2.4.6. The demo took 11.078 simulated seconds. These checks cover local simulation only.

## Resume simulation without repeating practice

For a normal Astra session with repository access, use this prompt if the client does not read [AGENTS.md](../AGENTS.md) automatically.

> Read docs/SO101-Mac-Handoff.md and docs/SO101-Practice-Playbook.md. Use simulation only. Start one persistent ./sim/so101/practice session and observe before moving. Report identity, time, angles, limits and contacts. Wait for a simulated goal if none was supplied. Use measured feedback, check the requested goal independently and stop on invalid feedback or a miss. Do not access USB, cameras or hardware.

The [simulator guide](../sim/so101/README.md#practice-with-feedback) explains the JSON commands. Keep the same process for successive actions. The simulator loads the arm model. It does not launch Astra or load a playbook. It reports endpoint contacts only. The [coordinator](../sim/so101/README.md#coordinated-astra-practice) also monitors the trajectory and enforces budgets.

**For the coordinator only.** Run `astra-20261222-31c3038` used [runner 31c3038](https://github.com/lbakshi/northstar/commit/31c30386fde21ef9734edd903e9bb7097e939708). Three fresh Astra 6.3 sessions passed 30 practice and 20 held-out cases. The checked-in [worker brief](../sim/so101/brief.md), [v1 for practice round two](so101/practice-v1.md) and [v2 for evaluation](so101/practice-v2.md) preserve the instructions without requiring the old Mac's run folder. A new blind run requires fresh workers, the correct phase inputs and unseen cases for any previously exposed worker. Do not give workers this handoff or the evidence guide. Identical instructions do not guarantee identical model decisions.

## Compare a profile offline

The reference is for the **same assembled 12 V C018 follower** recorded on 2026-12-21. Its six IDs, drive modes, signed offsets and limits match the [calibration record](../ledger.md#so-101-follower-calibration). Offsets and limits use encoder counts, with 4,096 counts per revolution. The [parts record](../BoM/README.md) identifies the kit. Neither the simulator ID nor matching servo models identify a unique physical assembly.

The original bench reported IDs 1–6, model 777, firmware 3.10 and a 1 Mbit/s bus. The saved calibration survived a power cycle on that unit. A different Mac has its own USB port assignment and software environment. A profile file cannot restore live settings, prove a servo is at rest or map a simulation angle to a physical pose.

If a local `northstar` profile already exists, the following optional check compares files only. A missing file on a new Mac is expected. A missing, unreadable or different profile leaves the physical comparison unresolved. Preserve both copies. Do not overwrite the cache, reassign IDs or recalibrate to force a match.

```sh
python3 - <<'PY'
import json
from pathlib import Path

reference = Path("docs/so101/northstar-2026-12-21.reference.json")
local = Path.home() / ".cache/huggingface/lerobot/calibration/robots/so_follower/northstar.json"
if not local.is_file():
    raise SystemExit("No local profile. Simulation is available. Hardware remains unverified.")

def normalized(path):
    return json.dumps(json.loads(path.read_text()), sort_keys=True, allow_nan=False)

try:
    match = normalized(local) == normalized(reference)
except (OSError, ValueError) as exc:
    raise SystemExit(f"Profile unreadable. No hardware was checked. {exc}")
if not match:
    raise SystemExit("Profile mismatch. Preserve both files and investigate offline.")
print("Profile files match. No hardware was checked.")
PY
```

The reference is for comparison only. Never apply it to a different arm or assume it remains valid after changing a horn, joint, cable route or servo. In LeRobot v0.7.1, [connecting a follower configures motors](https://github.com/huggingface/lerobot/blob/v0.7.1/src/lerobot/robots/so_follower/so_follower.py#L103-L146) and [the configuration context re-enables torque on exit](https://github.com/huggingface/lerobot/blob/v0.7.1/src/lerobot/motors/motors_bus.py#L616-L636). Do not use a generic connection or calibration command as a read-only check.

## Powered movement remains paused

The last shoulder and elbow targets differed from rest by about 9.7° and 23.7°. That snapshot is historical. Never resume the old hold or send simulator degrees, demo moves or saved targets to the servos. The model's zero, joint directions and tool frame have not been validated against the mounted arm. In the [parallel simulation study](https://github.com/lbakshi/northstar/blob/ff66b2b94b7cab21db0b93badf5488ac664536c0/sim/so101/twin/README.md), identical encoder counts allowed tool positions 22.15 mm apart under different assumed joint zeros. This illustrates an alignment risk. It does not measure the actual arm’s error.

The [supervised controller](SO101-Supervised-Movement.md) is ready for offline testing. The bench operator and software owner must still approve a validation plan covering the [open restart checks](../ledger.md#so-101-next-checks). Require independent support against a fall, fresh read-only identification and comparison of all six joints, resolution of stale targets, measured joint and tool mapping, and a restrained controlled-stop test with the speed cutoff retained. Approval for any powered test must be specific to that test. A clean checkout or matching profile grants no approval.

**What would demonstrate matching behavior?** After the restart checks, use the same reviewed controller revision, fixed setup, load and measured starting pose on both Macs. Agree on the permitted trajectory, timing and error limits before testing. Retain timestamped feedback, stop outcomes and misses. Compare peak and final error, settling time and measured tool position on repeated trials. A pass would apply only to that tested setup and task. The proposed controller thresholds have no physical or two-host validation.

## Keep the handoff current

For every approved training session, follow the [automatic publication procedure](../adapters/hardware/README.md#automatic-training-records). Check the session ID and remote commit. Use `record-lesson` for additional findings before closing the session. Preserve the setup, interpretation, limitations and next check. Only add separate reviewed pose summaries when needed for a [detailed comparison](../adapters/hardware/README.md#compare-and-share-a-lesson).

Record each reviewed simulation change in the [practice playbook](SO101-Practice-Playbook.md) with its scope, evidence and limitations. Preserve the old frozen files. Give a newly reviewed worker version a new filename. Link it here and record the revision, validation, open questions and next owner in the [ledger](../ledger.md). Keep hardware observations separate from simulation results. Keep raw runs, device paths, camera feeds and machine-specific state local.
