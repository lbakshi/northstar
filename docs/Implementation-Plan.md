# Plan

Test whether timed encoder traces from the simulated SO-101 can recover hidden shoulder lift and elbow zero offsets to within ±0.25° on both joints.

## Scope
- In: An offline MuJoCo calibration experiment on `codex/so101-practice`, a count-only estimator with explicit model assumptions, independent scoring and repeatable results.
- Out: The separate training worktree, challenges and scoring, hardware, cameras, real calibration writes and changes to the practice simulator or upstream model.

## Action items
- [x] Inspect the README, ledger, saved profile, dynamics, height study and regression tests.
- [x] Claim the isolated calibration study and preserve the training baseline.
- [x] Generate contact-free simulated traces from encoder-relative starts with hidden absolute offsets. Retain only integer readings for inference.
- [x] Fit the two offsets from gravity-driven motion and reject uninformative traces. Demonstrate the ambiguity without a gravity reference.
- [x] Score both joints jointly on unseen offsets and compare quantization, noise and model mismatch. Check corrected gripper predictions at independent heights.
- [x] Test separation of observations and truth, reproducibility, input bounds and failure modes. Run the Python simulation suite and the standalone and coupled Canopy checks with three scouts.
- [x] Document commands, assumptions, results and the limits of encoder-only calibration in the twin guide and ledger.
- [x] Review the scoped diff, verify training inputs and saved calibration are unchanged, push and confirm the upstream revision.

## Open questions
- None.
