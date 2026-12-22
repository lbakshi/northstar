# Plan

Give Astra repeatable, camera-free SO-101 articulation practice using the upright MuJoCo model and measured simulation feedback.

## Scope
- In: An isolated local runtime, a headless command loop for six joints, pose exercises, tests and operator guidance.
- Out: Physical device access, servo calibration, camera inputs, gripping objects, flight changes and model training.

## Action items
- [x] Review the shared ledger, README, existing Canopy checks and the upright model in `sim/skyarm/upstream/arm.xml`.
- [x] Claim the work in `ledger.md` and provision MuJoCo 3.4.0 under ignored `sim/so101/Saved/`.
- [x] Add a simulation-only practice session with named joint targets, relative steps, synchronized movement, observation and reset.
- [x] Report measured angles, tracking error, tool pose, simulation time and model identity. Reject invalid commands before changing state.
- [ ] Exercise individual joints and coordinated poses, including a return to the starting pose. Provide a repeatable demonstration and a local playback of a verified run.
- [ ] Test the session, limits, invalid input recovery and demo with `python -m unittest discover -s tests/simulation` in the isolated environment. Run the standalone Canopy checks including the X6 and three scouts.
- [ ] Document setup, the command format, units, model limits and example results in `sim/so101/README.md`, the root README and the ledger.
- [ ] Check the staged diff and confirm the saved revision and working tree.

## Open questions
- None.
