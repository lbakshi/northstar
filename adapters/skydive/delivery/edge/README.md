# Skydive public address

[Skydive](https://skydive.northstar-bench.workers.dev/) uses the skydive-bench
named tunnel. The Worker sends HTTP and WebSockets through the BENCH VPC
service to the authenticated gateway at 127.0.0.1 port 18769. Keep the
private cockpit on port 8765 separate. Cloudflare terminates HTTPS.

## Restore the Mac connector

On the designated bench Mac, install cloudflared. Keep bench.token (the
named tunnel connector token) and peer-access.txt (public URL, peer username
and existing password on separate lines) in ~/Library/Application Support/Skydive
with mode 0600. Never commit either file. Disable the old com.northstar.skydive.edge
heartbeat before switching. The Worker no longer accepts temporary route leases.

Run python3 install_agent.py once from this directory. The per-user
com.northstar.skydive.connector agent reconnects at login and after process
exit. Check connector.log in the installation directory for registered connections.
The connector does not start the physical portal. Start the reviewed serve.py
separately with the token file present. The gateway uses the existing password.

Deploy Worker changes from this directory with Wrangler. Verify /config returns
401 without credentials and 403 with a foreign Origin. Verify authenticated
/stream delivers advancing frames and fresh telemetry. Never replay commands
after disconnect. A sleeping Mac or stopped portal still makes the site unavailable.
