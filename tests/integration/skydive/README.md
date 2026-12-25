# Skydive Practice end-to-end check

To check the website handoff, start [local Practice](../../../adapters/skydive/README.md#practice-with-the-digital-twin) on port 8767 and run `npm run test:practice` in `adapters/skydive`. The test serves a synthetic HTTPS peer, switches from simulated Live to Practice, opens the real loopback simulator in a new tab and runs the seven scenes. `npm run test:modes` covers an unavailable simulator and checks that the original page stays in Practice. Neither test needs a public login. The independent check below uses its own port.

From the repository root, set up the [simulator](../../../sim/so101/README.md) and the separate [camera environment](../../../adapters/vision/README.md). The two environments use different NumPy versions. Install the [portal dependencies](../../../adapters/skydive/README.md#practice-with-the-digital-twin) once. For example, on a Mac with Python 3.11, Node and Chrome installed, run

```sh
./sim/so101/practice setup
python3.11 -m venv adapters/vision/Saved/venv
adapters/vision/Saved/venv/bin/python -m pip install --only-binary=:all: -r adapters/vision/requirements.txt
npm ci --prefix adapters/skydive
```

Run the check from the same directory.

```sh
adapters/vision/Saved/venv/bin/python -B tests/integration/skydive/run.py
```

The test uses headless Chrome. To use a local Chromium headless shell instead, set `SKYDIVE_HEADLESS_SHELL` to the executable path. No existing Skydive session or browser profile is needed. Set `SKYDIVE_PRACTICE_SHOTS=1` to save the detour and occlusion screens and the separate simulated recovery JPEG in the ignored `adapters/skydive/Saved/integration/` directory.

The runner launches the site's `--practice` entry point on an OS-assigned loopback port and closes it after the browser run. Only static assets, configuration and the local simulation request are allowed. The browser rejects WebSockets, live reads, pilot requests and outside origins. The test injects three faults. A map from the wrong time and a proposal from another camera must disappear. An invalid motion permission must invalidate the preview. A reply arriving after the operator leaves the arm view must stay discarded.

The seven scenarios cover a direct move, detours, a blocked goal and four wrist layouts. Each wrist run has three checks.

1. [Browser playback](browser.mjs) checks the displayed decision JPEG, measured angles, relative map time and patch count, proposed angles and stop state. Scrub both ways across a decision boundary, then reset.
2. [Reconstruction](run.py) feeds those exact JPEGs in order into a fresh [Practice surface map](../../../sim/workspace/reconstruction/practice.py). Each complete snapshot must match the portal response, including its patch bytes. Both two-image fixtures must recover depth.
3. [Viewpoint verification](check_views.py) recomputes each [proposal](../../../docs/so101/Wrist-Viewpoints.md) with the same inputs, then checks each proposed path in a separate MuJoCo instance. The simulated observation after occlusion must recover the marker within the fixture tolerance. The interrupted route stays stopped.

One image cannot establish depth. An occluded marker must still stop the simulated route even when parts of the scene have depth. Surface counts describe relative image evidence. They do not establish physical scale, obstacle clearance or permission to move a device.

## Test autonomous tree framing

After the setup above, use the [signed-in rehearsal environment](../../../docs/so101/Astra-Filming.md#rehearse-from-joshuas-mac) and run

```sh
adapters/vision/Saved/venv/bin/python -B tests/integration/skydive/run.py --tree
```

The optional flag sends **synthetic images** to the signed-in model and uses its quota. The default seven-scene check stays offline. Neither path calls a physical controller or reads issues.

[The tree check](check_tree.py) starts a fresh simulated arm with a fixed camera, no previous decisions and a six-move limit. Astra inspects each new image and chooses among simulated paths. A pass needs the model to finish, full unoccluded coverage from the 77% starting crop, a fixed jaw target and at least eight fresh stereo matches. At least 80% of the final pair’s points must be within 10 mm of the printed plane. A stop fails the check without replaying a move.

The continuous simulation checks the trajectory. The browser separately enters each chosen target in Practice **Direct**, which always starts from its own default pose. Each displayed endpoint must match its simulation report and agree with the continuous rehearsal within 0.25° per joint. The tree is a rehearsal fixture outside the browser’s seven built-in scenes. See [evidence and limits](../../../docs/SO101-Practice-Playbook.md#fixed-wrist-framing-replay).
