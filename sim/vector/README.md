# Astra pilots Vector in simulation

Run `python3 -B -m sim.vector` from the repository root. Give Astra the goal
“Face the marker and stop 100 mm away.” Keep the process open. Pass each
JSON observation to the model and write one JSON decision back on stdin.
The caller supplies the model. No credentials, SDK or robot are required.

Copy the current vehicle and observation IDs into each motion request.

```json
{"vehicle_id":"vector-sim-01","observation_id":"replace-me","turn_deg":25}
```

Use positive degrees for left and negative for right (up to 30°).
Replace turn_deg with drive_mm for forward or reverse (up to 50 mm).
Send `{"stop":true}` to end the session. EOF exits. Each response replaces
the previous observation, even on rejection. IDs prevent replay across
steps but impose no wall-clock expiry. Stop is processed between steps.

Marker bearing is relative to the nose, positive left. A null marker is
outside the field of view. Range is from the simulated body origin.
The [profile](../embodiments/vector-v1.json) uses invented limits, field
of view and motion errors to exercise feedback. This point model has no
camera pixels, collisions, cliffs or physical safety guarantees.

## Hardware handoff

The [Vector SDK](https://vector.ikkez.de/generated/anki_vector.behavior.html)
offers relative turn_in_place and drive_straight. First verify pairing,
camera frames, pose validity and status on the specific robot without
requesting movement. Replace synthetic marker data with actual observations.
Before live piloting, implement command expiry, fault and cliff checks,
independent stop and control-loss handling. Require operator approval
for physical actuation. No hardware path is enabled here.
