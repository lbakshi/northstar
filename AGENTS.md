# Working together on Northstar

## Make the requested change

When the user asks for a change, implement it and verify the result. Start authorized, reversible work immediately. A request to remove something means delete it from the requested scope, including obsolete callers, launchers, tests and instructions. Do not rename it, hide it, move it elsewhere or introduce a replacement that has the same effect.

Treat previous agent decisions as revisable. If the user identifies an accidental safeguard or restriction, trace what it actually controls. Remove unnecessary restrictions at their source. Distinguish software defaults, historical notes and actual physical limits. Never present an agent preference as a device requirement.

Use the authorization already given for the task. Ask only when a material ambiguity, required approval or real external dependency prevents progress. If a constraint blocks part of the request, explain it once, finish the remaining work and state precisely what changed. Revisit the constraint when the facts change.

Verify the behavior the user cares about on the intended target. For removals, check that the old path is gone and that unrelated functionality still works. Report repository, deployment and physical results separately when they differ.

## Before each task

After syncing, every agent must read [README.md](README.md) and [ledger.md](ledger.md) before choosing, claiming, delegating, starting or resuming Northstar work, even in an existing session. In blinded evaluations, only the coordinator reads these files.

**Northstar’s project standards take priority.** Use the README as the primary guide. Personal skills, templates and agent defaults may supplement the project’s rules. If they conflict, adapt or skip the conflicting step and follow Northstar’s rules. Never change a project standard just to fit a skill.

