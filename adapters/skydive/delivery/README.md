# Publishing the live Skydive website

## Contribute a change

Edit [index.html](../index.html) or [app.js](../app.js). Keep the single
`src="app.js"` entry point and the existing Three.js import map. Test with
`npm ci --ignore-scripts` and `python3 rehearse.py` from adapters/skydive
with Chrome, Pillow and the requirements installed. Open a pull request.
[Skydive website](../../../.github/workflows/skydive.yml) runs the pilot tests
and Chrome rehearsal on GitHub-hosted runners. No bench credentials or
self-hosted runner are involved. A pull request cannot publish.

**Workflow changes require separate operator review.** The Pillow 13.0.0
rehearsal changes the bytes of the trusted workflow. Existing installations and
fresh installs using the earlier installer pin will reject pickup until the
operator [freezes pickup](#freeze-and-recover), compares the proposed workflow
at the reviewed main SHA against the installed `trusted.yml` and updates that
local file after approval. Keep the previous pin for rollback. The independent framing checks have no
authority to approve a website revision.

After the website change reaches main, open the [workflow run](https://github.com/lbakshi/northstar/actions/workflows/skydive.yml).
The production reviewer should compare **both files** at the run SHA against
the live revision, including any earlier unpublished changes. Check for automatic
motion, changes to confirmation and stop behavior, misleading telemetry and
unwanted network requests. Approved client code runs with pilot access.
Review the CI and test changes too. Approve the skydive-production deployment
only when the entire diff is acceptable. A new manual run on main can publish
a missed change. Rerunning an old job is ignored.

GitHub approval authorizes pickup. The Mac checks every three minutes while
logged in and awake. Allow additional time for GitHub caching and rate limits.
Refresh after a move settles. Existing tabs keep their loaded code. Check the
active revision on the Mac with `curl -fsSD - http://127.0.0.1:8765/ -o /dev/null`
and read X-Skydive-Revision. The same header appears on authenticated
Cloudflare responses. The module URL carries the same revision across a switch.

## Trust boundary

The public repository has no publisher secret. The updater uses anonymous
HTTPS reads of GitHub Actions runs, approval history and exact commit files.
It checks repository, workflow and environment IDs, event, main branch,
first attempt, increasing run number, success, approval by a pinned user ID,
and an exact match against the locally trusted workflow. GitHub restricts this
environment to main with administrator bypass disabled. Either lbakshi or
joshuawyadao can approve a deployment, including their own push. One
approval suffices. Both GitHub and the installed updater check the reviewer.
Changing approvers requires a corresponding local policy review.

Only the two website files enter a staged directory before an atomic pointer
switch. No checkout, dependency install, shell command or Python update runs
from an incoming revision on the bench. The local bridge, controller bundle,
Three.js, security headers, workflow pin and updater require separate operator
review and local installation. Practice changes stay in development.
No web release restarts the controller, sends a move or opens a new tunnel.

## Browser sign-in

On the bench Mac, [open the local cockpit](http://127.0.0.1:8765/) for the
same released website without a password prompt. Keep that port on loopback.

For a peer, open the current HTTPS root. The sign-in form preselects `peer`.
The password field supports a browser password manager. On a private browser
profile select **Remember this browser for 7 days** before signing in. The
session cookie is host-only, Secure and HttpOnly. The gateway holds an opaque
token in memory. Without the checkbox the cookie is session-only and access
expires after 12 hours at most. All peer sessions end on a tunnel restart.
Anyone with access to a remembered profile can pilot. These are separate
browser sessions for a shared peer login, without individual user accounts.

To revoke a session, open `/logout` on that HTTPS host and confirm **Forget
this browser and sign out**. This also ends its live stream. Remove any
separately saved password in the browser password manager if necessary.
Explicit Basic authentication remains available to API clients and is
independent of browser sessions. Never put credentials into a link.

## Mac operations

The current installation lives outside Git. Its private directory contains
the temporary peer URL and password in `peer-access.txt`. Removing that file
revokes gateway access. Keep it private. The local pilot stays accessible.
The portal requires this Mac and its running origin. Browser sessions end
when the portal exits. The installed service reuses the owner-only password
on restart. A Quick Tunnel still changes URL. Never send credentials to a
retired URL. Removing the file revokes access. With a named tunnel the file
must exist before starting the gateway.

### Named Cloudflare tunnel

Use the [Cloudflare locally managed tunnel setup](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/create-local-tunnel/)
for an authorized zone. Use the production installation directory outside Git.
Keep the account certificate on the Mac and exclude it from CI. Check the
chosen hostname for conflicts. Never overwrite an unrelated DNS record.

After Cloudflare login, create one dedicated tunnel with
`cloudflared tunnel create --credentials-file "$D/connector.json" skydive`
and route the selected hostname with
`cloudflared tunnel route dns "$UUID" "$HOSTNAME"`. Set connector.json mode
0600. Write a private `tunnel.json` in the same directory containing
`{"id":"<tunnel UUID>","hostname":"skydive.example.com"}` with the real
values. Use a stationary powered handoff before switching the portal.
The service binds a separate authenticated loopback port, validates the
ingress rules and runs the named connector. Other hosts receive 404. Never
route traffic directly to the unauthenticated local portal.

Verify the login page, denial of unauthenticated API requests, authenticated
WebSocket observations and unchanged goals after restart. The connector can
restart without restarting the arm. A stable hostname does not provide
availability when the Mac is asleep or the portal is stopped.

For a fresh Mac using this same repository and paired Pi, inspect the pins
and code before running `python3 adapters/skydive/delivery/install.py` once.
Use a trusted checkout and the [portal prerequisites](../README.md). It seeds
the prior deployed 8bca678 website and runtime and installs a per-user LaunchAgent
for polling only. It refuses an existing installation. Check for any active
pilot first. Follow the [hardware handoff](../../../docs/SO101-Mac-Handoff.md)
before starting the physical portal. Run the following only for an authorized
session with the correct pinned SSH route and no competing owner.

```sh
D="$HOME/Library/Application Support/Skydive"
cd "$D"
python3 -I -u serve.py
```

Portal startup enables physical piloting and the authenticated tunnel. It is
intentionally separate from login and CI. The app serves no recorded history
from the development checkout. For updates to the publisher itself, freeze
pickup, inspect the changes, then update only the corresponding trusted files
locally. Never repin a changed workflow without reviewing it.

## Freeze and recover

```sh
D="$HOME/Library/Application Support/Skydive"
touch "$D/PAUSE"
launchctl print "gui/$(id -u)/com.northstar.skydive.website"
cat "$D/current"
tail "$D/errors.log" "$D/updates.log"
```

Wait until the updater is idle. If a previous release exists, restore it with
`python3 -I "$D/release.py" rollback`. Refresh pilot tabs when stationary.
Rollback checks the previous hashes and retains the run high-water mark.
Publish a reviewed fix or revert on main. Resume pickup by removing just the
PAUSE file. An invalid workflow or failed download leaves the active site
unchanged. Disable automatic pickup entirely with
`launchctl bootout "gui/$(id -u)/com.northstar.skydive.website"`.
