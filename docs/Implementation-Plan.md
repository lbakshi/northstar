# Plan

Give Astra an unfamiliar simulated environment and measure whether it can build a useful 3D map by choosing each new view from camera evidence.

## Scope
- In: A procedural virtual scene, an observation-only decision loop, bounded exploration, independent scoring, tests and an offline replay.
- Out: Pretraining, saved scene priors, Christmas choreography, teleoperation, live feeds, physical commands and changes to the practice curriculum.

## Action items
- [x] Check README, ledger, workspace, camera guide, handoff, playbook and previous vision tests.
- [ ] Generate varied, repeatable scenes behind a JPEG-only observation boundary.
- [ ] Select a virtual camera displacement from current image features, sparse coverage and tracking quality. Preserve an empty start and stop on a measured goal or an explicit limit.
- [ ] Run the loop in sim/workspace, score the finished reconstruction separately and show what changed at each step in an offline replay.
- [ ] Test scene variation, missing evidence, recovery, clean restarts, objective limits and geometry. Run tests/vision and workspace regression checks.
- [ ] Check fresh random layouts and the replay headlessly. Document evidence and limitations in README, sim/workspace/README.md and ledger.md.
- [ ] Review staged changes, sync and verify the guarded main push.

## Open questions
- None.
