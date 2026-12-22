# Plan

Make Astra's physical SO-101 observations and reviewed lessons portable between two Macs using the same calibrated arm, a shared device description and a read-only interface.

## Scope
- In: Mac handoff, versioned calibration and playbooks, offline and board-only checks, opt-in read-only telemetry, portable physical observations and repeatable comparison on both hosts.
- Out: Hardware access without operator confirmation, calibration or torque writes, powered motion before physical restart validation, model weight updates and changes to the other worktree.

## Action items
- [x] Check the README, ledger, practice guide, hardware placeholders, original profile, twin reference, tests and reviewed playbooks. Confirm the same arm moves between Macs.
- [x] Claim the handoff in `ledger.md`. Preserve both reviewed versions and the six-joint reference in `docs/so101/`.
- [x] Document the physical objective and the separation of ordinary sessions from blinded evaluations in `AGENTS.md`, both READMEs, `docs/SO101-Mac-Handoff.md` and the practice playbook.
- [x] Add a versioned arm description, a local USB inventory and an opt-in, addressed READ-only adapter. Keep serial paths, raw logs, credentials and machine state out of Git.
- [x] Give Astra a shared physical record of measured behavior, calibration checks, stop evidence and unresolved risks. Compare independent observations by joint and identify differences without replaying targets.
- [x] Test packet and profile rejection, host-independent comparisons, stale goals and safe defaults with synthetic inputs. Run the complete simulation and hardware test suites offline.
- [x] Check reference hashes, document links, the demo and observation in a fresh export. Record what still needs the supported physical arm, operator approval and the second Mac.
- [x] Update the ledger, inspect staged files and confirm the hardware checkpoint on the training branch.

## Validation
- Reproduced the recorded travel and checked the saved profile, configuration and reviewed guidance. The [Mac handoff](SO101-Mac-Handoff.md) describes reuse and evidence review.
- Passed 18 hardware tests with synthetic inputs and 30 simulation tests in a clean export. Also checked the nine-motion demo, four-vehicle test and a temporary combination with the practice branch. See the [verification record](../ledger.md#so-101-mac-verification).
- Live reads, two physical hosts and powered repeatability are outstanding. The operator has not approved hardware access or confirmed a suitable workspace. A controlled stop and the physical mapping remain unverified.

## Open questions
- None.
