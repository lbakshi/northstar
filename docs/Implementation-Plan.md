# Plan

Make the [shared ledger](../ledger.md) the starting point for each Northstar task so agents can reuse prior work and coordinate with current owners.

## Scope
- In: Northstar’s [agent instructions](../AGENTS.md), work board and handoff.
- Out: Global settings, other repositories, runtime changes and the [completed SO-101 publication work](https://github.com/lbakshi/northstar/blob/7fd02de6e75c2bb85d65988db6d4a01b14cca9ca/docs/Implementation-Plan.md).

## Action items
- [x] Compare the [README](../README.md), agent instructions and latest ledger entries.
- [x] Require a fresh ledger review before choosing, claiming, delegating or resuming work.
- [x] Explain how to handle completed work, active owners and updated decisions.
- [x] Preserve the coordinator’s responsibility for blinded evaluations.
- [x] Check links and walk through a prior handoff. No executable behavior changes, so no test files need updating.
- [x] Record the outcome in the ledger and run `git diff --cached --check` before publishing to main.

## Open questions
- None.
