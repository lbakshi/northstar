# Plan

Let Astra use camera evidence to choose better angles when it has unresolved landmarks or incomplete coverage in an unfamiliar scene.

## Scope
- In: Simulated view choices, camera evidence, survey diagnostics, replay, tests and reproducible comparisons.
- Out: Hardware, teleoperation, pretraining, route scripts, ground truth in planning and surface reconstruction work.

## Action items
- [x] Check the survey, mapper, review logic and ten incomplete results at 05cb1b1.
- [x] Trace where the remaining image budget goes and distinguish weak coverage from open questions.
- [x] Choose rechecks using predicted overlap, useful new baselines and prior outcomes. Keep registration and corroboration requirements.
- [x] Preserve explicit image limits and bound automatic extensions to registered rechecks and continuing coverage gains.
- [x] Expose the reason for each extra angle and outstanding gaps in the offline report and replay.
- [x] Add focused vision tests for adaptive decisions, stale or unhelpful evidence and bounded stops.
- [x] Compare the original cases and fresh layouts at the same budget. Run vision and simulation regressions and check replay behavior.
- [x] Update README.md, sim/workspace/README.md and the [ledger](../ledger.md#adaptive-camera-angles) with evidence and limits.

## Open questions
- None.
