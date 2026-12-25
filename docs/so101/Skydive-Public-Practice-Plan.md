# Plan

Open the full SO-101 simulator from public Skydive Practice in an independent browser context with no connection to the physical bench.

## Scope
- In: Practice entry, isolated simulation origin, synthetic scenes, mode transitions, tests and operator handoff.
- Out: Physical sessions, changes to live controls, the gateway, deployment workflow, pins or approvals.

## Action items
- [x] Check the [two-file release](../../adapters/skydive/delivery/README.md), mode transitions and [simulator contract](../../tests/integration/skydive/README.md) after syncing main.
- [ ] Verify the isolated simulation surface allows only model assets, synthetic configuration and bounded previews. Keep credentials, history and commands out.
- [ ] Add an explicit action to public SO-101 Practice. Preserve the inline pose preview, Live and local simulation.
- [ ] Test mode visibility, simulated navigation, disabled hardware paths and offline failure. Run all seven scenes and the existing pilot rehearsal against synthetic fixtures.
- [ ] Update the [portal guide](../../adapters/skydive/README.md), [playbook](../SO101-Practice-Playbook.md), integration guide and [ledger](../../ledger.md).
- [ ] Publish via main and check the existing review gate. Distinguish simulator verification, website approval and actual activation.

## Open questions
- None.
