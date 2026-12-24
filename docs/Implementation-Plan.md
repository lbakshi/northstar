# Plan

Recognize inactive SO-101 goals at startup and pace gripper targets against fresh measurements so Astra can distinguish a healthy stationary read from readiness to move.

## Scope
- In: Stationary observations and evidence, shared gripper tracking, signed sweep boundaries, deterministic packet tests and offline joint rehearsals.
- Out: Live device access, calibration, automatic alignment, relaxing safety limits, enabling more physical joints or qualifying a lift.

## Action items
- [x] Check the Mac handoff, hardware guide, bench and Pi lessons, supervised movement limits, simulation playbook and existing tests.
- [ ] Represent a stationary zero goal as unset through capture, summary, comparison and lessons. Test invalid and changing readings and keep motion admission separate.
- [ ] Share bounded gripper feedback waits across controllers. Prevent target reversals within a leg and preserve the initial fault through cleanup.
- [ ] Exercise cold starts, delayed feedback, stalls, signed sweeps, interruptions, release and blocked axes on the simulated bus.
- [ ] Run targeted tests, hardware and simulation unittest discovery, the headless practice demo and the safety rehearsal. Review independent link motion and power loss.
- [ ] Update the hardware guide, Mac handoff, supervised movement guide, playbook and ledger with results, limits and remaining bench checks.
- [ ] Review staged changes, check whitespace, save checkpoints and verify main upstream.

## Open questions
- None.
