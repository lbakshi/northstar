# Plan

Build colored surfaces from overlapping measured wrist views, keep them fixed to the arm base and restore them in the Live twin after a reload.

## Scope
- In: Dense visual stereo, bounded surface accumulation, versioned encrypted history, the private companion, the two-file website and offline verification.
- Out: Physical operation, camera capture on the bench, pilot or planner changes, new motion authority, clearances, image uploads and changes to release approval.

## Action items
- [x] Review the [previous scan](../../ledger.md#saved-scan-in-firefox), [spatial memory](Spatial-Memory.md), tests and [release boundaries](../../adapters/skydive/delivery/README.md).
- [x] Use isolated storage and viewer worktrees to test immutable archive compatibility and the Three.js scene independently. Integrate in a316.
- [x] Estimate depth from calibrated projections of paired wrist images. Reject low texture, poor matches, missing parallax and discontinuities. Never infer hidden surfaces.
- [x] Combine supported colored triangles across observations in the fixed base frame. Keep sparse tracking, recognition, safety and motion inputs separate.
- [x] Persist compatible meshes with the existing encrypted map. Deliver changes to the linked Firefox tab without transmitting images or keys.
- [x] Exercise synthetic geometry, conflicting histories, clears, mode changes and encrypted round trips. Replay the private five views and check actual rendering through reload without an arm connection.
- [x] Run simulation discovery, Skydive checks and simulated pilot rehearsal. Update the viewer guide, spatial memory guide and ledger.
- [x] Publish verified changes to main and check the normal website approval. Confirm the installed companion and clean up the temporary worktrees.

## Open questions
- None.
