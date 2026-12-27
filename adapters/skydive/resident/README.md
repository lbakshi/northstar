# Northstar · Astra on the Pi

See the [pilot handoff runbook](../../../ledger.md#northstar-pilot-handoff) for guest invitations, revocation and returning control to Astra. The owner console is on the Mac at http://127.0.0.1:8765/#agent. The Pi grants a single pilot lease and starts in Observe after a restart.

The Pi runs one controller, a loopback Skydive cockpit at http://127.0.0.1:18765/#agent and a private Astra chat. [Watch](https://skydive-watch.northstar-bench.workers.dev/) shows the shared cockpit only. It cannot stop the robot. Existing pilot credentials can also access the separate pilot website. Keep them private.

Open Astra Pi Chat.command manually to attach to the resident session. Disconnecting leaves it running. After a restart check the actual goal and controller state before continuing. The model still needs internet. On the Pi check the user services astra-gateway, astra-view (installed from astra-local.service), and astra-chat. Check memory and swap under load. The older observer service and feed are for staging only. Never run two drivers.

The Pi installation requires gateway.py, ownership.py, held.py and camera_watch.py together. The Mac portal requires mac_portal.py, guest.py and the same ownership.py alongside the pinned serve.py. Test the lease state machine with `python3 resident/test_ownership.py` from the parent directory.

The installed runtime uses the reviewed Skydive server, stream and bridge modules, the matching bench profile, a pinned controller directory, and approved website assets under site. The gateway runs the controller locally with a latched startup stop. Observe fresh stationary feedback and verify targets, drive, faults and torque before any operator resume. The authenticated Mac portal uses mac_portal.py and a private SSH Unix socket forward to the same bridge. It is optional for Pi operation. Do not start the old standalone Mac bridge. Website releases on Mac do not automatically replace Pi assets.

The northstar MCP shares the [native cockpit](cockpit/README.md) when its service override is installed. Chromium remains the fallback. Observe saves the latest private screenshot and nearby text for offline experiments. The native screenshot and telemetry text use one sample. Browser fallback text can differ by a frame. Check timestamps on the image itself. Click operates real controls. Draft pastes offsets without sending. Experiment uses bubblewrap with a writable workspace, read-only latest observations, Python, Node and local packages. It has no network or device access. Keep goals, credentials, skill databases, observations and chat state outside Git.

### Serial timing on the four-core Pi

Install astra-local.service as astra-view.service. It keeps Chromium on CPUs 0–2. The gateway unit sets ASTRA_PI_TIMING=1 so camera workers use those CPUs too. After the initial stopped check, held.py pins the serial loop to CPU 3 and uses noninteractive sudo for chrt on its own PID only. All threads sharing the interpreter need RR priority 1. Forked processes revert to normal scheduling. Kernel RT throttling must remain enabled. No sudo policy changes are needed on the bench Pi.

Check the controller with `ps -L -p PID -o tid,cls,rtprio,psr,comm` and `journalctl _PID=PID --since '5 minutes ago'`. Check for RR 1 on all controller threads and for write errors even while stationary. If scheduling fails, investigate the startup stop and stderr before resuming. Do not run a second serial probe alongside the driver.
