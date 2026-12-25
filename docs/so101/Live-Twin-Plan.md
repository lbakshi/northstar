# Plan

Show the wrist mapper’s measured observations in the Live SO-101 twin so one camera can inspect the arm and its surroundings together.

## Scope
- In: The existing Skydive website, its offline fixtures, viewer instructions and ledger.
- Out: [Mapping and recognition](Live-Map-Plan.md), changes to motion, new services, approval policy, deployment and physical operation.

## Action items
- [x] Trace paired poses, the outline pass, the [private replay](../../ledger.md#issue-2-wrist-feedback) and the [two-file release](../../adapters/skydive/delivery/README.md).
- [x] Coordinate the [handoff with 07d8](../../ledger.md#live-map-interface). Consume measured base-frame metres once and leave geometry independent of subsequent joint changes.
- [x] Draw captured colors and supported faces with a confidence key. Keep unknown space empty. Share the twin’s orbit, zoom and fit.
- [x] Separate display visibility and opacity from capture and clearing. Preserve stale-feed warnings, pilot controls and mode isolation.
- [x] Verify the integrated view with synthetic and private recorded observations before removing the old canvas and its interactions.
- [x] Display optional runner recognition metadata from the [updated handoff](../../ledger.md#live-map-interface) and test with synthetic responses only.
- [x] Exercise desktop and mobile layouts, check-live-map.mjs, check-modes.mjs, rehearse.py and the simulated Skydive tests. Check the delivery file boundaries.
- [x] Update the [viewer guide](../../adapters/skydive/README.md#live-surroundings) and [ledger](../../ledger.md#live-twin-surroundings).
- [x] Publish to main and report the [website verification and approval status](../../ledger.md#live-twin-surroundings).
- [x] Remove the extra Wrist mapping section, thumbnail and progress widget. Keep 03 Joint pilot, the camera feed and Practice intact.
- [x] Keep map feedback and export with the twin controls. Preserve the existing slow scan actions, stop and capability checks.
- [x] Check the Live layout and mode transitions in headless Chrome. Repeat the private replay, simulated pilot rehearsal and Skydive tests.
- [x] Update the viewer guide and hand off the verified website revision for approval through the ledger.

## Open questions
- None.
