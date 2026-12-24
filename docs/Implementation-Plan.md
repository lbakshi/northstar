# Plan

Give Lakshya a local SO-101 diagnostic that reads all six connected servo IDs in one pass and distinguishes missing replies from reported problems.

## Scope
- In: A supervised Mac diagnostic, one addressed READ per ID, a local report, synthetic tests and a bench handoff.
- Out: Live hardware access during development, commissioning, motion, calibration, training, publishing readings and changes to startup or ordinary observation checks.

## Action items
- [x] Check the Mac handoff, hardware guide, ledger, saved profile, transport and observation tests on main.
- [ ] Add an explicit diagnostic command with fresh operator confirmations and the existing USB port and baud restrictions.
- [ ] Isolate missing, truncated, unexpected and faulted replies. Preserve verified telemetry and distinguish interrupted or unattempted IDs.
- [ ] Present per-joint findings locally without creating a pose, a training record or motion approval.
- [ ] Test transmitted bytes, missing consent, silence, mixed replies, stale data, interruption and report privacy with synthetic serial streams.
- [ ] Run targeted diagnostic tests and `python3.11 -B -m unittest discover -s tests/hardware` offline. Recheck existing stop behavior.
- [ ] Update the hardware guide, Mac handoff and ledger with the command, diagnostic limits and next bench owner.
- [ ] Review the staged changes and whitespace, publish through the ownership guard and verify main.

## Open questions
- None.
