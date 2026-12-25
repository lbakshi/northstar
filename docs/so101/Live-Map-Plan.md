# Plan

Keep matched wrist points visible throughout a Skydive Live session so the operator can watch new observations accumulate and distinguish them from older estimates.

## Scope
- In: Live view in `adapters/skydive`, observation memory for Astra, offline checks, the [viewer guide](../../adapters/skydive/README.md#live-surroundings) and release handoff.
- Out: Physical trials, new motion authority, changing depth acceptance, storing images and deployment policy.

## Action items
- [x] Trace the missing reference and 15-second expiry against the [issue 2 replay](../../ledger.md#issue-2-wrist-feedback).
- [x] Separate retained points from fresh frame comparisons. Reset the comparison on interruptions and clear tab data when leaving Live.
- [x] Add clear and fit controls, automatic framing, high-contrast markers and visible age, reference progress and feed state.
- [x] Show the measured arm and camera reference, merge registered observations and draw local surfaces only where supported. Mark candidate objects, uncertain geometry and unknown space.
- [x] Give Astra accumulated observations, object identification and uncertainty within a goal. Keep all geometry advisory and raw frames local to the existing workflow.
- [x] Automatically map paired observations in the runner across direct and queued goals. Choose informative views within task limits, with no separate actuation path.
- [x] Store geometry privately on the runner Mac, match workspace and calibration, revalidate against new observations and test restarts, changes, interrupted writes and deliberate clearing.
- [x] Deliver a read-only view of accumulated geometry to late viewers through the authenticated bench. Keep the website functional without that runtime update.
- [x] Match stable, distributed observations to versioned environments. Keep incomplete and conflicting observations separate from recognized geometry.
- [x] Verify public repository exclusion, private compressed version transfer in synthetic checkouts, offline reconciliation and concurrent edits.
- [x] Pull compatible archives before each task in configured workspaces. Queue validated changes on exit and retry from an independent login agent while idle. Test offline completion, restart, reconnection, duplicate suppression and concurrent edits.
- [x] Extend `check-live-map.mjs` for accumulation, age, stale recovery, clear, stop and mode isolation without hardware.
- [x] Replay the private scan offline and inspect desktop and phone layouts. Run the mode fixture, Skydive tests and simulated pilot rehearsal.
- [x] Update the viewer guide and ledger. Publish through the existing website approval workflow and check its status.

## Handoff
- [Operator guide](Spatial-Memory.md) and [verified checks](../../ledger.md#live-map-interface). The approved website, separately installed portal relay and optional private Git storage have distinct activation steps. No physical test included.
