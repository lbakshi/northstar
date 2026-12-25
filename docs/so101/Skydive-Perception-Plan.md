# Plan

Pair each Skydive Practice wrist image with the available camera reconstruction and advisory viewpoint at its own simulation time.

## Scope
- In: Local Practice, simulation worker, reversible playback, missing evidence, warnings and mode isolation.
- Out: Physical access, deployment, changes to pilot behavior, perception algorithms and independent integration tests.

## Action items
- [x] Review [surface](../../ledger.md#practice-surface-handoff), [viewpoint](Wrist-Viewpoints.md), [portal](../../adapters/skydive/README.md) and [independent test](Skydive-Integration-Plan.md) handoffs.
- [x] Enrich decision images with paired measurements, optional per-run surface snapshots and proposed views. Preserve the collision report independently.
- [x] Show the decision JPEG, separate relative map, proposed observation, planned route and stop state alongside the twin. Reset and scrub in both directions.
- [x] Check queued polling and WebSocket callbacks with mocks when leaving Live. Test cancellation and exclude traffic to control and telemetry paths.
- [x] Run worker and portal unit tests, simulation discovery and isolated headless browser checks for detour, hidden, occluded and missing data cases.
- [x] Update the Skydive guide, playbook and work board with checked revisions, interface details and remaining limitations.
- [x] Reproduce 07d8’s intermittent return-to-Live assertion with synthetic responses. Check actual polling before changing the test.
- [x] Verify repeated polling and zero Practice requests in isolated headless Chrome and Chromium shell 1243. Record the result in the ledger.

## Open questions
- None.
