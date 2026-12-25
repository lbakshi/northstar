# Plan

Require the isolated Skydive Practice browser and camera checks before GitHub can request production approval for a website revision.

## Scope
- In: Headless browser, private loopback server, real simulation worker, synthetic camera input, negative checks, website CI and the workflow pin for new installations.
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
- [x] Review the [website workflow](../../.github/workflows/skydive.yml), [delivery guide](../../adapters/skydive/delivery/README.md), updater, installer and release tests.
- [x] Add a required Practice job to each website run. Preserve pilot verification, release triggers, production review and read-only access.
- [x] Check that a failed, cancelled or skipped prerequisite cannot request approval. Run the isolated suite, mock transitions and delivery tests.
- [x] Confirm the published jobs run on the same revision in [GitHub Actions](https://github.com/lbakshi/northstar/actions/runs/51696190727). Leave approval to the owner.
- [x] Pin the verified workflow revision for fresh installs. Document the [existing Mac handoff](../../adapters/skydive/delivery/README.md#adopt-the-practice-workflow-on-an-existing-mac), older pending runs and test commands in the delivery and integration guides. Record results in the [ledger](../../ledger.md#skydive-practice-before-production-review).

## Open questions
- None
