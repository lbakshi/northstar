# Plan

Test whether the frozen SO-101 encoder fit keeps both zero errors within ±0.25° when backlash, mechanical flex and timing errors affect the same simulated arms.

## Scope
- In: Paired MuJoCo experiments on `codex/so101-practice`, explicit synthetic assumptions, integer encoder histories, regression tests and reproducible results.
- Out: The other training worktree, training inputs, cameras, hardware, saved calibration changes, estimator tuning and upstream model changes.

## Action items
- [x] Inspect the README, ledger, twin guide, calibration code and simulation tests.
- [x] Claim the isolated robustness study on the work board.
- [ ] Model timing error, reversible play and load-dependent deflection in the simulator while keeping all hidden states out of the fit.
- [ ] Add a repeatable twin command comparing each effect and their combination against matched runs of the prior calibration.
- [ ] Test reversal, flex, sampling, range guards, reproducibility, baseline equivalence and the encoder-only input boundary.
- [ ] Run two seeded studies, the Python simulation suite and the standalone and coupled Canopy checks with three scouts.
- [ ] Record the method, pass counts, errors, limitations and next handoff in the twin guide and ledger.
- [ ] Check the scoped diff and unchanged training and calibration files, push and verify the upstream revision.

## Open questions
- None.
