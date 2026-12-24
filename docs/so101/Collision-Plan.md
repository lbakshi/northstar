# Plan

Give Astra a repeatable way to route the simulated upright SO-101 around obstacles, then use its wrist camera to locate an obstacle before choosing a route.

## Scope
- In: Versioned bench scenes, bounded joint-space search, measured motion checks, synthetic wrist images and a headless demo with optional viewing.
- Out: Physical commands, live feeds, changes to the ongoing workspace survey, training and payloads.

## Action items
- [x] Review the Mac handoff, playbook, workspace camera, twin and trajectory checks.
- [x] Check limits, table, self-contact and obstacles throughout direct and alternative paths. Reject invalid starts, goals and exhausted searches.
- [x] Run candidates against MuJoCo dynamics and verify settled progress from measured state before continuing.
- [x] Test the forearm crossing, direct travel, refusal and tracking faults with targeted simulation tests.
- [x] Pair a projected wrist JPEG with the measured pose. Locate a marked obstacle from pixels, reject insufficient evidence and verify a route against the hidden scene.
- [x] Show the moving wrist POV in a replay of the measured rollout. Keep extra display frames separate from decision exposures.
- [x] Test camera identity, timing, occlusion and a changed layout. Run unittest discovery in tests/simulation and relevant camera checks.
- [x] Document commands, assumptions and results in the arm guide, README and ledger. Verify the direct push to main.

## Open questions
- None.
