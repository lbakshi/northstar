# Plan

Build an offline upright SO-101 twin from the saved encoder profile and use it to compare uncertainty, movement strategies and stopping behavior in MuJoCo.

## Scope
- In: A versioned profile with explicit alignment assumptions, an offline sweep audit, repeatable simulations, regression tests and a results handoff on `codex/so101-practice`.
- Out: Physical I/O, live calibration, camera input, training cases, evaluator code, aircraft changes and edits to the shared practice interface or upstream model.

## Action items
- [x] Inspect the README, ledger, local calibration archive, historical simulation assumptions, upright model and current simulation tests.
- [x] Claim the simulation work on the practice branch and preserve the training baseline at `2f155ec`.
- [x] Add a separate twin with calibrated count conversion, observed limits, model limits, tool position and a read-only audit of the original manual sweep.
- [x] Run thousands of seeded comparisons isolating encoder quantization, zero error, noise, reversal play and gravity. Separate measured facts from assumed perturbations.
- [x] Compare direct and optimized simulated wrist paths for drift, joint travel, torque, time, contacts and clearance while preserving endpoints.
- [x] Compare torque loss, sustained control and delayed power loss for both historical pre-stop scenarios. Record time to table contact, displacement and stop criteria.
- [x] Test mapping, edge cases, trajectory metrics, uncertainty and stops with `sim/so101/Saved/venv/bin/python -m unittest discover -s tests/simulation -v`. Run the existing demo and standalone Canopy and coupled X6 checks with three scouts.
- [x] Document the interface and evidence in `sim/so101/twin/README.md`, link it from the project README, and record findings, limitations and next owner in `ledger.md`.
- [x] Review staged changes, check whitespace, verify unchanged training inputs and confirm the pushed revision.

## Open questions
- None.
