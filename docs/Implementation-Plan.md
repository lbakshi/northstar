# Plan

Let Astra choose a better view when the tabletop map is uncertain and compare what the virtual camera saw with the resulting estimate.

## Scope
- In: Synthetic observations, active viewpoint selection, hidden movement, paired replay and a local Skydive practice link.
- Out: Physical operation, pilot or peer changes, camera calibration, live reconstruction, force sensing and training changes.

## Action items
- [x] Check the workspace replay, Skydive data sources, Mac handoff, playbook, fork incident and 13 baseline workspace tests.
- [x] Choose views from remembered evidence and camera geometry in coordination/astra with no access to scene truth.
- [x] Simulate an unseen change, update the map only from new observations and recheck edge risk. Handle misses and weak evidence.
- [x] Compare synchronized virtual detections and estimated 3D memory in sim/workspace, keeping the original timeline available.
- [x] Offer the isolated comparison from local Skydive practice without mixing it with live data.
- [x] Test view selection, missed and stale evidence, changed clearance, persistence and isolation. Run workspace, simulation and Skydive checks plus headless desktop and mobile checks.
- [x] Update README.md, sim/workspace/README.md, adapters/skydive/README.md and ledger.md with results and limits.
- [x] Review staged changes, sync and verify the guarded push to main.

## Open questions
- None.
