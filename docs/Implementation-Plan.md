# Plan

Use camera evidence to decide when to hold a conflicting observation, seek an independent angle, preserve earlier landmarks or revise the map.

## Scope
- In: Simulation survey, camera reliability during a session, landmark checks, targeted views, offline replay and regression evidence.
- Out: Live observer behavior, hardware, teleoperation, pretraining, scripted routes and fixed camera rankings.

## Action items
- [x] Review the workspace guide, survey, visual mapper, explorer, tests and earlier conflict results.
- [ ] Compare observations before changing the map. Track source reliability and unresolved regions through missing views, disagreement and recovery.
- [ ] Select useful new angles from projected disputed landmarks. Require fresh, overlapping evidence before resolving them or finishing coverage.
- [ ] Exercise misleading views, real scene changes, repeated views, dropout and recovery. Expose decisions in the simulation report and replay.
- [ ] Run vision and simulation regressions, repeat matched layouts and check the replay headlessly.
- [ ] Update README.md, sim/workspace/README.md and ledger.md with findings and limits. Review staged files and verify the guarded main push.

## Open questions
- None.
