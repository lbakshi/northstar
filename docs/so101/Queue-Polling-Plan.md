# Plan

Reduce idle GitHub reads on the supervised Mac runner while keeping immediate pickup between tasks.

## Scope
- In: Idle reads and temporary read failures in [run_queue](../../adapters/skydive/astra.py), offline timing tests and the [pickup guide](Astra-Filming.md#continuous-supervised-pickup).
- Out: The monitor, active safety checks, eligibility, completion, deployment and physical operation.

## Action items
- [x] Separate the runner’s idle waits from the monitor and active issue checks.
- [x] Test the 30-second wait, the ten-minute boundary and the five-minute wait with a simulated clock.
- [x] Use elapsed idle time for empty queues and retryable reads.
- [x] Check immediately after completion and restart the short interval when idle again.
- [x] Document the schedule and verify handoff, cancellation and fault behavior offline.
- [x] Run simulation checks, record evidence in the [ledger](../../ledger.md#astra-idle-polling) and publish to main.

## Open questions
- None.
