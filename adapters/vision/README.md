# Astra’s camera map

This optional Mac process reads images already being published by [Skydive](../skydive/README.md) or a [Whoosh observer](../../docs/Whoosh.md#external-fpv-input). It reconstructs a sparse, local 3D estimate from overlapping views. No manual photo capture, pixel marking, joint positions, motor loads, attitude, supplied depth or object labels enter the map. It never opens a camera, sends commands or writes a live recording.

## Rehearse without a device

From the repository root, create a separate environment for the image dependencies. This leaves the SO-101 training environment unchanged.

```sh
python3.11 -m venv adapters/vision/Saved/venv
adapters/vision/Saved/venv/bin/python -m pip install --only-binary=:all: -r adapters/vision/requirements.txt
adapters/vision/Saved/venv/bin/python -B -m unittest discover -s tests/vision
adapters/vision/Saved/venv/bin/python -B -m adapters.vision --demo adapters/vision/Saved/camera-map.html
```

Open `adapters/vision/Saved/camera-map.html` locally. Only this synthetic demo embeds images. **Next** advances the seven views. Toggle **Matched points** to inspect the image. Drag the cloud to orbit and scroll to zoom.

1. The wrist sees a small holiday scene. A turn in place provides too little parallax.
2. A sideways shift gives the first depth estimates. Another view extends the same map.
3. At step five the plate moves. Orange crosses mark inconsistent features. The observer requests a lower-right check and keeps the stable background.
4. A scout with different lens parameters sees overlapping details. Its translated view provides new evidence for the disputed patch. The final wrist frame uses the same coordinates.

The [renderer](../../sim/workspace/camera_scene.py) supplies JPEGs to the [rehearsal](../../sim/workspace/camera_rehearsal.py). Scene dimensions and camera positions are available to the tests for scoring only. The [older workspace replay](../../sim/workspace/README.md) exercises object reasoning with supplied depth in table millimetres. Its synthetic tracks never enter this camera map.

## Connect an existing local feed

Start the observer independently of the controller. With a local Skydive feed already available, run this command from the root.

```sh
adapters/vision/Saved/venv/bin/python -B -m adapters.vision --skydive
```

Open [the camera map](http://127.0.0.1:8766) on the same Mac. The observer polls only `GET http://127.0.0.1:8765/live` and accepts the JPEG and its original capture time. Missing or stale samples leave the display empty. The server on port 8766 is loopback-only and unauthenticated. Other local processes can read it. Keep it private. Stop the observer with Ctrl+C. Stopping the observer has no effect on the controller.

The default [wrist profile](wrist-v1.json) reproduces the [provisional wrist model](../hardware/so101_wrist_scene.py) at 800 × 600 with a 53.5° nominal horizontal field of view. It assumes zero distortion. Replace it with a measured profile via `--wrist-profile PATH` for the delivered orientation, crop and resolution. Restart the observer after a camera or calibration change.

For the drone, pipe the existing observer’s JSON lines to the same process with `--whoosh-stdin PATH`. This can be used alone or alongside `--skydive`. Supply a separate lens profile following the wrist JSON format with vehicle ID `whoosh-01`, the FPV camera ID, a calibration label, image dimensions, focal lengths and principal point in pixels, and distortion coefficients in the order k1, k2, p1, p2, k3. No measured FPV profile ships here. The adapter accepts `fpv_frame.jpeg_base64` and `fpv_frame.received_unix_ns`. That time is host receipt, not exposure. The observer cannot establish synchronization or remove receiver latency. A second camera can join a map only when its view overlaps enough stable landmarks.

## What the map can tell Astra

[VisualMap](../../coordination/astra/visual_map.py) matches distinctive image features in both directions. It estimates relative pose, rejects weak parallax and dominant planar matches at initialization, and triangulates points in front of both cameras. Subsequent views estimate pose against existing points before adding new ones. The camera model uses a pinhole lens with radial and tangential correction.

- The frame origin is the first accepted reference image. X goes right, Y down, Z forward. One unit is the distance between the first two cameras that established depth. Absolute scale and a transform to the robot base are unknown. Never use these coordinates directly as motion targets.
- The observer keeps up to five recent keyframes and can retain a separate unresolved reference for a changed region. Unrefreshed evidence ages out after 15 seconds or as its references leave the window. Following more than five seconds without registration, the next valid frame starts a new map epoch. A new process starts empty.
- `GET /frame` returns null or the current paired image and map. `pose` maps first-camera coordinates to the current camera using a 3 × 4 matrix. `points` holds XYZ and RGB. `landmark_ids` and `ages_ms` align with those rows. `pixels` contains image u, v and the corresponding point index. Unregistered views supply no pose or current matches. Only the newest pending exposure per camera is queued. Repeated or late samples cannot advance the map. The viewer clears after two seconds without fresh data.
- `action` suggests reuse, reobservation or a targeted recheck. `sector` refers to the displayed image. A large group of inconsistent matches triggers a check. Reacquiring at least six of those features with new depth can settle it. The thresholds are heuristics. A mismatch can also mean bad matching, occlusion or lens error. The reported residual measures image agreement, not physical accuracy.
- Sparse samples do not cover unseen surfaces or establish free space. Blank walls, reflections, repeating textures, blur and large moving objects can defeat matching. This is short-term visual memory for planning observations. It does not recognize objects, build a solid collision model, select an executable arm path or authorize motion.

The [rehearsal record](../../ledger.md#camera-map-rehearsal) covers synthetic inputs. The physical check still needs measured optics, overlapping footage from actual feeds and independent verification of timing, scale and registration.
