# Publishing the live Skydive website

## Contribute a change

Edit [index.html](../index.html) or [app.js](../app.js). Keep the single
`src="app.js"` entry point and the existing Three.js import map. Test with
`npm ci --ignore-scripts` and `python3 rehearse.py` from adapters/skydive
with Chrome, Pillow and the requirements installed. Open a pull request.
[Skydive website](../../../.github/workflows/skydive.yml) runs the pilot tests
and Chrome rehearsal on GitHub-hosted runners. No bench credentials or
self-hosted runner are involved. A pull request cannot publish.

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
first attempt, increasing run number, success, the pinned user ID of lbakshi,
and an exact match against the locally trusted workflow. GitHub restricts this
environment to main with administrator bypass disabled. The owner may approve
their own push. This is one reviewer, not enforced separation of duties.
Changing approvers requires a corresponding local policy review.

Only the two website files enter a staged directory before an atomic pointer
switch. No checkout, dependency install, shell command or Python update runs
from an incoming revision on the bench. The local bridge, controller bundle,
Three.js, security headers, workflow pin and updater require separate operator
review and local installation. Practice changes stay in development.
No web release restarts the controller, sends a move or opens a new tunnel.

## Mac operations

The current installation lives outside Git. Its private directory contains
the temporary peer URL and password in `peer-access.txt`. Removing that file
revokes gateway access. Keep it private. The local pilot stays accessible.
The Quick Tunnel and origin require this Mac and its running portal process.
The URL and password rotate when the portal restarts.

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
