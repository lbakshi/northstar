# Plan

Let the operator close Terminal after starting a supervised Mac queue and check or stop that session from Finder.

## Scope
- In: An explicit background launch, private local status and stop controls, the shared queue, offline tests, [filming guide](so101/Astra-Filming.md), Skydive instructions and issue warnings.
- Out: Login items, automatic restarts, unattended operation, changing task authorization or completion, deployment and physical tests.

## Action items
- [x] Trace the terminal checks, Mac lock, credential lookup, adaptive polling and active cancellation.
- [ ] Add a detached queue with interactive startup, exclusive ownership and local controls.
- [ ] Allow Stop to wake idle waits and cancel active work through the existing guard, without affecting foreground sessions.
- [ ] Add Finder launchers and document startup, status, faults and safe shutdown.
- [ ] Test Terminal closure, duplicate starts, startup failure, active cancellation and cleanup with synthetic services.
- [ ] Run focused runner tests, simulation discovery and the headless queue fixture.
- [ ] Record evidence and limitations in the [ledger](../ledger.md) and publish to main.

## Open questions
- None.
