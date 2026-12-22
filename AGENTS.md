# Working together on Northstar

**For Northstar only, commit and push directly to `main` by default.** Create a branch or open a pull request only when the user asks.

- On `main`, sync with `git pull --ff-only` and publish with `git push origin main`.
- In a detached worktree, sync with `git pull --ff-only origin main` and publish with `git push origin HEAD:main`. Leave other worktrees on their current branches.
- Review `git log --oneline origin/main..HEAD` before a direct push. Publish only this task's commits. If a worktree contains unrelated branch history, preserve it and use a clean checkout based on `origin/main` for the new task.

1. Run `git status -sb` and sync at the start of work, before claiming a task, at each milestone and before pushing. During longer tasks fetch every 15 minutes and pull at the next clean checkpoint. For an explicitly requested branch, sync with its upstream and check `origin/main` for shared decisions.
2. Read README.md and ledger.md. Claim a work board row with your name, scope, branch if applicable and next handoff. Push the claim promptly so the other agent can see it. Coordinate overlapping work before editing the same files.
3. Keep ledger.md current as you build. Record direction changes, reasons, blockers, evidence, unresolved questions and next owner. Label proposals and estimates. Preserve earlier decisions and append corrections. Update BoM when parts or measurements change.
4. Build affected targets and run relevant checks at each checkpoint. Record what passed and what remains untested. Review the staged diff and run `git diff --cached --check`. Commit related changes with the ledger and push small coherent increments frequently. Confirm the upstream revision.
5. If work overlaps, the tree contains unrelated edits or a fast-forward fails, preserve both contributors' work. Fetch and inspect divergence before integrating. Never force-push, reset another person's changes or silently overwrite ledger entries.

## Simulation and hardware

Keep Astra's mission logic independent of Unreal classes and device drivers. Put vehicle-specific capabilities and dimensions in versioned descriptions. Use explicit units, coordinate frames, timestamps and vehicle IDs. Test with one mothership and at least three individually addressable scouts.

Default to simulation. Require explicit operator approval for physical actuation. Keep secrets, local databases, recorded camera feeds and generated Unreal caches out of Git.
