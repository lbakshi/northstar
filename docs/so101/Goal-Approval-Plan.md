# Plan

Use the operator’s direct supervised goal or a trusted `astra-task` issue as approval for that one physical SO-101 task.

## Scope
- In: Direct and slow-scan approval, trusted issue coverage, operator guidance and offline checks.
- Out: Queue dispatch, completion policy, requeue, new trusted authors, hardware changes and live operation.

## Action items
- [x] Trace the [runner](../../adapters/skydive/astra.py), issue checks and [filming guide](Astra-Filming.md).
- [x] Test direct goals and slow scans without keyboard confirmation, including host-specific login and blank or conflicting input.
- [x] Remove the redundant prompt. Preserve the terminal, login, fresh issue checks, motion limits and stops.
- [x] Update the CLI help, [agent instructions](../../AGENTS.md) and direct goal guidance for one-task approval and wrist image sharing.
- [x] Run focused Astra and issue tests and unittest discovery in tests/simulation with offline fixtures.
- [x] Recheck the integrated runner after the parallel completion and feedback changes.
- [x] Record the results and remaining limits in the [ledger](../../ledger.md#astra-direct-goal-approval) and verify the published revision.

## Open questions
- None.
