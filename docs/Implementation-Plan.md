# Plan

Preserve this SO-101 follower's measured calibration in the shared ledger so the team can check the arm against its saved profile.

## Scope
- In: Physical joint IDs, signed offsets, travel limits, measurement method and bench verification in `ledger.md`, with a link from the bill of materials.
- Out: Simulator changes, hardware control code and machine-specific logs.

## Action items
- [ ] Compare the local `northstar` profile with the six servo readbacks and the manual sweep.
- [ ] Document encoder wrap, clearance at each endpoint and the limited wrist roll range.
- [ ] Append the six rows and verification evidence to `ledger.md` and update the work board.
- [ ] Link the calibration in `BoM/README.md` and identify outstanding physical measurements.
- [ ] Parse and compare the ledger rows with the JSON profile. Leave simulator tests unchanged because the repository change is documentation only.
- [ ] Review the staged diff, run `git diff --cached --check` and confirm the saved revision on `origin/main`.

## Open questions
- None.
