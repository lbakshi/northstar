# Plan

Measure encoder-only SO-101 gripper prediction error across matched reaching heights in an isolated MuJoCo experiment with hidden shoulder and elbow alignment shifts.

## Scope
- In: Synthetic upright reaches, a count-only position estimator, paired alignment and sensor comparisons, independent scoring, tests and results on `codex/so101-practice`.
- Out: The other worktree, its training data, challenges and scoring, hardware, cameras, physical calibration, changes to the practice interface, upstream model or aircraft.

## Action items
- [x] Review the README, ledger, offline twin guide, encoder profile, trajectory solver and simulation tests.
- [ ] Claim the height study on the practice branch and keep the training baseline isolated.
- [ ] Predict tool XYZ from six integer counts and static geometry with no access to target or simulator state.
- [ ] Generate matched low to high reaches with MuJoCo dynamics and compare aligned, misaligned and noisy encoder feedback.
- [ ] Measure 3D and vertical error, 5 mm success and target tracking separately. Check invalid counts, contact, limits and matched case coverage.
- [ ] Test reproducibility and estimator independence. Run the study, Python simulation suite, Canopy checks and coupled X6 check with three scouts.
- [ ] Update `sim/so101/twin/README.md` and `ledger.md` with results, assumptions and remaining limitations.
- [ ] Review the staged changes, verify unchanged training inputs, push and confirm the upstream revision.

## Open questions
- None.
