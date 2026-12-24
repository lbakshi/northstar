# Skydive

Run `npm ci && npm start` here and open [Skydive](http://127.0.0.1:8765).
With the server running, `npm test` uses local Chrome and synthetic observations.
The server binds to loopback. Use a trusted local machine. Anyone with local
access to this port can see the camera and private replay.

- **Replay** pairs each available photo event in the local hardware
  `Saved/cutlery/history/cutlery/events.jsonl` with its logged readings.
  Play advances one observation every 650 ms. UTC labels use event time.
  Samples between photos and controller stops are omitted.
- **Practice** previews all six encoder settings together without motion,
  collision checks or dynamics. This is the default without local history.
- **Live** polls a single local snapshot. From a separate acquisition worker
  call [publish](publish.py) with the path in `SKYDIVE_SAMPLE` (default
  `adapters/skydive/Saved/sample.json`), arm ID from the device, original UTC
  timestamps, five six-element integer arrays (position counts, goal counts,
  raw load, °C, raw current), six boolean fault flags and JPEG bytes.
  Use motor IDs 1 through 6 in order. Keep file I/O outside the control loop.
  The worker must supply synchronized clocks. Missing data, more than 250 ms
  skew or ages of two seconds or more cannot refresh the display. No writer
  is installed on the Pi. The browser never owns the bus or commands hardware.

SO-101 uses [upstream visuals](../../sim/skyarm/upstream) in metres and
[bench v1](../../sim/so101/twin/bench-v1.json) in the upright Z-up base frame.
The optical mount, cables and bench are omitted. Orange highlights map to
the driving motor on the parent link. Load uses the lower ten bits.
120 is a display threshold chosen for this replay, and bars saturate at 150.
Load is a proxy for effort, not calibrated contact force. Temperature flags
show individual samples. Only the controller evaluates sustained thermal alarms.
Whoosh uses the USB v2 identity and an illustrative quad layout.
