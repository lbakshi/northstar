# Plan

Build a read-only local 3D view from overlapping camera images so Astra can compare visual evidence with its estimate when teleoperation is available.

## Scope
- In: Calibrated JPEG inputs, visual pose estimation, sparse relative geometry, synchronized viewer, Skydive and Whoosh adapters and a synthetic image rehearsal.
- Out: Hardware access, motion, servo or attitude inputs, assumed metric scale, public streaming and changes to the existing simulation or pilot.

## Action items
- [x] Inspect the workspace replay, wrist scene, Skydive feed, Whoosh FPV format and bench evidence.
- [x] Define camera identities, intrinsics, clocks and an image-only boundary.
- [x] Estimate pose from feature matches, triangulate and reject weak geometry. Preserve a consistent relative frame across subsequent views.
- [x] Retain recent landmarks, flag inconsistent observations and suggest targeted views for planning without inferring free space.
- [x] Add a private loopback observer with explicit stale handling and an image and map comparison.
- [x] Rehearse with rendered JPEGs and test parallax, bad input, scale, multi-camera registration and untrusted telemetry.
- [x] Check the isolated browser, local connection, existing workspace and Skydive tests. Update guides and ledger with limits and next steps.
- [x] Review, sync and confirm the guarded main push.

## Open questions
- None.
