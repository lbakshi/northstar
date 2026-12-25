# Plan

Exercise Skydive Practice through an isolated local browser and check the simulated wrist, joint readings and map against the same sequence of events.

## Scope
- In: Headless browser, private loopback server, real simulation worker, synthetic camera input, negative checks and handoffs.
- Out: Shared running servers, saved recordings, peer credentials, physical access, deployment and product changes owned by the other worktrees.

## Action items
- [x] Review the [Practice plan](Skydive-Practice-Plan.md), [portal](../../adapters/skydive/README.md), [arm scenarios](../../sim/so101/planning/README.md) and [camera replay](../../sim/workspace/reconstruction/README.md).
- [ ] Coordinate the independent arm, surface and viewpoint handoffs on the work board.
- [ ] Start a fresh Practice server on a private ephemeral port. Block external requests, pilot traffic, live feeds and stored camera data.
- [ ] Exercise the browser through direct, obstructed, hidden and occluded scenes. Check simulated feedback, decision images and time ordering.
- [ ] Check reset, delayed results and switching modes with synthetic data. Keep missing depth distinct from clearance.
- [ ] Run the integration checks against published revisions, document reproduction and record remaining gaps in the ledger.

## Open questions
- None
