# Plan

Keep the supervised Astra queue moving after a reported task stop or failure while keeping retries separate from pickup of other issues.

## Scope
- In: Foreground and background continuous pickup, outcome handling, tests, queue messages and the [filming guide](so101/Astra-Filming.md).
- Out: Single-goal behavior changes, automatic retries, controller changes, live tasks and physical operation.

## Action items
- [x] Trace the queue wait, result reporting, shutdown controls and one-use retry approval.
- [x] Remove the wait for a particular issue after a confirmed stop or failure.
- [x] Preserve operator shutdown, controller fault handling, cancellation and uncertain GitHub handoffs.
- [x] Test consecutive outcomes, fresh queue reads, idle polling and later relabelling in synthetic sessions.
- [x] Update runner and monitor instructions and run focused tests, simulation discovery and the headless fixture.
- [x] Record the updated behavior and evidence in the [ledger](../ledger.md) and publish to main.

## Open questions
- None.
