# Plan

Keep matched wrist points visible throughout a Skydive Live session so the operator can watch new observations accumulate and distinguish them from older estimates.

## Scope
- In: Live view in `adapters/skydive`, observation memory for Astra, offline checks, the [viewer guide](../../adapters/skydive/README.md#live-surroundings) and release handoff.
- Out: Arm commands, physical trials, changing depth acceptance, storing captures, server changes and deployment policy.

## Action items
- [x] Trace the missing reference and 15-second expiry against the [issue 2 replay](../../ledger.md#issue-2-wrist-feedback).
- [ ] Separate retained points from fresh frame comparisons. Reset the comparison on interruptions and clear all data when leaving Live.
- [ ] Add clear and fit controls, automatic framing, high-contrast markers and visible age, reference progress and feed state.
- [ ] Show the measured arm and camera reference, merge registered observations and draw local surfaces only where supported. Mark candidate objects, uncertain geometry and unknown space.
- [ ] Give Astra accumulated observations, object identification and uncertainty within a goal. Keep all geometry advisory and raw frames local to the existing workflow.
- [ ] Extend `check-live-map.mjs` for accumulation, age, stale recovery, clear, stop and mode isolation without hardware.
- [ ] Replay the private scan offline and inspect desktop and phone layouts. Run the mode fixture, Skydive tests and simulated pilot rehearsal.
- [ ] Update the viewer guide and ledger. Publish through the existing website approval workflow and check its status.

## Open questions
- None.
