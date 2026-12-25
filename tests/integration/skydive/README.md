# Skydive Practice end-to-end check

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

The test uses headless Chrome. To use a local Chromium headless shell instead, set `SKYDIVE_HEADLESS_SHELL` to the executable path. No existing Skydive session or browser profile is needed.

The runner launches the site's `--practice` entry point on an OS-assigned loopback port and closes it after the browser run. Only static assets, configuration and the local simulation request are allowed. The browser rejects WebSockets, live reads, pilot requests and outside origins. It also tests two simulated responses, one carrying an invalid motion permission and one delayed until the operator leaves the arm view.

The seven scenarios cover a direct move, detours, a blocked goal and four wrist layouts. For wrist decisions, the test checks the displayed image against the worker reply and the six displayed joint angles against the same observation. It scrubs across a decision boundary and feeds the displayed JPEGs, in order, into a new [Practice surface map](../../../sim/workspace/reconstruction/practice.py) for each layout.

One image cannot establish depth. An occluded marker must still stop the simulated route even when parts of the scene have depth. Surface counts describe relative image evidence. They do not establish physical scale, obstacle clearance or permission to move a device.