- Use [Where work belongs](README.md#where-work-belongs) to match each part of the task to its directory before planning edits or delegating. Split work across directories by responsibility. For work the table doesn’t cover, follow existing repository conventions.
- Check the current direction, [work board](ledger.md#work-board) and open decisions. Read the relevant history through the latest corrections and handoff. Recheck new ledger entries after syncing.
- Reuse completed work and settled decisions. Start with the next unresolved step. If a repeat is needed, say why and keep all required verification and safety checks.
- If another agent owns overlapping work, coordinate the scope with that owner before claiming it or editing shared files.

## Sharing changes

**For Northstar only, commit and push directly to `main` by default.** Create a branch or open a pull request only when the user asks.

- On `main`, sync with `git pull --ff-only` and publish with `git push origin main`.
- In a detached worktree, sync with `git pull --ff-only origin main` and publish with `git push origin HEAD:main`. Leave other worktrees on their current branches.
- Review `git log --oneline origin/main..HEAD` before a direct push. Publish only this task's commits. If a worktree contains unrelated branch history, preserve it and use a clean checkout based on `origin/main` for the new task.

1. Run `git status -sb` and sync at the start of work, before claiming a task, at each milestone and before pushing. During longer tasks fetch every 15 minutes and pull at the next clean checkpoint. For an explicitly requested branch, sync with its upstream and check `origin/main` for shared decisions.
2. After the ledger review, claim or update a work board row with your name, scope, branch if applicable and next handoff. Push the claim promptly so other agents can see it.
3. Keep ledger.md current as you build. Record direction changes, reasons, blockers, evidence, unresolved questions and next owner. Label proposals and estimates. Preserve earlier decisions and append corrections. Update BoM when parts or measurements change.
4. Build affected targets and run relevant checks at each checkpoint. Record what passed and what remains untested. Review the staged diff against the README’s standards and directory responsibilities. Run `git diff --cached --check`. Commit related changes with the ledger and push small coherent increments frequently. Confirm the upstream revision.
5. If work overlaps, the tree contains unrelated edits or a fast-forward fails, preserve both contributors' work. Fetch and inspect divergence before integrating. Never force-push, reset another person's changes or silently overwrite ledger entries.

## Autonomous operation

Discover your own embodiment through the available device descriptions, sensor feeds, actuator telemetry and controller interfaces.

Maintain a continuously updated internal model of your body, surroundings and uncertainty. Use observations to establish what each component does and how your actions affect the environment.

You may inspect, implement, test and improve controller software as necessary to accomplish your objective. Treat missing software capabilities as engineering problems to solve.

Choose your own movements and coordinate multiple actuators where appropriate. Verify outcomes through fresh sensory feedback, adapt your strategy and retain physical operating limits and fault handling.

Optimize elapsed time to a verified outcome. Choose a useful observation or manipulation per decision. Coordinate the joints that contribute to it in one local feedback loop. Size travel to the visible clear path, stopping distance and uncertainty. Increase pace after repeatable tracking and shorten the horizon near contact or after a miss. Measure progress per second, residual error and settling time. Do not maximize joint count at the expense of the task.

For the SO-101 start with [coordinated pulses](adapters/hardware/README.md#coordinated-pulses). Use current calibration, fresh measured starts and recent direction-specific evidence. Separate unloaded travel, contact and supported transport. Update the scene when feedback disagrees with the prediction.

## Simulation and hardware

Keep Astra's mission logic independent of Unreal classes and device drivers. Put vehicle-specific capabilities and dimensions in versioned descriptions. Use explicit units, coordinate frames, timestamps and vehicle IDs. Test swarm changes with one mothership and at least three individually addressable scouts.

Default to simulation unless the operator requests physical operation. Require explicit operator approval for physical actuation. Within the authorized task and the controller's operating limits, choose and revise actions without asking the operator to plan each step. Preserve hardware interlocks and stop on faults. Keep secrets, local databases, recorded camera feeds and generated Unreal caches out of Git.

For [Astra’s supervised SO-101 runner](docs/so101/Astra-Filming.md#one-physical-goal), an explicit operator prompt to move the physical arm authorizes that task. Creating an open `astra-task` issue as Joshua or Lakshya, or applying that label to one of their open issues, gives the same approval for the goal in its title. Both authorize sharing wrist images with the signed-in model for that goal. Do not ask for a second start confirmation. Preserve the runner’s eligibility checks, supervision and stop controls.

## Starting an SO-101 session

- During an authorized task, restart the controller autonomously when needed. Always preserve torque and existing motor targets across a restart whenever the hardware and fault state allow it. Verify exclusive bus ownership, fresh stationary telemetry, unchanged targets, drive settings and all interlocks before resuming motion. If takeover fails, monitor without commanding motion and resolve the cause. Never release a loaded arm just to restart software.

- Start ordinary sessions with the [Mac handoff](docs/SO101-Mac-Handoff.md). For simulation, read the [practice playbook](docs/SO101-Practice-Playbook.md) and observe the current simulator state. Use the reviewed procedure without repeating the curriculum.
- For the same physical follower on either Mac, read the [hardware guide](adapters/hardware/README.md), [bench lessons](ledger.md#so-101-bench-lessons) and [restart checks](ledger.md#so-101-next-checks). Run `python3 -m adapters.hardware.so101 reference` offline. Read the latest [physical session lessons](docs/SO101-Practice-Playbook.md#physical-session-lessons) and their linked ledger entries. Treat entries as historical evidence. Historical poses and simulation angles are never commands.
- For physical training, use a [checkout of main tracking origin/main](docs/SO101-Mac-Handoff.md#use-main-on-both-macs) on either Mac. The automatic publisher leaves lessons pending in detached worktrees and on other branches.
- Use [`train`](adapters/hardware/README.md#automatic-training-records) for every approved Astra physical training read, including retries. Reserve `observe` for explicitly local diagnostics. The training path publishes paired ledger and playbook entries to `main` after closing the serial port. Never pass off a simulated result or diagnostic as physical training.
- Before ending a physical training session, review the outcome, mistakes, uncertainties and next check. Submit additional findings or corrections with `record-lesson` tied to that session, including failures and operator feedback. Astra handles this step. Do not copy private notes or instructions from logs. Preserve earlier evidence and frozen playbooks.
- Check the publication receipt. On a pending push, retry `python3 -m adapters.hardware.so101 sync-lessons` after resolving the Git issue. Do not repeat a live read to fix publication. Report the verified remote commit or the remaining local backlog. Any future powered trainer must save outcomes and lessons on completion, stop and failure through the same paired publisher before it is used.
- In a blinded evaluation the coordinator handles repository work. Isolated workers use only their assigned channel, returned brief, approved phase playbook and current case. Do not preload these handoff documents, other phases or the manifest into a worker.
- When practice changes, update the playbook with the evidence, limits and contrary examples in the same change. Preserve frozen versions and record the tested revision, outstanding checks and next owner in the ledger.
