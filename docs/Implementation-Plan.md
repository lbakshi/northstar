# Plan

Use the existing trusted `astra-task` label to approve one supervised physical goal so the operator can run a queued issue without typing `START`.

## Scope
- In: GitHub issue creation, the Mac queue and supervised runner, offline tests and the operator guide.
- Out: Automatic dispatch, changes to trusted authors, physical trials, controller changes and website deployment.

## Action items
- [x] Trace issue selection, claim, cancellation, replay protection and completion from the [filming guide](so101/Astra-Filming.md) through the Skydive adapter.
- [x] Test both issue selectors, ineligible and withdrawn issues, direct approval and verified closure with fake GitHub and peer connections.
- [x] Skip the start prompt only for eligible issues. Preserve terminal supervision, authentication and fresh checks before motion.
- [x] Add a GitHub task template and explain label approval in the queue, CLI and filming guide.
- [x] Run the focused Astra and issue tests, Python unittest discovery in tests/simulation and the headless Skydive queue fixture.
- [x] Clarify approval in the existing GitHub label description and verify the published issue template.
- [x] Record the verified behavior and limits in the [ledger](../ledger.md#astra-issue-authorization) and publish to main.

## Open questions
- None.
