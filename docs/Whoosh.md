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

## Radio observations

The first controller has serial CRSF selected. This identifies the interface
between receiver and controller. The over-the-air system remains unknown.
Each USB sample includes receiver status and channel count. When Betaflight
reports RX loss, Astra returns null for channels_us because fallback values
can look like stick inputs. A clear flag alone cannot verify a working link.
Check channel changes against known transmitter inputs during a separate
unpowered-motor bench test. No control output is implemented.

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

On macOS, after identifying the module's own serial port, run
`python3 -B -m adapters.hardware.ranger /dev/cu.usbserial-0001`.
This queries device information. Exit 1 means no valid transmitter response.
A reply would establish only local CRSF communication. The diagnostic sends
no stick, bind or settings packets.

The tested 2.4 GHz module contained ExpressLRS 3.3.1 (e051b8).
[That release](https://github.com/ExpressLRS/ExpressLRS/blob/3.3.1/src/src/tx_main.cpp)
reads USB data for AirPort. Its normal handset interface uses the
[shared module pin](https://github.com/ExpressLRS/targets/blob/master/TX/Radiomaster%20Ranger%20Micro.json).
For stock firmware use a compatible powered module bay or a correctly
interfaced half-duplex CRSF bridge. A firmware alternative requires verifying
receiver compatibility and standalone USB handset support first. USB data
parsing alone does not demonstrate that the transmitter will start its link.
