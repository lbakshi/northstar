# Plan

Compare the same unfamiliar scenes with a wrist camera alone and with optional camera images that can arrive, disappear and return during a scan.

## Scope
- In: Configurable simulated cameras, positions, angles, lenses and availability, image-only registration, independent accuracy checks and offline replays.
- Out: Physical arm or drone control, live feeds, teleoperation changes, training and prescanning the Christmas setting.

## Action items
- [x] Check the workspace map, camera contracts, simulation guides, prior evidence and vision tests.
- [x] Render different virtual viewpoints and calibrations from the same hidden scene. Keep the original single-camera survey available.
- [x] Use a fresh wrist map per run. Feed it optional overlapping observations with arbitrary camera identities and let the wrist continue when those observations are missing or unusable.
- [x] Compare wrist, drone, fixed and intermittent configurations on matched seeds. Separate wrist movement, extra images, coverage, registration and post-run surface errors.
- [x] Test changing camera counts, geometry, repeat views, dropout, rejoining, invalid or unrelated views and wrist fallback. Run the vision and simulation suites and check the replay headlessly.
- [x] Document results and limits in README.md, sim/workspace/README.md and ledger.md. Check the staged diff and verify the guarded push to main.

## Open questions
- None.
