# Plan

Pair each Skydive Practice wrist image with the available camera reconstruction and advisory viewpoint at its own simulation time.

## Scope
- In: Local Practice, simulation worker, reversible playback, missing evidence, warnings and mode isolation.
- Out: Physical access, deployment, changes to pilot behavior, perception algorithms and independent integration tests.

## Action items
- [x] Review [surface](../../ledger.md#practice-surface-handoff), [viewpoint](Wrist-Viewpoints.md), [portal](../../adapters/skydive/README.md) and [independent test](Skydive-Integration-Plan.md) handoffs.
- [ ] Enrich decision images with paired measurements, optional per-run surface snapshots and proposed views. Preserve the collision report independently.
- [ ] Show the decision JPEG, separate relative map, proposed observation, planned route and stop state alongside the twin. Reset and scrub in both directions.
- [ ] Check queued polling and WebSocket callbacks with mocks when leaving Live. Test cancellation and exclude traffic to control and telemetry paths.
- [ ] Run worker and portal unit tests, simulation discovery and isolated headless browser checks for detour, hidden, occluded and missing data cases.
- [ ] Update the Skydive guide, playbook and work board with checked revisions, interface details and remaining limitations.

## Open questions
- None.
