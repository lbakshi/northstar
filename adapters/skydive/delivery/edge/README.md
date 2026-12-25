# Skydive public address

The public entry point is [Skydive](https://skydive.northstar-bench.workers.dev/).
Use the password in the installed Mac’s private peer-access.txt. Its first
line is the temporary origin, which the Mac reads automatically. Share only
the stable address. The Worker forwards to the authenticated gateway.
The local cockpit remains private. Cloudflare terminates HTTPS.

The Mac LaunchAgent com.northstar.skydive.edge runs renew.py every 45 seconds.
It checks the installed portal and gateway challenge before renewing the
route for three minutes. After a portal restart allow one interval and sign
in again. If the Mac sleeps or the gateway stops, the Worker returns 503.
Camera frames and pilot messages pass through without being stored by the
route object. There is no automatic hardware startup or command replay.

The Worker and Mac registration secret are separate from website releases.
The Mac reads owner-only worker.json from the installation directory with
fields url and secret. The matching REGISTRATION Worker secret authorizes
routing changes. Keep both outside Git and Actions. Never publish the secret.
Deploy reviewed changes with Wrangler from this directory, preserving the
existing secret. For a fresh install provision matching secrets first and run
install_agent.py once. Disable registration with
`launchctl bootout "gui/$(id -u)/com.northstar.skydive.edge"`.
Removing the peer login file revokes the underlying peer gateway as well.
A custom-domain named tunnel is an alternative to this Worker deployment.

If the Mac cannot resolve the temporary tunnel, the challenge probe asks
Cloudflare and Google DNS for its public address. Both must return a common
public IPv4 address. The probe keeps the original TLS hostname, sends no
credentials and requires the same Skydive authentication challenge.

If Cloudflare reports `Unauthorized: Tunnel not found`, the installed peer
gateway replaces the discarded Quick Tunnel. It also replaces a connector
that exits. Retries back off from 2 to 60 seconds. This leaves the controller
and motor targets alone. The next successful route renewal restores the
public URL. Reload and sign in again with the existing password. Removing
the peer access file during backoff prevents reopening the gateway.
