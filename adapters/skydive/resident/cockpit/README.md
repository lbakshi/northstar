# Native Northstar cockpit

The Pi runs a Rust software renderer and the existing Python computer-use service with a local control adapter. There is no display server or browser in this view. The human web client is independent. The adapter reads the pinned loopback gateway on 127.0.0.1:18765 and has no serial access. It renews the normal Astra lease. The same gateway arbitrates human takeover. The only remote write from this view is the existing authenticated spectator JPEG upload.

## Build and test

From this folder on Apple Silicon with Rust installed, run

```sh
rustup target add aarch64-unknown-linux-musl
export CARGO_TARGET_AARCH64_UNKNOWN_LINUX_MUSL_LINKER="$(rustc --print sysroot)/lib/rustlib/aarch64-apple-darwin/bin/rust-lld"
cargo build --locked --release --target aarch64-unknown-linux-musl
python3 -m unittest discover
```

Install the resulting northstar-cockpit executable, Python files and native.conf in ~/astra-resident/cockpit on the Pi. Use a staging directory for upgrades. The renderer needs DejaVuSansMono.ttf from fonts-dejavu-core. It reads one JSON model per line from its private stdin and returns JPEG and enabled hit rectangles together. No secrets go to the renderer. Avoid replacing a running binary in place.

From ~/astra-resident run `env/bin/python -B cockpit/check_view.py` during a hold. It reads one GET /live and exercises the real renderer with simulated commands. For comparison run `env/bin/python -Bu cockpit/native.py --shadow` as the astra-shadow user service with the same affinity and nice value. Shadow uses shadow.sock and cannot post, lease or publish. Use `env/bin/python cockpit/benchmark.py 10 view shadow` for a paired test, or omit shadow for a production comparison. Stop the shadow service before switching. Benchmark only at rest. It calls Observe directly without changing the agent's stored frame files.

## Switch at rest

Verify fresh paired Holding, no busy joint, pending sequence, draft or scan, and record torque and goals. Select Observe on the Mac owner console. When astra-chat.service depends on astra-view, coordinate a pause before restarting it. Leave the controller and gateway running. Install native.conf as ~/.config/systemd/user/astra-view.service.d/native.conf and run `systemctl --user daemon-reload && systemctl --user restart astra-view`. Check view.sock and the spectator upload, unchanged targets and drive, then assign Astra through the console. For rollback follow the same stationary transfer, remove only that drop-in and restart the view again. A restart never authorizes a Resume.

## Use

Observe returns a paired 1200×820 frame and current enabled button centers. The 518×388 wrist rectangle begins at (216,111). Reobserve after a handoff. Use Draft for one or more rows of six signed relative count offsets in displayed order. Preview shows estimated tool and lens endpoints, sampled V3 envelope minimum Z and nearest pin gap. Send dispatches the previewed sequence. Use Stop progression to cancel. The gateway and controller enforce the applicable limits. Reobserve after any fault. No commands are replayed.

Click the same stationary feature in two held views with sufficient parallax to estimate a pin in millimetres. Camera clicks only affect the local pin list. Clear pins after scene changes. The projection uses provisional optics. Pins are sparse and temporary. The path estimate assumes linearly interpolated joint angles and the web viewer's mount bounds. It cannot certify clearance or grip. Use the human website for the full historical map and 3D viewer.

## Guarded observation moves

Install exploration.py alongside pilot.py. Every native Send monitors each row from its own measured start. For exploration draft one bounded row, preview its sweep, send only within supported clearance including stopping travel, then compare a fresh settled image with the starting image. Record the two capture times, actual per-axis displacement, effort change and what the new view establishes. Replan before continuing. Sequence remains for known clear paths.

The cockpit requests Stop and discards remaining rows on a guard trip. Verify the resulting powered hold. There is no automatic reverse or retry. The cockpit samples loopback feedback and can miss events between samples. It cannot establish contact force, certify clearance or bound braking distance. Existing controller checks remain independent.

Initial software settings use a 180 ms sample age and gap, absolute changes of 96 raw load units or 6 raw current units, over 2 counts reverse or over 4 counts beyond target or on idle joints. With more than 2 counts remaining in the commanded direction, lack of improvement for 240 ms trips the guard, shortened to 120 ms at 40 raw load change. These are provisional diagnostics. One recorded wrist roll peaked at 68 load change with a 118 ms gap. Other joints and payloads need separate characterization.
