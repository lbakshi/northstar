# Plan

Verify camera framing and saved scene changes independently of website delivery and align the website rehearsal with the simulator's Pillow version.

## Scope
- In: Two GitHub Actions workflows, the offline verification instructions, work board and [previous framing plan](so101/Fixed-Wrist-Plan.md).
- Out: Changes to control behavior, physical tests, production authorization, deployment and live images.

## Action items
- [x] Confirm the website push filter misses changes to framing and scene storage and identify the focused synthetic suites.
- [x] Update the website workflow’s Pillow pin and document the local pin review. Retain the existing production gate.
- [x] Add an independent read-only workflow on pushes to main and pull requests for relevant modules, tests and CI configuration.
- [x] Run the existing framing, image evidence and storage suites with Pillow 13.0.0, including cancellation, malformed input, identity isolation and the additional scene round-trip cases.
- [x] Check workflow triggers, negative paths and permissions, and document the local commands. The existing cases cover the unchanged application behavior.
- [x] Verify the initial PR rehearsal, policy and offline checks on `bb38e87` without activating production.
- [x] Resolve the concurrent work board update, preserving both the partial-view results and the CI record.
- [x] Cover the new offline comparison and matching tests on `09b8723` in the framing workflow. Update the local instructions, check the paths and rerun the focused tests.
- [x] Confirm the expanded PR checks on `fdf33d5` and trace the camera recovery path missed by both trigger lists.
- [x] Include the six suites’ imported modules and bench profile in the shared filter. Verify both events and negative controls.
- [ ] Check PR #5 on the new revision before merging.

## Open questions
- None.
