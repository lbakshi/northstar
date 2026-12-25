# Plan

Build a causal, orbitable replay of textured surfaces from Astra’s autonomous camera survey, beginning with wrist images alone.

## Scope
- In: Image-only incremental surface estimates, a varied private tabletop renderer, local replay, evaluator and vision checks.
- Out: Shared mapper, camera policy, explorer, viewer and plan, physical feeds, teleoperation, training and motion.

## Action items
- [x] Check the committed snapshot fields, work board, vision setup, survey behavior and ignored output location.
- [x] Feed only calibrated images and allowlisted estimates into the new surface map. Reject weak, duplicate or disputed evidence.
- [x] Render a seeded tabletop with depth and occlusion for the existing survey.
- [x] Inspect and share the first wrist-only replay with a stable orbit, scrubbing and sparse comparison.
- [x] Consume the camera review that landed in 05cb1b1. Compare a faulty image with a confirmed panel move in the existing challenge.
- [ ] Verify memory, disocclusion, change handling, tracking loss, epoch isolation and identical prefixes in tests/vision.
- [ ] Compare wrist, drone, fixed and mixed surveys against withheld views and sparse points after capture.
- [ ] Run vision and affected simulation regressions and check local playback in isolated headless Chrome at desktop and phone sizes.
- [ ] Document reproduction, experimental choices, limitations and evidence in the local README and ledger.

## Open questions
- None
