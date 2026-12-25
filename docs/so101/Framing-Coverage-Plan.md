# Plan

Help Astra distinguish better and worse partial views of the same subject using image matches, cropped edges and a best view kept within the task.

## Scope
- In: Wrist inspection, comparison of visible subject regions, advice on the next framing direction, private replay and synthetic tests.
- Out: Controller or travel changes, automatic returns to old poses, physical runs, requeueing, deployment and the separate offline CI work.

## Action items
- [x] Review the [framing procedure](Astra-Filming.md#framing-a-camera-view), [practice notes](../SO101-Practice-Playbook.md#fixed-wrist-framing-replay) and [previous check](../../ledger.md#fixed-wrist-physical-check). Reproduce identical edge reports with opposite changes in visibility.
- [ ] Request a bounded outline of the visible subject and reject invalid data. Keep hazard inspection independent.
- [ ] Match distributed subject details with scale and rotation checks. Use a separate module and synthetic tests in this checkout.
- [ ] Measure gain and loss where the frame cuts the subject. Compare with the best supported view in this task. Keep weak comparisons unknown and never use them for clearance.
- [ ] Exercise same-edge regressions, magnification, missing features, cancellation, changed views, reinspection and retreat. Run the framing tests, simulation and Skydive suites and private replay.
- [ ] Update the filming guide, playbook and ledger with evidence and limits. Publish on main and verify the clean launcher checkout.

## Open questions
- None.
