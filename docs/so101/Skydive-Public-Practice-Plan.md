# Plan

Open the full SO-101 simulator from public Skydive Practice in an independent browser context with no connection to the physical bench.

## Scope
- In: Practice entry, this Mac's loopback simulator, synthetic scenes, mode transitions, tests and operator handoff. Keep local app changes and credentials outside Git.
- Out: Physical sessions, changes to live controls, the gateway, deployment workflow, pins or approvals.

## Action items
- [x] Check the [two-file release](../../adapters/skydive/delivery/README.md), mode transitions and [simulator contract](../../tests/integration/skydive/README.md) after syncing main.
- [x] Check the isolated server on port 8767 for synthetic configuration and bounded previews. Keep credentials, history and commands out.
- [x] Add an explicit action to public SO-101 Practice. Preserve the inline pose preview, Live and local simulation.
- [x] Update the local launcher for the documented stable portal and on-demand simulation. Check sign-in without starting the pilot.
- [x] Test mode visibility, simulated navigation, disabled hardware paths and offline failure. Run all seven scenes and the existing pilot rehearsal against synthetic fixtures. See the [combined results](../../ledger.md#skydive-practice-on-the-viewers-computer).
- [x] Update the [portal guide](../../adapters/skydive/README.md), [playbook](../SO101-Practice-Playbook.md), integration guide and [ledger](../../ledger.md).
- [x] Publish via main and check the existing review gate. [Website verification](https://github.com/lbakshi/northstar/actions/runs/51721676557) passed for `82efdb9`. Approval and activation are separate from simulator verification.

## Open questions
- None.
