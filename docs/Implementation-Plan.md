# Plan

Move approved SO-101 training updates to Northstar’s main branch so both Macs can share lessons after the [training merge](https://github.com/lbakshi/northstar/blob/0d54ff894c3d519ded341feee836e0afb491306c/docs/Implementation-Plan.md).

## Scope
- In: Retiring the merged training branch, publishing the ledger and playbook together on main, recovery, regression tests and Mac setup.
- Out: Other branches, physical reads, motion, calibration, simulation changes and publishing synthetic records to GitHub.

## Action items
- [x] Verify the merge and pending records, remove only the merged training branch and check both local and GitHub refs.
- [x] Record the approved change and next owner in the shared ledger.
- [x] Require main tracking origin/main in the isolated publisher and keep the repository, path and retry checks.
- [x] Pin the destination in tests/hardware/test_so101_publish.py and verify recovery from other branches in tests/hardware/test_so101_training.py.
- [x] Update AGENTS.md, README.md, the Mac handoff and the hardware guide for both new and existing checkouts.
- [x] Run the publisher tests, python3 -B -m unittest discover -s tests/hardware, the simulation suite and an offline two-checkout lesson and recovery check. Verify document links.
- [x] Review the diff and outgoing history, push to main and verify the remote revision and absence of the feature branch.

## Open questions
- None.
