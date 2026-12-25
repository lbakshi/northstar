# Skydive Practice end-to-end check

## Before a website release

The [Skydive website workflow](../../../.github/workflows/skydive.yml) runs **Skydive Practice end-to-end** alongside the pilot and delivery checks. Both jobs must pass on the same revision before production review. The Practice job runs the mock mode transitions first, then all seven scenes. A failed setup, timeout, assertion or missing camera worker blocks approval. Inspect the failed step in GitHub Actions and reproduce it locally below.

Relevant pull requests run the checks without requesting deployment. On `main`, changing the website workflow, `index.html` or `app.js` triggers the release checks. A manual website run also requires both jobs. A test-only push does not publish anything. See the [delivery guide](../../../adapters/skydive/delivery/README.md) for the owner's separate workflow review.

## Run locally

From the repository root, set up the [simulator](../../../sim/so101/README.md) and the separate [camera environment](../../../adapters/vision/README.md). The two environments use different NumPy versions. Install the [portal dependencies](../../../adapters/skydive/README.md#practice-with-the-digital-twin) once. For example, on a Mac with Python 3.11, Node and Chrome installed, run

```sh
./sim/so101/practice setup
python3.11 -m venv adapters/vision/Saved/venv
adapters/vision/Saved/venv/bin/python -m pip install --only-binary=:all: -r adapters/vision/requirements.txt
npm ci --prefix adapters/skydive
```

Run both checks from the same directory.

```sh
npm --prefix adapters/skydive run test:modes
adapters/vision/Saved/venv/bin/python -B tests/integration/skydive/run.py
```

The test uses headless Chrome. To use a local Chromium headless shell instead, set `SKYDIVE_HEADLESS_SHELL` to the executable path. No existing Skydive session or browser profile is needed. Set `SKYDIVE_PRACTICE_SHOTS=1` to save the detour and occlusion screens and the separate simulated recovery JPEG in the ignored `adapters/skydive/Saved/integration/` directory.

The runner launches the site's `--practice` entry point on an OS-assigned loopback port and closes it after the browser run. Only static assets, configuration and the local simulation request are allowed. The browser rejects WebSockets, live reads, pilot requests and outside origins. The test injects three faults. A map from the wrong time and a proposal from another camera must disappear. An invalid motion permission must invalidate the preview. A reply arriving after the operator leaves the arm view must stay discarded.

The seven scenarios cover a direct move, detours, a blocked goal and four wrist layouts. Each wrist run has three checks.

1. [Browser playback](browser.mjs) checks the displayed decision JPEG, measured angles, relative map time and patch count, proposed angles and stop state. Scrub both ways across a decision boundary, then reset.
2. [Reconstruction](run.py) feeds those exact JPEGs in order into a fresh [Practice surface map](../../../sim/workspace/reconstruction/practice.py). Each complete snapshot must match the portal response, including its patch bytes. Both two-image fixtures must recover depth.
3. [Viewpoint verification](check_views.py) recomputes each [proposal](../../../docs/so101/Wrist-Viewpoints.md) with the same inputs, then checks each proposed path in a separate MuJoCo instance. The simulated observation after occlusion must recover the marker within the fixture tolerance. The interrupted route stays stopped.

One image cannot establish depth. An occluded marker must still stop the simulated route even when parts of the scene have depth. Surface counts describe relative image evidence. They do not establish physical scale, obstacle clearance or permission to move a device.
