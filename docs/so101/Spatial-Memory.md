# Watching Astra build a map

Open **SO-101 → Live → Digital twin**. Toggle **Surroundings** or adjust **Opacity** to inspect the scene. Drag to orbit and use **Fit view** after zooming. The reference timestamp and camera shift beneath the twin show which wrist view this tab is comparing against. The counter resets after a successful comparison. The [viewer guide](../../adapters/skydive/README.md#live-surroundings) explains the symbols.

The physical portal starts passive comparisons on entry. In addition, every direct and queued Astra goal takes its own paired wrist image and measured pose before a first movement. It processes the checked departure and settled feedback outside the motor control loop. No browser, **Start map** click or special scanning prompt is required. Closing a tab or hiding surroundings leaves Astra's task mapping running. Practice is isolated and cannot load, publish or synchronize a physical map.

## Reading the evidence

- Teal rings show recent matches. Amber diamonds show historical estimates after a pause, a lost feed or restoration. Blank space is unknown. A missing starting view, too little translation or weak texture can leave a scan empty.
- The mapper needs 12–250 mm of nominal camera translation, consistent parallax and at least eight matches in three spatial cells. Old or interrupted pairs need a fresh reference. A point does not expire just because a comparison stopped. The map retains up to 4,096 cells and coarsens the nominal 5 mm grid if full.
- A triangle needs a fourth nearby point supporting the same plane in one pair. Appearance groups are possible objects. Astra uses the current image for tentative names and locations. Color alone cannot identify an object. Saved geometry contains no semantic names or images. The runner rebuilds surface evidence from new pairs.
- The arm model, wrist mount, scale and alignment are provisional. The map is never proof of clearance. The planner gets timestamps, sampled positions, possible groups, surface evidence, disputed observations and explicit unknown space. A changed projected appearance can mean movement or occlusion. Withdrawing a point does not establish free space.
- With insufficient evidence, Astra can choose an additional view from a nominally screened offset. Each view uses one of the existing steps, with a maximum of two extra views for the task. It keeps the jaws fixed, rechecks current feedback, authority and path, then reassesses the next exposure. Observation-only requests stay still. If no useful supported view is available, the model should hold and explain the missing evidence. Slow scan retains its separate single-pan limit. No new motion authorization comes from the map or sync agent.

## What survives

Each Mac uses `~/Library/Application Support/Northstar/Astra`. The working cache and immutable version files are scoped to arm ID, workspace, base frame and calibration fingerprint. By default the stable bench host identifies the workspace. Set the same `NORTHSTAR_WORKSPACE` on both Macs before setup and task launch if using another workspace. Change it after moving the bench or changing a physical mount that the profile cannot detect. Never copy poses into commands. Restoring a map cannot resume a task.

A single saved candidate can appear as unconfirmed history. Matching uses fresh triangulated observations in the same base frame. At least eight stable landmarks, distributed support, half the saved coverage and 70% agreement are required. Near ties remain inconclusive. The first supported map is labelled **learning**. A distinct environment needs repeated changes against every candidate from viewpoints separated by at least 12 mm. Each reliable comparison needs stable anchors, at least 15 comparisons, at least 80% disagreement and geometric change on at least 20%. Inconsistent changes, lighting alone and insufficient overlap cannot create a distinct environment. Confidence summarizes visual agreement or disagreement. It is not a probability of accuracy.

**Clear map** resets the current tab and excludes previous relay observations there. To clear the saved environments for this workspace, stop the runner first. From the Northstar root use

```sh
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.task_scene --clear-saved-map
```

This saves empty versions and clears the local working cache. If sharing is enabled, the clear also propagates to the other Mac on sync. Version history remains. The current bench snapshot lives in memory until replaced by another task or a portal restart. Clear the tab separately. A downloaded **Save for Astra** snapshot is optional advisory input to `--extra PATH` and should remain private.

## Sharing between two Macs

**Northstar is public. Never publish scans here.** Leave sync disabled until both operators approve a separate private GitHub repository for geometry, its readers and its retention policy. Every saved version can reveal the workspace, including versions created before opting in. Review those files first. Only compressed validated XYZ, RGB, timestamps, unverified status, opaque scope and version ancestry travel through that checkout. No camera files, model notes, task data, credentials or databases belong there.

1. Use a dedicated private repository with an initial README and no source, workflows, Git hooks or filters. Use a separate clean checkout outside Northstar on each Mac with the default branch checked out, an ordinary GitHub origin and working noninteractive Git and GitHub CLI access. Keep both checkouts and the Astra Python environment at stable paths.
2. With Astra idle, opt in once per Mac from the Northstar root. Replace the example path with the approved checkout. This verifies privacy, pins the target for that workspace and installs a user LaunchAgent.

```sh
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.task_scene --enable-private /path/to/private-checkout
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.task_scene --sync-status
```

Before the first observation of each physical task the runner fetches compatible versions and reconciles them with locally pending history. When offline it uses local observations. Git does not run during travel. The runner saves locally and wakes the independent login agent after changes. The agent checks again on login and every minute while logged in and awake. It compares version IDs with a durable receipt, fetches and merges before pushing, and skips unchanged history. Connection failures leave pending versions available after reboot. No task needs to run to trigger a retry.

Divergent versions of one environment retain both tips. Automatic recognition pauses for that scope until the conflict is reviewed. A deliberate workspace clear can retire the conflicting tips. Git pushes never force a winner. If sync stays pending, check connectivity, repository privacy, access, branch and the dedicated checkout for local edits. A one-time diagnostic exchange uses `--sync-private /path/to/private-checkout`. Use `--disable-private` to unload the agent and remove its configuration without deleting local history.

## Release boundaries

The [website workflow](../../adapters/skydive/delivery/README.md) delivers only the viewer. For automatic task geometry and late arrival the bench owner must also review and install the matching `adapters/skydive/server.py` and `peer.py` in the pinned portal runtime under the [existing bench handoff](../../adapters/skydive/README.md#release-and-bench-handoff). Preserve local changes and trust settings. This relay does not require a new motor command. Verify `scene_v1` in authenticated Live configuration. The site reads the most recent in-memory snapshot through `/astra/scene`. Older portals retain browser-only comparisons. An unavailable relay does not erase the local map.

The [offline checks](../../ledger.md#live-map-interface) cover synthetic and recorded observations. No physical alignment, remote repository provisioning or live arm operation follows from those tests.
