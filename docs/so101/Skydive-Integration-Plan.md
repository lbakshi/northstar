# Plan

Return Skydive Practice to local testing and restore the original website release workflow from before the Practice CI changes.

## Scope
- In: Only the CI additions from `eb7c7ea`, `0d7e32d` and `59e5958`, plus the work board and final record.
- Out: Portal features, other contributors' changes, installed agents, approval requests, production and hardware.

## Action items
- [x] Compare the [workflow](../../.github/workflows/skydive.yml), [delivery files](../../adapters/skydive/delivery/README.md), tests and guides with `092ec57` and check later work for overlap.
- [ ] Restore the original workflow, installer trust revision, delivery tests and guides. Restore the original local Practice plan with the implementation.
- [ ] Verify exact agreement with the original workflow at `74942c5` and run offline pilot and delivery tests.
- [ ] Run the [seven local scenarios](../../tests/integration/skydive/README.md) and mock mode transitions with the updated portal.
- [ ] Record the results in the ledger, publish and verify GitHub runs only the original release checks.

## Open questions
- None
