# Plan

Let Astra use camera evidence to choose better angles when it has unresolved landmarks or incomplete coverage in an unfamiliar scene.

## Scope
- In: Simulated view choices, camera evidence, survey diagnostics, replay, tests and reproducible comparisons.
- Out: Hardware, teleoperation, pretraining, route scripts, ground truth in planning and surface reconstruction work.

## Action items
- [x] Check the survey, mapper, review logic and ten incomplete results at 05cb1b1.
- [ ] Trace where the remaining image budget goes and distinguish weak coverage from open questions.
- [ ] Choose rechecks using predicted overlap, useful new baselines and prior outcomes. Keep registration and corroboration requirements.
- [ ] Expose the reason for each extra angle and outstanding gaps in the offline report and replay.
- [ ] Add focused vision tests for adaptive decisions, stale or unhelpful evidence and bounded stops.
- [ ] Compare the original cases and fresh layouts at the same budget. Run vision and simulation regressions and check replay behavior.
- [ ] Update README.md, sim/workspace/README.md and ledger.md with evidence and limits. Verify the staged changes and direct push.

## Open questions
- None.
