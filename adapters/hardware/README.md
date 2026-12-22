# Observing the Northstar SO-101

Use this with the **same assembled follower** on Joshua's and Lakshya's Macs. The [Mac handoff](../../docs/SO101-Mac-Handoff.md) covers checkout and prior lessons. Run commands from the repository root with Python 3.11. The adapter has no motion, torque, reset, calibration or register-write command. It has been tested offline with synthetic replies. A live board and the second Mac are still unverified.

## Start offline

```sh
git rev-parse HEAD
python3 -m adapters.hardware.so101 reference
python3 -m unittest discover -s tests/hardware -v
```

The default command is `reference`. It checks the [saved calibration](../../docs/so101/northstar-2026-12-21.reference.json) against the [physical record](so101-northstar-v1.json) without reading a host cache or listing devices. Check for `historical-reference`, six joints, the same calibration and settings hashes on both Macs, and `motion_permitted: false`. Every command leaves motion disabled. An exit status of zero means the requested observation or comparison completed. It cannot establish safety.

### What Astra knows from this arm

| Physical evidence from 2026-12-21 | How to use it |
| --- | --- |
| The [hand sweep](../../ledger.md#so-101-follower-calibration) covered 2,586 samples per joint in 111.055 s. Saved limits sit 34 counts inside each observed end, or 57 for wrist roll. | Compare the six saved offsets and limits in the calibrated encoder frame. The observed extremes are outside the saved limits. Neither set gives physical clearance from a desk. |
| The supported empty gripper went 2090 → 2129 → 2091 with a maximum endpoint error of one count. | Evidence for one unloaded test only. Grip strength, jaw width, slip and payload remain unknown. |
| [Two torque releases](../../ledger.md#so-101-box-3) were followed by 423 counts of elbow travel and 137 counts of shoulder travel. The previous speed triggers were −200 and +200 in servo units. | Keep powered work paused. A small requested step did not bound the fall. Retain the speed cutoff. Never replay a previous hold or use torque release as a proven controlled stop. |
| Historical shoulder and elbow goals were 110 and 270 counts below their resting positions. Temperature outliers were unresolved. | Check actual positions, goals and settings afresh. Preserve abnormal readings with timing. A zero speed sample cannot rule out earlier motion. |

The archived pre-calibration CSV is optional and stays local. On a machine that holds the original file, `python3 -m adapters.hardware.so101 audit-sweep /path/to/manual-travel.csv` verifies its checksum, time order, sample count and travel. Only that trace uses `(original + 85 − saved offset) mod 4096`. Never apply this conversion again to live counts. Every joint has 4,096 counts per servo revolution. Link directions, table-relative zeros and tool geometry remain unverified.

## Optional board inventory

This step needs only the USB board for a port to appear. It cannot check any motor. No need to assemble or move the arm for offline work. On each Mac, install the separate [pinned dependency](requirements.txt) once for USB work.

```sh
python3 -m venv adapters/hardware/Saved/venv
adapters/hardware/Saved/venv/bin/python -m pip install -r adapters/hardware/requirements.txt
adapters/hardware/Saved/venv/bin/python -m adapters.hardware.so101 ports
```

`ports` lists macOS USB callout candidates with vendor and product metadata. It never opens a port or probes a motor. Compare the lists before and after the board is connected. Other USB serial devices can also appear. If the operator cannot positively identify the board, stop. Never guess, auto-select a device or reuse another Mac's device path.

## Later, with supervision and independent support

**Do not run this step on an unsupported arm or in a cramped workspace.** Both operators must use the original assembly. The bench operator must verify the mount, support the links independently against gravity, confirm a clear area, identify the board, and explicitly approve this read for the current session. Only the operator manages hardware and power. Keep other serial clients closed. Opening the port can affect [RTS and DTR lines](https://pyserial.readthedocs.io/en/latest/pyserial_api.html#serial.Serial.open) even though software requests both low. An operator's confirmation cannot be inferred from connection or a previous session.

The following is a command template. Replace the placeholder with this Mac's identified port. The flags record the operator's confirmation. They cannot sense support or grant permission.

```sh
adapters/hardware/Saved/venv/bin/python -m adapters.hardware.so101 observe \
  --port /dev/cu.REPLACE_WITH_CONFIRMED_PORT --supported --approve-read
```

The [transport](so101_read.py) sends only addressed [Feetech READ packets](https://files.seeedstudio.com/wiki/robotics/Actuator/feetech/Communication_Protocol_Manual.pdf) at 1 Mbit/s to IDs 1–6, in order, for three rounds. It reads [STS registers 0–70](https://github.com/huggingface/lerobot/blob/v0.4.4/src/lerobot/motors/feetech/tables.py#L37-L87) with [signed offsets and speeds](https://github.com/pollen-robotics/rustypot/blob/develop/src/servo/feetech/sts3215.rs#L97-L138). The host records UTC start and monotonic elapsed nanoseconds at receipt. Samples are sequential. No claim of simultaneous measurement or sustained rest.

- A packet error, mismatched ID, model, firmware, mode, baud, offset, limits or other saved configuration stops the read. The settings hash covers bytes 7–8, 13–30 and 34–39 in that order from the original backup. These bytes matched all six motors. No serial number is needed or recorded.
- Unexpected torque, unlocked configuration, pending write, fault, movement, nonzero speed, out-of-limit position or goal, or changing RAM settings also stop the read. Preserve any partial capture and investigate. Never force a match by writing settings.
- Each read saves its own `capture.json` under ignored `adapters/hardware/Saved/observations/`. A complete read also saves `pose.json`. Check `issues`, the review lists, raw voltage in decivolts, temperature in °C and current in servo units. Investigate every goal gap and nonzero spread. No threshold for acceptable physical variation has been established.

## Compare and share a lesson

Use the same independently supported pose and fixture on both Macs. Describe the setup, power-cycle history and any changes before interpreting differences. Repositioning, load, timing and the host can all vary. To keep raw data local, share only a reviewed `pose.json` through Git.

```sh
python3 -m adapters.hardware.so101 summarize /path/to/capture.json
python3 -m adapters.hardware.so101 compare /path/to/first-pose.json /path/to/second-pose.json
```

Both commands work offline. Either input to `compare` can be a complete capture or a checked summary. A summary cannot prove who made the measurement. Look for different UTC times, elapsed seconds between records, each second median minus first median, both spreads, both goal gaps and changed RAM settings. `historical_only` always remains true. Even zero differences cannot establish motion repeatability or prove which arm was connected.

After review, give each useful summary a new dated filename under `docs/so101/`. Add a link and the supported setup, revision, outcome, anomalies, limits and next owner to the [ledger](../../ledger.md) and [Mac handoff](../../docs/SO101-Mac-Handoff.md). Preserve contradictory evidence. Keep host paths, raw samples, recordings and credentials out of Git. Keep the existing calibration and historical profile unchanged. Version any reviewed corrections separately. Never install a saved pose as a target.
