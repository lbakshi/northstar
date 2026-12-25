# Whoosh 01 on the Mac

Run from the repository root. The assigned USB controller and board are in
[the scout profile](../adapters/hardware/whoosh-v2.json). Verify the physical
device before changing its port. The saved craft name AIR65 R must also match. This editable label cannot prove the exact model or distinguish duplicate names. Close any configurator using the same port.

```sh
python3 -B -m coordination.astra.whoosh
python3 -B -m coordination.astra.whoosh --usb --count 5
python3 -B -m coordination.astra.whoosh --usb --interactive
```

The first command emits synthetic bench data. USB requires Betaflight API
1.48. Each line is a JSON observation. Interactive mode emits one immediately.
Use the returned identifiers to request the next one on stdin.

```json
{"vehicle_id":"whoosh-01","observation_id":"replace-with-latest-id","action":"observe"}
```

Send `{"stop":true}` or EOF to close the local observer. Sessions end after
300 observations at most. Stop has no effect on motors. This adapter has no
flight commands. Do not infer position, absolute heading, flight readiness
or battery health from these readings. Transmitter settings are sampled at
connection. Cell count and attitude are sampled on each request.

## External FPV input

Use `ffmpeg -hide_banner -f avfoundation -list_devices true -i ''` to identify
a connected receiver by name. With a compatible 30 fps capture device, add
`--receiver "Exact receiver name"` to a USB command. Verify the source and
scene independently. A detected capture device can still show static.
The optional JPEG is embedded in JSON and never saved by the observer.
Frame and telemetry timestamps are separate host receipt times. They do
not establish synchronized exposure or video latency. Missing video leaves
the frame null when no receiver is requested. A failed requested capture
ends the session. This path still needs physical validation.

The first bench controller reported 5658 MHz. Confirm the installed video
system and receiver before selecting hardware. No radio control bridge has
been qualified. Physical actuation requires separate operator approval.

To share overlapping image features with the arm, send an existing FPV observer’s JSON output to the [camera map observer](../adapters/vision/README.md#connect-an-existing-local-feed) with `--whoosh-stdin PATH` and the receiver image’s measured lens profile. It uses the frame receipt clock and ignores flight telemetry. Physical FPV mapping remains unverified.

## Radio observations

The first controller has serial CRSF selected. This identifies the interface
between receiver and controller. The over-the-air system remains unknown.
Each USB sample includes receiver status and channel count. When Betaflight
reports RX loss, Astra returns null for channels_us because fallback values
can look like stick inputs. A clear flag alone cannot verify a working link.
Check channel changes against known transmitter inputs during a separate
unpowered-motor bench test. The [local Swarm bench](../adapters/skydive/README.md#swarm-bench) provides separate, disarmed receiver checks.

Protocol references include Betaflight's [provider IDs](https://github.com/betaflight/betaflight/blob/master/src/main/rx/rx.h)
and [arming flags](https://github.com/betaflight/betaflight/blob/master/src/main/fc/runtime_config.h).

At connection Astra queries the receiver input map, mode IDs and switch
ranges. The one-based input_channels describe the receiver before Betaflight
remaps it. Do not apply this map again to MSP_RC. The switch ranges describe
configuration only. They do not establish current switch state or control
authority. The AIR65 R reported serial input only, with no MSP override
listed or assigned. USB telemetry still works with this configuration.

Check telemetry_feature_enabled in the receiver object after reconnecting.
This confirms the Betaflight feature setting only. Check rx_loss separately.
For a two-way test, verify fresh channel changes from the transmitter on
the flight controller and fresh flight-controller sensor values on the radio.
Receiver link statistics alone cannot demonstrate the second direction.

## RadioMaster Ranger Nano

The bench Nano now uses USB for handset CRSF (RX GPIO 3, TX GPIO 1).
Its normal module bay connection is inactive. On this Mac with the antenna
attached and flight battery disconnected, check the assigned port and run

```sh
python3 -B -m adapters.hardware.ranger /dev/cu.usbserial-0001 --restart
```

Restart pulses RTS to leave automatic Wi-Fi mode. Use it only on the idle
module. Discovery sends broadcast pings during baud detection and can start
radio transmission. It never sends channels or binding commands. A response
identifies the local transmitter. Check RX loss separately on the drone.

### Restore the bay

The private, Git-ignored adapters/hardware/Saved/ranger-nano folder on this
Mac holds original-17a000.bin and usb-17a000.bin. These are complete copies
of the only affected 4096-byte sector, not a whole-device image. Keep them
with this particular Ranger Nano 3.3.1 e051b8. The sector also includes
the end of the application and private options. Never share it or transplant
it to another firmware build. Before restoration, identify the same unit
and read sector 0x17a000 with esptool. Require an exact match with the USB
copy. Check the original SHA-256 against
`03aeaf7301c493cd431f3fb4a07fb5874f13030617024d8ca83578f4d1c0f4a3`.
Write only the original sector at that address, verify readback, restart
and test with the intended handset. If either comparison fails, stop and
reassess the current layout.

### Verify the paired link

With the idle Ranger Nano antenna attached, AIR65 flight battery disconnected
and both devices on their assigned USB cables, run

```sh
python3 -B -m coordination.astra.whoosh --usb --check-radio /dev/cu.usbserial-0001
```

This restarts the transmitter and observes both serial links concurrently.
The probe requires a local Ranger identity, a remote Betaflight reply,
a CRC-checked attitude frame over radio and at least three consecutive
USB readings without receiver loss at the end. Discovery switches to local
pings after the controller replies. Raw attitude is pitch, roll and yaw
in radians. The timestamp is host receipt time. No binding, channel or motor
commands are sent. The diagnostic ends after the observation window and
the module can stop transmitting when handset traffic ends. Do not use
this test as a flight controller.
