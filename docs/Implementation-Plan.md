# Plan

Treat a newly reapplied `astra-task` label on a failed or stopped issue as approval for one new supervised attempt.

## Scope
- In: GitHub label checks, queue selection, claim history, supervised pickup, the [filming guide](so101/Astra-Filming.md), issue template and offline tests.
- Out: Physical operation, automatic startup, changes to controller limits, and editing or retrying live tasks.

## Action items
- [x] Trace the existing one-time permission, issue history, outcome labels and runner shutdown paths.
- [x] Distinguish a fresh relabel from leftover labels, unrelated edits and completed claims.
- [x] Recheck eligibility at reservation and consume the approval once across restarts and selectors.
- [x] Keep supervised pickup available for an explicit retry without moving on to unrelated work after a failure.
- [x] Test relabelling, repeated attempts, stale claims, interrupted writes and foreground and background stops.
- [x] Update the operator instructions, run focused tests and simulation discovery, and publish verification to the [ledger](../ledger.md).

## Open questions
- None.
