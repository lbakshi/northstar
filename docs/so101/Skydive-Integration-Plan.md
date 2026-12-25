# Plan

Exercise Skydive Practice through an isolated local browser and check the simulated wrist, joint readings and map against the same sequence of events.

## Scope
- In: Headless browser, private loopback server, real simulation worker, synthetic camera input, negative checks and handoffs.
- Out: Shared running servers, saved recordings, peer credentials, physical access, deployment and product changes owned by the other worktrees.

## Action items
- [x] Review the [Practice plan](Skydive-Practice-Plan.md), [portal](../../adapters/skydive/README.md), [arm scenarios](../../sim/so101/planning/README.md) and [camera replay](../../sim/workspace/reconstruction/README.md).
- [x] Coordinate the independent arm, surface and viewpoint handoffs on the work board.
- [x] Start a fresh Practice server on a private ephemeral port. Block external requests, pilot traffic, live feeds and stored camera data.
- [x] Exercise the browser through direct, obstructed, hidden and occluded scenes. Check simulated feedback, decision images and time ordering.
- [x] Check reset, delayed results and switching modes with synthetic data. Keep missing depth distinct from clearance.
- [x] Run the [integration checks](../../tests/integration/skydive/README.md) against the published twin and record remaining gaps in the ledger.
- [x] Compare the [integrated perception preview](Skydive-Perception-Plan.md) with independently reconstructed wrist evidence and viewpoint proposals.
- [x] Reject mispaired evidence and check the proposed observation in a separate simulation without resuming the interrupted task.

## Open questions
- None
