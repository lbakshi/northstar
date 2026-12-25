# Plan

Restore camera-only registration through the full simulated wrist movement and show when the last leg contributes fresh depth.

## Scope
- In: Practice tracking, causal stereo updates, synthetic exposure sampling through the endpoint, independent evaluation and offline playback.
- Out: Motion, hardware, portal, shared view selection, planner, simulator state in estimation and changes to the snapshot contract.

## Action items
- [x] Check the [prior replay](README.md#replay-the-so-101-practice-wrist), work board and exposure boundary.
- [x] Reproduce the loss on the same JPEGs and isolate the failing registration stage.
- [x] Add a regression for late surface evidence, epoch continuity and endpoint coverage.
- [x] Recover valid observations without relaxing evidence thresholds or guessing a trajectory.
- [x] Check camera estimates against separate simulated reference poses after capture.
- [x] Replay at desktop and phone widths and verify backward scrubbing, rejection and reset.
- [x] Run vision and affected simulation checks, update the README and publish evidence in the ledger.

## Open questions
- None
