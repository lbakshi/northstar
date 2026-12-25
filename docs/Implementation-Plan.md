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
- [ ] Verify the synthetic website rehearsal and offline checks on the PR. Record the handoff without activating production.

## Open questions
- None.
