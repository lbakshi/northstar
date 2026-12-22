# Plan

Rehearse one unloaded SO-101 joint at a time with encoder feedback, independent stopping and separate MuJoCo scoring before considering any physical trial.

## Scope
- In: Isolated branch from completed robustness study `466469f66bf839b09abe6ad8db9843ca51994f17`, headless supervisor, interactive JSON, synthetic cases, tests, guide and ledger.
- Out: Devices, cameras, live modes, calibration or upstream changes, physical actuation, practice edits, training and reserved cases.

## Action items
- [x] Verify the study, tests, twin guide, bench lessons and work board. Follow the [shared README standards](https://github.com/lbakshi/northstar/blob/857ff3fd791c40ad5efe94714f1f3b460ea892cb/docs/Implementation-Plan.md).
- [x] Claim the rehearsal in the ledger, prepare the isolated environment and keep traces under ignored Saved/.
- [x] Build an independent monotonic supervisor and test locked startup, fresh authorization, bounded one-joint steps, refusal, latching and recovery.
- [x] Connect a private powered twin with delayed count feedback and a scorer checking contacts, ranges and numerical validity every 2 ms.
- [x] Exercise the same policy over a nonblocking JSON session and scripted replay, including a stalled client, feedback interruptions and power loss.
- [x] Score both wrist directions and paired shoulder and elbow reversals with baseline, backlash, flex, timing and combined conditions. Separate measured completion from link accuracy.
- [x] Preserve transient startup faults, refuse requests during idle drift and test recovery before rerunning the frozen comparison.
- [x] Run targeted safety tests, full unittest discovery under tests/simulation, the practice demo, background Canopy regressions and a separate verified Astra 6.3 session if available.
- [x] Publish commands, transcript, model and scripted outcomes, limitations and bench blockers in sim/so101/safety/README.md and ledger.md. Link the guide from README.md.
- [x] Integrate the newer shared documentation and verify that the rehearsal and nine practice motions reproduce on main’s unchanged simulator inputs. Leave the separate evaluation alone.
- [x] Verify unchanged practice inputs, profile and upstream files, review staged changes, check whitespace, push and confirm the upstream revision.

Frozen comparisons before scoring

- All six measured joints must stay within 0.25° and 1°/s for 200 ms. Score all true link errors and speeds separately over the same window, with at most 0.25° unintended motion on any other link over a leg. Any contact, range breach or numerical warning fails the plant check.
- Compare stops for 1.5 s from interruption, including after contact. Require at most 5° excursion and 1°/s over the last 200 ms, no contact, range violation or numerical warning.
- Require zero unauthorized starts and automatic restarts. Stop immediately on request, latch faults on the first invalid packet, expire feedback after 30 ms and client silence during a move after 250 ms, within one 2 ms tick. Detect plausible frozen feedback via tracking error above 0.5° or a 2 s move deadline. Report hidden failures separately.

## Open questions
- None.
