# SO-101 handoff for Lakshya and Astra

**Use the reviewed lessons immediately in simulation. Keep the physical arm parked.** The arm [dropped twice after torque release](../ledger.md#so-101-box-3). This branch has no physical arm controller. Its commands run MuJoCo even if an arm is plugged into the Mac.

| What travels with Git | What must be established locally |
| --- | --- |
| [Practice procedure](SO101-Practice-Playbook.md), frozen worker guidance and the [results](../ledger.md#so-101-training-results) | A fresh session must read the guidance and observe its current state. Chat history, model weights and live sessions do not transfer. |
| [Upright model](../sim/skyarm/upstream/arm.xml), simulator, pinned dependencies and tests | A Python environment for this Mac. Raw runs, worker IDs and channels stay local. |
| [Original follower calibration reference](so101/northstar-2026-12-21.reference.json) and [bench observations](../ledger.md#so-101-bench-lessons) | Physical unit identity, device port, current pose, targets, torque and fault state. The file cannot establish any of these. |

## Get the training branch

For a separate checkout on the Mac, use a new destination directory. These instructions apply to `codex/so101-training` while the branches remain separate.

```sh
git clone --branch codex/so101-training https://github.com/lbakshi/northstar.git northstar-training
cd northstar-training
```

In an existing checkout already on that branch, use `git status -sb` and `git pull --ff-only`. Check `git rev-parse HEAD` on both Macs when comparing results. These files will appear on `main` once the training changes land there.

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

## Resume without repeating practice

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

## Physical work remains paused

The last shoulder and elbow targets differed from rest by about 9.7° and 23.7°. That snapshot is historical. Never resume the old hold or send simulator degrees, demo moves or saved targets to the servos. The model's zero, joint directions and tool frame have not been validated against the mounted arm.

Before powered work, the bench operator and software owner need a separate controller and an explicitly approved validation plan covering the [open restart checks](../ledger.md#so-101-next-checks). Require independent support against a fall, fresh read-only identification and comparison of all six joints, resolution of stale targets, measured joint and tool mapping, and a restrained controlled-stop test with the speed cutoff retained. Approval for any powered test must be specific to that test. A clean checkout or matching profile grants no approval.

## Keep the handoff current

Record each reviewed change in the [practice playbook](SO101-Practice-Playbook.md) with its scope, evidence and limitations. Preserve the old frozen files. Give a newly reviewed worker version a new filename. Link it here and record the revision, validation, open questions and next owner in the [ledger](../ledger.md). Keep hardware observations separate from simulation results. Keep raw runs, device paths, camera feeds and machine-specific state local.
