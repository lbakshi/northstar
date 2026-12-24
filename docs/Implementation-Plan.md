# Plan

Give Astra a persistent 3D workspace map and exercise it with moving synthetic views of a tabletop on the Mac.

## Scope
- In: Timestamped observations in explicit frames, object memory, confidence, edge and obstacle checks, grip evidence, local snapshots and an offline replay.
- Out: Device access, motor control, Skydive changes, camera calibration, image detection, physical predictions and changes to the SO-101 practice curriculum.

## Action items
- [x] Check the README, Mac handoff, practice playbook, duck and cutlery evidence, existing observation tests and current work board.
- [ ] Define a simulation observation contract in `interfaces/observations` and an independent map in `coordination/astra`.
- [ ] Retain last-seen geometry through occlusion and restart, surface uncertainty, check swept extents and distinguish supported grip, slip and unknown evidence.
- [ ] Add a deterministic bench scene and local interactive replay in `sim/workspace` using synthetic views and versioned dimensions.
- [ ] Cover frame transforms, stale and invalid data, persistence, hidden handles, obstacles and grip changes in `tests/simulation/test_workspace*.py`.
- [ ] Run the demo headlessly and run `python3.11 -B -m unittest discover -s tests/simulation -p 'test_workspace*.py'` plus the full simulation suite with its pinned dependencies.
- [ ] Document the offline workflow, assumptions and limits in the simulation guide, link it from the README and record evidence and handoff in the ledger.
- [ ] Review staged changes, sync and verify publication on main.

## Open questions
- None.
