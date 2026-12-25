# Plan

Let Joshua use Skydive’s SO-101 Practice mode to preview a target, inspect a collision and watch the digital twin follow measured MuJoCo motion. Share the measured pose display with the existing read-only telemetry view.

## Scope
- In: Local Practice controls, independent simulation worker, simulated obstacles, wrist view, scrub/play controls, measured pose and tool estimates, offline tests and instructions.
- Out: Physical tests, changes to pilot commands, Pi software, live clearance decisions, public deployment and the other worktrees’ mapping algorithms.

## Action items
- [x] Check the Skydive UI, server, pulse boundary, twin, planner and concurrent mapping work.
- [x] Turn scenarios and editable goals into timestamped MuJoCo observations and obstacle reports. Test direct, detour, blocked, invalid and occluded cases.
- [x] Add an isolated local preview endpoint with input checks and a bounded worker. Test Pi and peer isolation and missing setup.
- [x] Connect Practice controls, collision feedback, 3D motion, wrist view and telemetry. Cancel stale previews on changes. Keep manual controls and the separate active perception comparison available.
- [x] Verify the portal in isolated headless Chrome with synthetic input, including small screens and no pilot traffic from Practice. Run simulation and Skydive regressions.
- [x] Update the Skydive and simulator guides, playbook and ledger. Verify publication to main.

## Open questions
- None.
