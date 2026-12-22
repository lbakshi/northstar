# Plan

Make Astra's physical SO-101 observations and reviewed lessons portable between two Macs using the same calibrated arm, a shared device description and a read-only interface.

## Scope
- In: Mac handoff, versioned calibration and playbooks, offline and board-only checks, opt-in read-only telemetry, portable physical observations and repeatable comparison on both hosts.
- Out: Hardware access without operator confirmation, calibration or torque writes, powered motion before physical restart validation, model weight updates and changes to the other worktree.

## Action items
- [x] Check the README, ledger, practice guide, hardware placeholders, original profile, twin reference, tests and reviewed playbooks. Confirm the same arm moves between Macs.
- [x] Claim the handoff in `ledger.md`. Preserve both reviewed versions and the six-joint reference in `docs/so101/`.
- [ ] Document the physical objective and the separation of ordinary sessions from blinded evaluations in `AGENTS.md`, both READMEs, `docs/SO101-Mac-Handoff.md` and the practice playbook.
- [ ] Add a versioned arm description, a local USB inventory and an opt-in, addressed READ-only adapter. Keep serial paths, raw logs, credentials and machine state out of Git.
- [ ] Give Astra a shared physical record of measured behavior, calibration checks, stop evidence and unresolved risks. Compare independent observations by joint and identify differences without replaying targets.
- [ ] Test packet and profile rejection, host-independent comparisons, stale goals and safe defaults with synthetic inputs. Run the complete simulation and hardware test suites offline.
- [ ] Check reference hashes, document links, the demo and observation in a fresh export. Record what still needs the supported physical arm, operator approval and the second Mac.
- [ ] Update the ledger, inspect staged files and confirm the pushed branch.

## Open questions
- None.
