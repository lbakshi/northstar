# Plan

Reuse the existing local Astra environment cache and idle worker to exchange authenticated, encrypted versions through Northstar without a second repository.

## Scope
- In scope are an opt-in local key, encrypted-only transport on main, restart and concurrent update checks, and the [operator guide](Spatial-Memory.md).
- Outside this change are real scans, activating sync, sharing keys, changing the website or CI, and arm operation.

## Action items
- [x] Check the existing agent, private sync tests, storage limits, public visibility and workflow paths.
- [x] Encrypt validated archives locally and conceal scope and version names. Reject wrong keys and altered data.
- [x] Isolate encrypted-only updates from working files. Refetch after races and skip existing versions.
- [x] Reuse the pre-task fetch, post-task notification and idle login agent. Keep local-only operation as default.
- [x] Exercise two synthetic Macs, offline recovery, tampering, no-op updates and overlapping changes on temporary repositories.
- [x] Update the operator guide and ledger with setup, exposure, checks and unverified activation.

## Open questions
None.
