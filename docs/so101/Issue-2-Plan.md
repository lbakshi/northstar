# Plan

Diagnose missing wrist feedback during the supervised scan and make issue 2 available for one new attempt without replaying a movement.

## Scope
- In: Mac peer, issue history, local queue verification and [Skydive feedback](../../adapters/skydive/README.md#live-synchronization).
- Out: Changes to the Pi, deployment, task authorization, motion limits or automatic recovery.

## Action items
- [x] Trace paired capture, delivery, motion receipts, Stop and the [filming queue](Astra-Filming.md).
- [x] Measure delivery passively and distinguish missing packets from stale poses.
- [x] Handle delayed feedback while preserving cancellation, single dispatch and fresh observation requirements.
- [x] Permit a deliberate requeue of the reviewed issue while keeping previously claimed IDs protected.
- [x] Test delayed and missing packets, Stop, edits, cancellation and replay with simulated peers and GitHub.
- [x] Run the simulation and Skydive regressions. Document the measured limits.
- [x] Verify the waiting issue in GitHub and on the runner Mac.

## Open questions
- None.
