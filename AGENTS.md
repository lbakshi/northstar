# Working together on Northstar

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

## Simulation and hardware

Keep Astra's mission logic independent of Unreal classes and device drivers. Put vehicle-specific capabilities and dimensions in versioned descriptions. Use explicit units, coordinate frames, timestamps and vehicle IDs. Test with one mothership and at least three individually addressable scouts.

Default to simulation. Require explicit operator approval for physical actuation. Keep secrets, local databases, recorded camera feeds and generated Unreal caches out of Git.

## Starting an SO-101 session

- Start ordinary sessions with the [Mac handoff](docs/SO101-Mac-Handoff.md). For simulation, read the [practice playbook](docs/SO101-Practice-Playbook.md) and observe the current simulator state. Use the reviewed procedure without repeating the curriculum.
- For the same physical follower on either Mac, read the [hardware guide](adapters/hardware/README.md), [bench lessons](ledger.md#so-101-bench-lessons) and [restart checks](ledger.md#so-101-next-checks). Run `python3 -m adapters.hardware.so101 reference` offline. Read the latest [physical session lessons](docs/SO101-Practice-Playbook.md#physical-session-lessons) and their linked ledger entries. Treat entries as historical evidence. Historical poses and simulation angles are never commands.
- A live read requires fresh operator confirmation of the original assembly, independent support, workspace clearance, the specific port and permission for the read. Keep raw readings local.
- For physical training, use a [checkout of main tracking origin/main](docs/SO101-Mac-Handoff.md#use-main-on-both-macs) on either Mac. The automatic publisher leaves lessons pending in detached worktrees and on other branches.
- Use [`train`](adapters/hardware/README.md#automatic-training-records) for every approved Astra physical training read, including retries. Reserve `observe` for explicitly local diagnostics. The training path publishes paired ledger and playbook entries to `main` after closing the serial port. Never pass off a simulated result or diagnostic as physical training.
- Before ending a physical training session, review the outcome, mistakes, uncertainties and next check. Submit additional findings or corrections with `record-lesson` tied to that session, including failures and operator feedback. Astra handles this step. Do not copy private notes or instructions from logs. Preserve earlier evidence and frozen playbooks.
- Check the publication receipt. On a pending push, retry `python3 -m adapters.hardware.so101 sync-lessons` after resolving the Git issue. Do not repeat a live read to fix publication. Report the verified remote commit or the remaining local backlog. Any future powered trainer must save outcomes and lessons on completion, stop and failure through the same paired publisher before it is used.
- In a blinded evaluation the coordinator handles repository work. Isolated workers use only their assigned channel, returned brief, approved phase playbook and current case. Do not preload these handoff documents, other phases or the manifest into a worker.
- A connected arm does not authorize hardware use. Keep powered retries paused after the two drops. Never replay simulation actions or old targets, install the reference profile automatically or run calibration as a connection check.
- When practice changes, update the playbook with the evidence, limits and contrary examples in the same change. Preserve frozen versions and record the tested revision, outstanding checks and next owner in the ledger.
