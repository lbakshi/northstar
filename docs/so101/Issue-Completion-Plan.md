# Plan

Close the claimed GitHub issue automatically when Astra completes the goal and the final checks pass, preserving its labels.

## Scope
- In: Shared completion for `--issue`, `--next` and `--queue` per [Joshua’s decision](../../ledger.md#astra-completion-decision), offline tests and the [filming guide](Astra-Filming.md).
- Out: Pickup, authorization, requeue, controller changes, live issues and physical trials.

## Action items
- [x] Trace the runner, scene check, claim validation, GitHub close and withdrawal paths.
- [x] Test automatic closure without input for a selected issue and the next queued issue using fake GitHub and peer data.
- [x] Remove the manual completion prompt. Retain scene and issue checks, cancellation and replay protection.
- [x] Verify stopped, changed and failed tasks cannot be reported as completed. Keep rehearsals read-only.
- [x] Document completion and label handling in the filming guide and runner.
- [x] Coordinate with the continuous runner owner and verify the same closure on each successful queue item.
- [x] Run focused queue and Astra checks, then unittest discovery in tests/simulation. Record results in the [ledger](../../ledger.md#astra-completion-decision).

## Open questions
- None.
