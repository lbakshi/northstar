# Plan

Handle an SO-101 cold start with one supervised gripper request and help Lakshya distinguish the startup lock from other failures using saved Mac evidence.

## Scope
- In: Local capture review, an explicit Mac startup option based on the Pi gripper procedure, independent stop evidence, synthetic packet tests and handoff notes.
- Out: Live hardware access, automatic torque enable, initializing all joints, other axes, relaxing checks, changing the Astra request contract or deploying to the Pi.

## Action items
- [x] Check the Mac handoff, ledger, physical lessons, Pi cold start, ordinary motion, publisher and existing tests. Reproduce the lock offline.
- [x] Add a file-only diagnosis for saved stationary and motion captures. Distinguish direct evidence of the rejection from unset targets and unrelated failures.
- [x] Share the measured gripper engagement with the Pi. Preserve fresh all-joint sweeps, operator consent, bounded ramp, stop, release and failure reporting.
- [x] Separate the operator startup choice from Astra requests and require a fresh, matching restrained stop for follow-up movement.
- [x] Test missing consent, drift, stale goals, telemetry faults, silent or partial servo replies, failed engagement, evidence reuse and publication without devices or GitHub. Compare against Lakshya’s ledger update at 1828aa8.
- [x] Run targeted packet tests, hardware unittest discovery and the offline startup demo. Compare timing and write order.
- [x] Update the hardware guide, Mac handoff, movement guide, practice playbook and ledger with limits and remaining physical checks.
- [ ] Review staged changes, check whitespace, save via the ownership guard and verify main.

## Open questions
- None.
