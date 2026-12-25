# Watching Astra build a map

Open **SO-101 → Live → Digital twin**. Toggle **Surroundings** or adjust **Opacity** to inspect the scene. Drag to orbit and use **Fit view** after zooming. The reference timestamp and camera shift beneath the twin show which wrist view this tab is comparing against. The counter resets after a successful comparison. The [viewer guide](../../adapters/skydive/README.md#live-surroundings) explains the symbols.

The physical portal starts passive comparisons on entry. In addition, every direct and queued Astra goal takes its own paired wrist image and measured pose before a first movement. It processes the checked departure and settled feedback outside the motor control loop. No browser, **Start map** click or special scanning prompt is required. Closing a tab or hiding surroundings leaves Astra's task mapping running. Practice is isolated and cannot load, publish or synchronize a physical map.

## Reading the evidence

- Teal rings show recent matches. Amber diamonds show historical estimates after a pause, a lost feed or restoration. Blank space is unknown. A missing starting view, too little translation or weak texture can leave a scan empty.
- Sparse mapping needs 12–250 mm of nominal camera translation, consistent parallax and at least eight matches in three spatial cells. Old or interrupted pairs need a fresh reference. A point does not expire just because a comparison stopped. The map retains up to 4,096 cells and coarsens the nominal 5 mm grid if full.
- A sparse patch needs a fourth nearby point supporting the same plane in one pair. Appearance groups are possible objects. Astra uses the current image for tentative names and locations. Color alone cannot identify an object. Saved geometry contains no semantic names or images. The runner rebuilds planning evidence from new pairs.
- The arm model, wrist mount, scale and alignment are provisional. The map is never proof of clearance. The planner gets timestamps, sampled positions, possible groups, surface evidence, disputed observations and explicit unknown space. A changed projected appearance can mean movement or occlusion. Withdrawing a point does not establish free space.
- With insufficient evidence, Astra can choose an additional view from a nominally screened offset. Each view uses one of the existing steps, with a maximum of two extra views for the task. It keeps the jaws fixed, rechecks current feedback, authority and path, then reassesses the next exposure. Observation-only requests stay still. If no useful supported view is available, the model should hold and explain the missing evidence. Slow scan retains its separate single-pan limit. No new motion authorization comes from the map or sync agent.

### Dense display surfaces

Astra compares overlapping, settled 160 × 120 wrist images with the lens model and measured pose of each exposure. It searches inverse depth using local image contrast and checks matches back in the opposite view. Estimates need 6–250 mm of camera translation within 12 seconds and visible parallax. They can appear before the separate 12 mm landmark check. Repeated textures, dark regions, occlusions and small changes in viewpoint can leave gaps or false matches. A single exposure cannot fill the view.

Each colored triangle joins nearby supported samples from one exposure. Depth discontinuities and unsupported pixels break the mesh. New observations replace overlapping estimates and can retire conflicting colors. Unseen faces stay fixed in the nominal arm base frame until displaced by the budget of 8,192 vertices and 14,500 faces. A declining triangle count can mean a replacement. This layer has no role in recognition, motion or clearance checks.

The companion reads a task-scoped preview while Astra holds the library lock. A preview can disappear if the existing landmark check cannot identify the environment. When it can, the version retains a bounded mesh with XYZ in millimetres, RGB, capture time and triangle indices. Version 2 readers also accept point-only version 1. Update other readers before sharing version 2 maps. Encrypted sync carries geometry, never source frames. **Fit scan** inspects a surface and **Show landmarks** overlays the sparse samples.

### How a camera movement is checked

For [camera framing](Astra-Filming.md#framing-a-camera-view), the runner compares up to 32 ordinary target changes or 180 during obstacle recovery and offers up to six different directions or distances per decision. It models the sweep from measured counts to the requested targets. It checks the bench and self-collision separately from distances to every available map point, including earlier points hidden during this task.

The nominal obstacle check samples moving link boxes, jaws and camera housing at intervals of at most 0.4° of summed joint travel. It rejects a point within 13 mm of a sampled box. That screening margin combines the existing 5 mm model margin and 8 mm of extra allowance. It has no measured guarantee for alignment, cables, tracking or stopping distance. Sparse points can rule out a path. Missing points cannot establish free space.

The predicted pixel shift uses a hypothetical point 200 mm ahead of the lens. It helps compare directions. Fresh wrist images determine whether the framing actually improved. This check can run locally when the website relay is unavailable.

For [strand recovery](Astra-Filming.md#backing-away-from-a-loose-strand), the model marks the visible near-jaw segment in the current wrist image. The planner expands the image box by 4% of each image dimension and checks displacement of the modeled jaws, gripper and camera housing against the four corner rays. A sampled approach along any of those rays vetoes the movement. The runner repeats the check using the measured pose at dispatch. The other links remain subject to the whole-arm check above.

These rays describe directions. They do not locate the strand in depth. A pullback needs at least 0.25 mm of nominal withdrawal along those directions. A later angle must differ from the pullback and retain at least 0.05 mm of nominal withdrawal. The next image must show a gap increase of at least five thousandths of the image width after the pullback. These are screening heuristics. The apparent gap can change with perspective, and none of these numbers establishes physical separation.

### Private strand history

The [framing inspector](Astra-Filming.md#reading-a-strand-distance) marks a visible tip on each paired exposure. The tracker compares 21 × 21 grayscale patches at the native 800 × 600 resolution. It rejects ambiguous matches, fits crossing rays from measured poses, requires 12–250 mm of baseline and at least 0.027 radians of parallax, and checks that the point projects back within 2.5 pixels of each sighting. Projected sparse landmarks within six pixels can support or contradict the estimate. A surface displayed in Live never supplies tip depth.

The Mac can retain one historical estimate per arm, workspace, frame and calibration. The private record contains distance-fit data, timestamps, a compact appearance signature, hashes of matching landmarks and optional 256-bit intensity comparisons around those landmarks. No pixels, motor targets or task state go into this record. It stays out of Git and the map exchange. A later task needs the same visible feature and at least eight compatible matching landmarks. A record older than 24 hours cannot supply a hint. Clearing the saved map also removes this record. Practice cannot read it.

Astra searches a small neighborhood around each historical projection. To estimate image drift it excludes the tip region, requires at least six independent matches surrounding the prediction and at least two thirds agreement within 2.5 native pixels. The median shift must be at most ten pixels. The tip still has to match within 2.5 pixels of the adjusted prediction. With insufficient registration support, only the original projection is available. This comparison never changes the camera calibration, fresh triangulation rays, saved points or motion permission. A strand moving independently may invalidate an otherwise plausible scene match.

## What survives

Each Mac uses `~/Library/Application Support/Northstar/Astra`. The working cache and immutable version files are scoped to arm ID, workspace, base frame and calibration fingerprint. By default the stable bench host identifies the workspace. Set the same `NORTHSTAR_WORKSPACE` on both Macs before setup and task launch if using another workspace. Change it after moving the bench or changing a physical mount that the profile cannot detect. Never copy poses into commands. Restoring a map cannot resume a task.

A single saved candidate can appear as unconfirmed history. Matching uses fresh triangulated observations in the same base frame. At least eight stable landmarks, distributed support, half the saved coverage and 70% agreement are required. Near ties remain inconclusive. The first supported map is labelled **learning**. A distinct environment needs repeated changes against every candidate from viewpoints separated by at least 12 mm. Each reliable comparison needs stable anchors, at least 15 comparisons, at least 80% disagreement and geometric change on at least 20%. Inconsistent changes, lighting alone and insufficient overlap cannot create a distinct environment. Confidence summarizes visual agreement or disagreement. It is not a probability of accuracy.

**Clear map** resets the current tab and excludes previous relay observations there. To clear the saved environments for this workspace, stop the runner first. From the Northstar root use

```sh
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.task_scene --clear-saved-map
```

This saves empty versions and clears the local working cache. If sharing is enabled, the clear also propagates to the other Mac on sync. Version history remains. The current bench snapshot lives in memory until replaced by another task or a portal restart. Clear the tab separately. A downloaded **Save for Astra** snapshot is optional advisory input to `--extra PATH` and should remain private.

## Sharing between two Macs

**Local only is the default.** For one repository, use encrypted Northstar sync. A separate private repository remains optional. Choose just one mode. Enabling sharing includes the entire validated version history in this workspace, including versions saved before opt-in. Review it and agree on access and retention with the bench owner first. Never add unencrypted maps, keys, images, recordings, databases or credentials to Northstar.

### One repository with encrypted maps

Use a trusted, reviewed checkout on each Mac, with Astra idle and noninteractive HTTPS Git access to Northstar. From the repository root, install the optional encryption dependency on both Macs.

```sh
sim/so101/Saved/venv/bin/python -m pip install --only-binary=:all: -r adapters/skydive/requirements-maps.txt
```

1. On **one Mac only**, run `sim/so101/Saved/venv/bin/python -B -m adapters.skydive.task_scene --create-map-key`. This creates an owner-only random file at `~/Library/Application Support/Northstar/Astra/astra-maps.key`. It neither starts sync nor prints the key.
2. Transfer that same file privately to the second Mac, for example by AirDrop to the intended recipient. Keep it outside all repositories. Place it at the same path for that user with permissions `600`. Keep a protected backup. Never paste the contents into a chat, issue or command. Do not generate a second key.
3. On **each Mac**, use the following commands when ready to publish encrypted history. This installs the existing background sync agent. No other repository, branch, service or deployment setup is required.

```sh
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.task_scene --enable-encrypted
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.task_scene --sync-status
```

The worker verifies the key against the existing encrypted library and uses [Fernet authenticated encryption](https://cryptography.io/en/latest/fernet/) locally. A separate random naming key conceals the workspace and version identifiers. Only encrypted files under `databases/so101-maps/v1/` enter a new commit on Northstar main. An isolated Git cache keeps source edits out of that commit. The current Skydive release workflows exclude these paths. A competing push leaves the updates pending until the next reconciliation. A missing key, key mismatch or failed authentication prevents exchange. There is no unencrypted fallback.

**What remains public** includes encrypted file sizes, update times, approximate activity, paths and Git history. Anyone with the key can read prior versions and produce valid new ones. Loss of both copies and the backup makes the encrypted history unrecoverable. Disabling sync or clearing active geometry cannot revoke copies or erase Git history. If the key may have leaked, disable sync on both Macs and treat past uploads as exposed. Do not simply replace the key file while sync is active.

### Optional private repository

1. Use a dedicated private repository with an initial README and no source, workflows, Git hooks or filters. Use a separate clean checkout outside Northstar on each Mac with the default branch checked out, an ordinary GitHub origin and working noninteractive Git and GitHub CLI access. Keep both checkouts and the Astra Python environment at stable paths.
2. With Astra idle, opt in once per Mac from the Northstar root. Replace the example path with the approved checkout. This verifies privacy, pins the target for that workspace and installs a user LaunchAgent.

```sh
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.task_scene --enable-private /path/to/private-checkout
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.task_scene --sync-status
```

### Both modes

Before the first observation of each physical task the runner fetches compatible versions and reconciles them with locally pending history. When offline it uses local observations. Git does not run during travel. The runner saves locally and wakes the independent login agent after changes. The agent checks again on login and every minute while logged in and awake. It compares version IDs with a durable receipt, fetches and merges before pushing, and skips unchanged history. Connection failures leave pending versions available after reboot. No task needs to run to trigger a retry.

Divergent versions of one environment retain both tips. Automatic recognition pauses for that scope until the conflict is reviewed. A deliberate workspace clear can retire the conflicting tips. Git pushes never force a winner. If sync stays pending, check connectivity, Git access and the selected mode. For a private checkout only, check branch, privacy and local edits and use `--sync-private /path/to/private-checkout` for a diagnostic exchange. Use `sim/so101/Saved/venv/bin/python -B -m adapters.skydive.task_scene --disable-sync` on each Mac to unload its agent and remove the configuration. This keeps the local key and history.

## Release boundaries

The [website workflow](../../adapters/skydive/delivery/README.md) delivers only the viewer. The optional [Firefox companion](../../adapters/skydive/README.md#restore-a-saved-scan-in-firefox) restores the latest compatible saved history when Live opens or reloads and watches local changes while linked. Open the site through the private launcher on the Mac holding the map and leave its tab open. Opening the site directly still supports browser comparisons.

For the separate task relay the bench owner must review and install the matching `adapters/skydive/server.py` and `peer.py` in the pinned portal runtime under the [existing bench handoff](../../adapters/skydive/README.md#release-and-bench-handoff). Preserve local changes and trust settings. This relay does not require a new motor command. Verify `scene_v1` in authenticated Live configuration. When advertised, the site reads the most recent in-memory snapshot through `/astra/scene` and can still display the companion mesh. An unavailable relay does not erase the local map.

The [offline checks](../../ledger.md#live-map-interface) cover synthetic and recorded observations. No physical alignment, remote repository provisioning or live arm operation follows from those tests.
