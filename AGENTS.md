# Working together on Northstar

1. Run `git status -sb` and `git pull --ff-only` on the tracked branch at the start of work, before claiming a task, at each milestone and before pushing. During longer tasks fetch every 15 minutes and pull at the next clean checkpoint. Check origin/main for shared decisions when on a branch.
2. Read README.md and ledger.md. Claim a work board row with your name, scope, branch if applicable and next handoff. Push the claim promptly so the other agent can see it. Coordinate overlapping work before editing the same files.
3. Keep ledger.md current as you build. Record direction changes, reasons, blockers, evidence, unresolved questions and next owner. Label proposals and estimates. Preserve earlier decisions and append corrections. Update BoM when parts or measurements change.
4. Build affected targets and run relevant checks at each checkpoint. Record what passed and what remains untested. Review the staged diff and run `git diff --cached --check`. Commit related changes with the ledger and push small coherent increments frequently. Confirm the upstream revision.
5. If work overlaps, the tree contains unrelated edits or a fast-forward fails, preserve both contributors' work. Fetch and inspect divergence before integrating. Never force-push, reset another person's changes or silently overwrite ledger entries.

## Simulation and hardware

Keep Astra's mission logic independent of Unreal classes and device drivers. Put vehicle-specific capabilities and dimensions in versioned descriptions. Use explicit units, coordinate frames, timestamps and vehicle IDs. Test with one mothership and at least three individually addressable scouts.

Default to simulation. Require explicit operator approval for physical actuation. Keep secrets, local databases, recorded camera feeds and generated Unreal caches out of Git.

## Starting an SO-101 session

- Start ordinary sessions with the [Mac handoff](docs/SO101-Mac-Handoff.md). For simulation, read the [practice playbook](docs/SO101-Practice-Playbook.md) and observe the current simulator state. Use the reviewed procedure without repeating the curriculum.
- For the same physical follower on either Mac, read the [hardware guide](adapters/hardware/README.md), [bench lessons](ledger.md#so-101-bench-lessons) and [restart checks](ledger.md#so-101-next-checks). Run `python3 -m adapters.hardware.so101 reference` offline. Read linked physical updates. Historical poses and simulation angles are never commands.
- A live read requires fresh operator confirmation of the original assembly, independent support, workspace clearance, the specific port and permission for the read. Keep raw readings local. Add reviewed, dated summaries under `docs/so101/` and link the evidence, setup, unresolved issues and next owner from the Mac handoff and ledger.
- In a blinded evaluation the coordinator handles repository work. Isolated workers use only their assigned channel, returned brief, approved phase playbook and current case. Do not preload these handoff documents, other phases or the manifest into a worker.
- A connected arm does not authorize hardware use. Keep powered retries paused after the two drops. Never replay simulation actions or old targets, install the reference profile automatically or run calibration as a connection check.
- When practice changes, update the playbook with the evidence, limits and contrary examples in the same change. Preserve frozen versions and record the tested revision, outstanding checks and next owner in the ledger.
