# Plan

Give Astra a way to back away from a visibly separate obstacle, check the result and try a different camera angle while framing the whole target.

## Scope
- In: Wrist evidence, directional checks along the proposed sweep, bounded recovery for camera goals, synthetic tests and private replay.
- Out: Overriding safety stops, pulling on a possible snag, changing physical limits, auto-requeueing or publishing images.

## Action items
- [x] Review the [framing guide](so101/Astra-Filming.md), [map limits](so101/Spatial-Memory.md) and [last physical result](../ledger.md#attended-camera-framing-result).
- [x] Assess target edges and possible strand contact from each paired exposure before choosing a camera path.
- [x] Reject approach to the reported strand direction at planning and dispatch. Retain the whole-arm map checks.
- [x] Check separation after a retreat and try a distinct angle within the session. Keep holds, cancellation, budgets and observation-only goals final.
- [x] Exercise success, failed retreat, occlusion, snag risk, stale inputs and cancellation in synthetic tests. Inspect the saved issue views privately.
- [x] Run focused and broader offline tests. Update the operator guides, practice evidence and ledger before publishing.
- [x] Record the attended check on `3a9be6c`. The gap was unresolved and no movement was attempted.
- [ ] Make the stationary recheck inspect shadow detail alongside the unmodified exposure. Replay privately without any connection to the arm.
- [ ] Verify a delayed stop receipt and manual label cleanup in offline queue tests. Preserve one-use claims and require a later explicit approval.

## Open questions
- None.
