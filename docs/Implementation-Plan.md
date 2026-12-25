# Plan

Help Astra compare small wrist-camera movements against the available map and current arm pose before giving up on a framing goal.

## Scope
- In: Local supervised decision loop, nominal swept arm checks, alternative views, private replay, tests and a reviewed retry of issue #4.
- Out: Automatic retries of stopped hardware commands, changing controller limits, publishing captures or deploying a website update.

## Action items
- [x] Review the [spatial memory guide](so101/Spatial-Memory.md), [queue guide](so101/Astra-Filming.md) and the first-view stop.
- [ ] Check full interpolated arm geometry against mapped hazards and retain uncertainty.
- [ ] Offer several small fixed-jaw options with predicted framing changes and reject repeats.
- [ ] Reassess alternative plans within a single task without overriding stops, budget, cancellation or fresh feedback checks.
- [ ] Exercise synthetic obstacles, sparse history, failures and a private offline wrist replay. Run simulation discovery and Skydive checks.
- [ ] Update the two guides and ledger. Publish the runner and verify the active version before any separately attended retry.

## Open questions
- None.
