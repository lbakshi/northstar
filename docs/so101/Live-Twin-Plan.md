# Plan

Show the wrist mapper’s measured observations in the Live SO-101 twin so one camera can inspect the arm and its surroundings together.

## Scope
- In: The existing Skydive website, its offline fixtures, viewer instructions and ledger.
- Out: [Mapping and recognition](Live-Map-Plan.md), changes to motion, approval policy, bench deployment and physical operation.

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

## Restore the last scan on refresh

- [x] Check the [release boundaries](Spatial-Memory.md#release-boundaries), queue, bench access and local maps. The operator confirmed the bench Mac is unavailable.
- [x] Reuse the versioned map library and encrypted transport. Keep credentials and keys off the website and all readable observations out of Git.
- [x] Restore one compatible, unambiguous saved scene as history in the Live twin. Use an optional local Firefox companion on older portals. Retain fresh observations, clearing, pilot isolation and the existing relay path.
- [x] Verify refresh, changed history, conflicts, stale data, mode transitions and no motion using isolated browser fixtures and recorded observations.
- [x] Check the local runner against current main. Preserve all claim, supervision, stop and approval requirements. No physical task.
- [x] Verify the installed companion and sync worker with the macOS login service environment. Test the installed launcher with the saved points.
- [x] Update [the map guide](Spatial-Memory.md), publish through normal website review and record the actual installation and verification status in the ledger.

## Open questions
- None.
