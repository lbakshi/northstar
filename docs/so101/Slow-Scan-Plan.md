# Plan

Let an operator collect wrist-camera views with a bounded, speed-limited base turn while watching the Live map.

## Scope

- In: Pi controller, Skydive bridge and Live consent, paired feedback, simulated checks and bench handoff.
- Out: physical commands during development, grasping, automatic sweeps, deployment policy and changes to normal teleoperation.

## Action items

- [ ] Verify STS speed units, drive settings and available feedback before choosing limits.
- [ ] Require an explicit, fresh pan-only request through the bridge and controller. Reject concurrent controls.
- [ ] Limit the servo command, check readback and measured progress, and preserve Stop and fault handling.
- [ ] Gate the Live control on reported support and keep the map useful during slow travel.
- [ ] Test malformed requests, missing support, timing, faults and cancellation with synthetic evidence.
- [ ] Rehearse the integrated browser and simulated controller. Check ordinary control and Practice isolation.
- [ ] Document release, bench installation, rollback and remaining physical checks. Record the evidence in the ledger.

## Open questions

- The actual speed, braking distance, calibration and usable parallax require separate bench verification.
