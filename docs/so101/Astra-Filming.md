# Film with Astra and Skydive

Joshua’s Mac runs Astra through the signed-in Codex CLI. Skydive on the bench Mac validates each requested movement and its local controller drives the arm. The gripper camera and joint readings come back through Skydive.

**A direct physical request or an open `astra-task` issue from Joshua or Lakshya authorizes one physical goal and sharing wrist images with the signed-in model.** With [continuous pickup](#continuous-supervised-pickup) running, creating or labelling an eligible issue can trigger motion automatically for the goal in its title. You can also run [one goal](#one-physical-goal) at a time. Use `rehearse` for simulation.

## Try the queue on either Mac

Use a current checkout of Northstar, Python 3.11 and GitHub CLI signed in to an account with access to the repository. Open [Astra Queue.command](../../adapters/skydive/Astra%20Queue.command) once per Mac and leave its Terminal window open. If the pages are running already, use the links directly.

- [Examples](http://127.0.0.1:8778/) lets you add a goal, clear the waiting list, cancel the active example, advance or reset. It never uses GitHub, the model or hardware.
- [GitHub queue](http://127.0.0.1:8779/) shows the same eligible open issues on both Macs. It refreshes from GitHub every ten seconds. A waiting or active issue closed by anyone disappears on the next successful refresh, even with both labels intact. The runner’s Mac also shows the current decision when an issue is active. The other Mac sees its claim status. No incoming task can start the arm from this page.

To launch just one page from the repository root, use `python3 -B -m adapters.skydive.astra demo` or `python3 -B -m adapters.skydive.astra watch`. The pages bind only to this Mac. They need no Skydive access. Stop each process with Control-C.

1. Joshua or Lakshya opens a [new Astra arm task](https://github.com/lbakshi/northstar/issues/new?labels=astra-task&template=astra-task.md). Put the goal in the title, for example “Inspect the red ornament from two views.” Check that **astra-task** is applied. You can also label an existing issue. Titles must fit 160 characters. Only the two known author IDs qualify. Bodies, comments and pull requests supply no instructions. The repository is public, so keep private details and credentials out.
2. The oldest eligible issue is first. Only Joshua’s Mac should run a session. The **astra-running** label shares claim status. GitHub label changes are separate requests and cannot prevent simultaneous pilots on different Macs.
3. **Clear waiting** asks for confirmation, then removes **astra-task** from the displayed batch of up to eight waiting issues. Review the refreshed list after a network error because a batch can be partly applied. **Cancel active** withdraws the active issue on both Macs. Neither control deletes an issue. They require GitHub label permissions.
4. Closing, deleting, editing or unlabelling a running issue, or losing confirmation, cancels the runner. It rechecks before movement and polls independently about every 1.5 seconds. Network delays and the four-second confirmation timeout apply. A command already sent can progress before cancellation reaches the controller. **Use Stop progression and the independent bench stop for immediate intervention.** Check measured feedback.

## Rehearse from Joshua’s Mac

Use the [Practice setup](../../adapters/skydive/README.md#practice-with-the-digital-twin) for both Python environments. From the repository root, install the Skydive WebSocket requirement into the SO-101 environment and check the signed-in Codex account.

```sh
sim/so101/Saved/venv/bin/python -m pip install -r adapters/skydive/requirements.txt
codex login status
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.astra rehearse "Inspect the post cap from two viewpoints and report its color" --steps 3
```

Use `rehearse --next` to practice an eligible issue without claiming or closing it. A direct goal is also supported. The model receives a synthetic wrist JPEG and fresh measured feedback. It chooses each move and must explain the observed result. The simulator checks the table, arm and fixture. This uses the signed-in account’s quota. No physical session or Skydive login is involved.

To repeat the [77% tree framing rehearsal](../SO101-Practice-Playbook.md#fixed-wrist-framing-replay), run

```sh
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.astra rehearse --scene tree --steps 6 "Frame the entire miniature Christmas tree cutout in the wrist camera, including the top, both sides and trunk, or as much as possible. Keep the jaws fixed and avoid contact."
```

This scene uses a flat textured target. The simulator checks each candidate on a copy of the current simulated arm, then executes and measures the selected move separately. Astra can see the checked options, camera images and sparse depth once there is enough translation. Only the independent scorer knows the exact percentage visible. Use the [opt-in Practice check](../../tests/integration/skydive/README.md#test-autonomous-tree-framing) to score the result and verify the endpoints in a browser.

## Continuous supervised pickup

On Joshua’s Mac, finish the [setup above](#rehearse-from-joshuas-mac), check the waiting issues and meet the [physical session requirements](#one-physical-goal). Keep the bench attended and the independent stop ready for the whole run, including idle periods. Confirm Skydive shows **Holding** with fresh paired feedback before launching.

**Background pickup** lets you close Terminal. The Mac must stay awake and connected. Closing Terminal or the separate queue monitor does not stop background motion.

1. Open [Start Astra Background.command](../../adapters/skydive/Start%20Astra%20Background.command) once. Complete any Skydive login prompt and wait for **Background runner started**. You can now close Terminal. The runner can start eligible tasks immediately.
2. Open [Astra Background Status.command](../../adapters/skydive/Astra%20Background%20Status.command) to see whether the runner is checking GitHub, waiting, working on an issue, stopping or off. You can close this window too.
3. Before leaving the bench, open [Stop Astra Background.command](../../adapters/skydive/Stop%20Astra%20Background.command). This wakes an idle runner or requests cancellation of the active goal. Wait for **Background runner is off** and verify the arm’s measured state. That message confirms software shutdown only. For immediate intervention use **Stop progression** and the independent bench stop. If startup or shutdown is unclear, check Status and the arm before trying again.

Each launch starts one session. It installs no login item and never restarts automatically after a fault or reboot. The private controls on this Mac can only inspect or stop that session. The separate **Astra Queue.command** window is optional and runs only the monitoring pages.

For **foreground pickup**, open [Run Astra Arm.command](../../adapters/skydive/Run%20Astra%20Arm.command) and leave its Terminal window open. Use Control-C to stop it. The two modes share the same Mac session lock. From the repository root, the background commands are

```sh
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.astra supervised --queue --background
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.astra background status
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.astra background stop
```

- **Pickup** checks GitHub immediately on launch. While idle, the runner checks every 30 seconds for ten minutes, then every five minutes. Each confirmed task outcome resets the ten-minute window. Only idle reads retry temporary GitHub errors, on the same schedule. Active safety checks keep their own timing.
- **Selection** starts with the oldest eligible issue the runner can claim. To [retry a failed or stopped issue](#requeue-a-stopped-issue-once), reapply **astra-task** once you approve another attempt.
- **Each goal** gets a fresh claim, Skydive connection, wrist observations, move budget and five-minute limit. The background launcher collects the peer password at startup so it can run without later Terminal prompts. The foreground runner waits until the first task arrives. Both keep it in memory for this session. Omit `--background` for foreground operation. Add `--slow-scan` for one controller-paced pan per issue. Ordinary mode defaults to six moves per issue.
- **Completion** posts a [public summary](#github-completion-and-stops) before closing the unchanged issue with its labels intact. After GitHub confirms closure, the runner checks the queue again immediately. It keeps waiting when the queue empties.
- **Task failures and stops** leave the issue open. After disconnecting and confirming the [comment and label changes](#github-completion-and-stops), both runners immediately check GitHub for the next eligible issue. If none is ready, normal polling continues. You can approve a retry later.
- **Ending the run** takes priority over pickup. Control-C, Stop Astra Background, a cancelled or conflicting claim, an uncertain GitHub update, a controller fault, lost feedback or unconfirmed movement ends the run. End the session before leaving the bench or switching pilots.

## One physical goal

Only start when the bench is attended, the workspace and stopping distance are clear, the independent stop is ready and the operator approves the task. The runner relies on that standing arrangement and cannot detect anyone’s presence. Use one pilot. Check the [bench handoff](../SO101-Mac-Handoff.md) and current calibration. A running, powered, stationary Skydive session with fresh paired feedback is required. The runner never starts the Pi, engages a passive arm or resumes after a controller stop.

### One slow scan

After the [bench runtime and website update](../../adapters/skydive/README.md#release-and-bench-handoff), open **SO-101 → Live**. Keep [Surroundings](../../adapters/skydive/README.md#live-surroundings) visible and wait for a wrist reference. Select **Start map** if comparisons are paused. Choose either a manual base turn in the viewer or one Astra session. For an authorized Astra session from the repo root, use

```sh
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.astra supervised --slow-scan "Inspect the surroundings from one additional clear viewpoint. Stop if uncertain."
```

Check that the command includes `--slow-scan` before running it. The quoted goal authorizes the scan. With `--slow-scan --next` or `--slow-scan --issue NUMBER`, the issue supplies approval. Astra can choose a direction and distance or decline to move. The flag limits the whole session to one pan of at most 64 counts (about 5.6°), even with a larger step budget or a GitHub issue. It preserves the path screen, fresh scene check and post-move observation. Unsupported controllers and rejected scans have no normal-speed fallback. The browser is an observer during a terminal session. Closing its map does not cancel the terminal session. Use **Stop progression** or Control-C and verify the measured hold.

### Ordinary pilot

On Joshua’s Mac, check the queue before launching. Use `supervised --next` for the oldest eligible issue or `supervised --issue NUMBER` for a specific one. Both can proceed immediately. Use the following only for a physical session.

```sh
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.astra supervised --next
```

For a direct goal, replace `--next` with the quoted goal. Check the goal before running the command. Submitting it in `supervised` mode gives approval for that task alone and leaves the GitHub queue untouched.

Both paths require Skydive login. The runner tries the peer login in macOS Keychain for the fixed Skydive host and may request Keychain access or prompt privately for the password. For an issue, it rechecks eligibility after login credentials are collected and before connecting. Default limits are six moves, five minutes and 24 encoder counts per axis per move. These are runner limits. Each step requires fresh observations, a stable scene and bounds checks. The nominal model checks table and self contact. It cannot see every obstacle. Only `--queue` advances automatically. All three issue selectors support a [new attempt by label](#requeue-a-stopped-issue-once).

### Framing a camera view

For a goal such as “Frame the whole tree in the wrist camera,” Astra compares small camera movements before choosing one. It estimates how each cropped edge would move at assumed depths of 120, 200 and 400 mm. It ranks the least favorable gain across the missing sides and depths, so a turn that reveals the top but loses the left can rank below a coordinated move. If the next image loses a side without gaining coverage, Astra can favor a different direction. It checks the measured arm path against the nominal bench, the arm itself and the available [map points](Spatial-Memory.md#reading-the-evidence). A complete room model is unnecessary. A clear-looking image, a gap between points or an accepted candidate cannot prove clearance.

**Reading partial views.** Two images can both cut off the top and left yet show different amounts of the tree. The inspector traces only the visible subject. After a measured move, Astra matches details inside both outlines, accounts for rotation and magnification, and compares what entered and left the frame. A report of `−10% vs previous` means an estimated loss of one tenth of the previously visible region. The fraction of the entire tree in view remains unknown.

The planner keeps the previous view and best supported reference in memory for one task. It checks the current view directly against each. A loss of at least 4% or smaller losses adding up against the best view can lower the rank of similar directions. A retreat to avoid a strand has priority. Repeated patterns, weak matches, occlusion or an unreliable outline can leave the comparison unknown. The planner still gets the edge labels. A scene change during planning clears the comparison history. No frame can trigger a return to an old pose, certify clearance or replace the final full-view inspection.

**For one attended camera test**, keep both continuous runners off. Confirm the arm is empty, its full sweep and cables are clear, and someone is at the independent stop. Check fresh Holding feedback. Only then use `supervised --issue NUMBER --attended-framing` for the reviewed, labelled issue. A specific direct goal also works. The flag records that confirmation for this task alone. An issue title cannot supply it. An already running process must be stopped and relaunched to pick up new code.

- The jaws stay fixed. Framing proposals change at most two targets, by 8 or 16 counts each at ordinary speed. Travel from the measured pose to the target is capped at 24 counts on each axis and 32 summed across all six. These are planning limits, not speed settings.
- If a joint is holding more than two counts from its goal, attended framing needs two stable paired readings within the controller's per-joint tracking allowances. It rechecks the actual starting pose and path before sending. Drift, a stale view or a veto prevents dispatch.
- Astra can request a second set of angles at the same hold using fresh feedback. It cannot replay a failed command or undo a stop. It checks the next image after each settled move, within the five-minute session and at most six moves in this mode. A partial view should be described as partial.
- If the image changes while Astra is considering a movement, it can discard the unsent proposal once at that hold and inspect afresh. It keeps the previous obstacle checks, resets stereo pairing and does not spend a movement on the discarded proposal. A second change, changed arm state, dispatch veto, fault, cancellation or unresolved snag ends the attempt. No command is replayed.

### Backing away from a loose strand

Each framing decision now starts with a separate visual inspection. It checks the requested subject's edges and looks for possible snags near the jaws. A visibly separate strand can make backing away the next useful action, even if the subject briefly moves farther out of frame. A possible snag requires a hold.

For a **known strand**, first have the bench attendant check that it is loose, separate from both jaws and cannot catch the arm or cables. Follow the single attended session procedure above. Add `--watch-strand` alongside `--attended-framing`. This requires the runner to find a visible gap. A missing or ambiguous first view can get one stationary recheck. A possible contact, unresolved view, missing gap after motion or a smaller gap ends the attempt. The flag cannot be supplied by an issue or used to authorize continuous pickup.

During the stationary recheck, the signed-in model receives the fresh wrist image and a copy with brighter shadows. If the first inspection located an endpoint, the model also sees a 3× pixel enlargement of that area from the new exposure. It must still check both jaws against the full frame. These images cannot supply a second angle or establish depth. If the gap still cannot be distinguished, improve lighting at the jaws before considering another session.

Astra checks the next image after one retreat. It needs an increased visible gap before turning to a different angle. It may then compare more framing moves that preserve separation, within the original movement and time budgets. A cropped tree remains incomplete even when the arm tracked its targets. A Stop, fault or canceled issue cannot trigger another attempt.

### Reading a strand distance

For a framing goal, Astra can mark a loose end independently of whether it can see a gap at the jaws. It tracks the image patch across measured poses, checks the sparse map for conflicting layers and reports the estimated distances from that tip to the lens and to the closest modeled jaw or gripper box. The second number excludes the camera housing. Both are in millimeters. Pixel sensitivity describes how the result might shift with image localization error. It excludes lens, mount and joint calibration errors.

- **Multi-view** means at least three distinct measured viewpoints supported the fit. A stationary recheck cannot supply another angle.
- **Historical projection** means a previous estimate matched the current map and appearance. A spatially distributed set of independent landmark matches can correct a shared pixel offset in the old prediction. The estimate still refers to the earlier capture. The current image alone cannot verify the old depth.
- **Unknown or conflict** means the endpoint, correspondence or geometry is unresolved. A nearby background point cannot supply the missing distance.

The estimate covers only one visible tip. The rest of the strand could be closer or caught. The runner still checks current visual separation, the entire proposed path, cancellation and feedback. [Local history and clearing](Spatial-Memory.md#private-strand-history) apply independently of the shared map.

### GitHub completion and stops

For `--issue`, `--next` and `--queue`, Astra judges completion from the wrist view. After the final scene, arm and claim checks, the runner posts one **public comment** using the Mac’s signed-in GitHub account. It summarizes the current run’s actions and Astra’s assessment of the visible outcome. For example, an observation may need no movement. A scan or a series of movement commands includes a check of the new view and joint feedback. The runner sends no images, raw joint readings or session logs to GitHub. Keep sensitive material out of view. If the assessment contains a link, mention or other unsupported text, the comment uses a general completion statement.

The runner checks GitHub’s comment receipt and reads the issue again before closing it as **completed**. It keeps **astra-task**, **astra-running** and all other labels. A changed claim, a manual closure or an uncertain write stops the handoff. A summary can remain on an open issue if the close failed. Check GitHub before continuing. The runner never retries these writes automatically.

Manually closing a waiting issue removes it from pickup. Closing an active issue cancels the run on the next claim check. Neither action requests a completion comment. Reopening an issue with both labels makes it appear active again and blocks pickup. To reopen it for discussion alone, remove **astra-task** before reopening.

**Unfinished tasks stay open.** After disconnecting, the runner comments on a still-current claim with the reason and what it tried. It distinguishes movement attempts from commands with confirmed feedback. A model stop uses a short public explanation when available. Failures use a fixed description and the step that failed. The runner keeps raw errors, earlier lessons and movement plans out of the report.

| Label | When to look for it |
| --- | --- |
| [astra-failed](https://github.com/lbakshi/northstar/labels/astra-failed) | A check failed, the model or controller was unavailable, or the session timed out. |
| [astra-stopped](https://github.com/lbakshi/northstar/labels/astra-stopped) | Astra decided to stop or the operator interrupted a current task with Control-C or Stop Astra Background. |

After confirming the comment, the runner adds the outcome label and removes **astra-task** and **astra-running**. When a stop or failure updates the issue one second after the comment, the runner reads back the exact unedited comment and rechecks the issue before removing labels. It never repeats the comment. A new claim clears the prior outcome label. The comment history remains on the issue.

Closing, editing or withdrawing the task, including **Cancel active**, invalidates the claim. The runner stops writing once it detects that change. A crash, lost confirmation or GitHub error can leave a missing comment or a partial label update. Review the issue and labels before any [new attempt](#requeue-a-stopped-issue-once). On interrupted motion the client requests a latched Stop and checks for stopped feedback. If the link fails, verify the arm locally and use the independent stop.

### Delayed wrist feedback

Ordinary supervised sessions open two connections to the same paired wrist feed. This costs up to twice the camera bandwidth. The first fresh copy of an exposure can supply feedback. Only the pilot connection sends commands and receives their receipts. A delayed copy cannot roll back the arm position or authorize a movement. A fault, intervention, broken connection or inconsistent pairing ends the session. During movement, a 350 ms gap without fresh feedback still triggers Stop. Both views share one camera, the bench and parts of the network. A shared stall can still interrupt a scan.

### Requeue a stopped issue once

**Reapply only `astra-task` to approve one fresh attempt.** No requeue command is needed for a failed or stopped task.

1. Review the public report, the current title and the work area. Verify **Holding** and a fresh wrist view. If the controller is stopped, follow the [bench recovery procedure](../../adapters/skydive/README.md#computer-use) first. A label cannot clear a controller stop.
2. On the open issue, wait for **astra-task** and **astra-running** to disappear. Leave **astra-failed** or **astra-stopped** in place. Joshua or Lakshya can now add **astra-task** again. **Motion can start on the next runner check.**
3. The retry joins the [usual queue](#continuous-supervised-pickup). Closing a waiting issue removes it from pickup without interrupting other work. If the runner is off, the issue waits for the next supervised launch. You can also use `--issue NUMBER` or `--next` for a single attempt.

The runner checks the [GitHub issue events](https://docs.github.com/en/rest/issues/events#list-issue-events) for the outcome, withdrawal and fresh label. A label left behind during cleanup, a comment or reopening alone cannot approve a retry. If you change the title after approval, remove and reapply **astra-task** after reviewing the new goal. The runner records the label event when it claims the issue, even if interrupted. A new attempt gets a fresh connection and observations. Reapply the label again for any further attempt.

If a stopped session left both queue labels behind, first verify that the runner has disconnected. One trusted operator can remove **astra-task**, add the outcome label and remove **astra-running**, in that order. This cleanup leaves the issue out of the queue. It still requires a new, separately authorized task label to run again.

**Older issues without an outcome label.** For a previously claimed, reviewed task without **astra-failed** or **astra-stopped**, the local recovery command remains available. Keep the runners off, restore **astra-task** without **astra-running** and use the original Mac with the exact reviewed title.

```sh
sim/so101/Saved/venv/bin/python -B -m adapters.skydive.astra requeue --issue NUMBER --title "Exact reviewed issue title"
```

This grants one local permission for that waiting snapshot. It replaces any earlier manual permission and does not start a session.

## Evidence and limits

The camera on the gripper is sufficient for the loop. The [Live digital twin](../../adapters/skydive/README.md#live-surroundings) draws advisory observations around the arm from paired wrist images and measured joint positions. The runner’s relative map uses the same wrist source and can also accept `--extra PATH`, a locally updated JSON file with `camera` ([lens profile](../../adapters/vision/wrist-v1.json) with a distinct ID and a `measured:` calibration label), `capture` in Unix milliseconds, `source` set to `capture`, and `jpeg` as base64. Its exposure must fall between consecutive wrist exposures and within 250 ms of the latest one. Only visually registered evidence that preserves wrist support can contribute. Missing images or uncertain registration leave the wrist view in use. No real second camera has been calibrated here.

The Mac saves recent measured action outcomes separately for simulation and physical sessions under `~/Library/Application Support/Northstar/Astra`, plus issue deduplication and current progress. This is feedback memory, not model training. Camera images are temporary inputs. Neither a point cloud nor a measured joint change proves successful grasping or placement. The two-view cap rehearsal and a stop when no tree was visible do not demonstrate decorating a tree.
