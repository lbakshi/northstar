# SO-101 simulated bench rehearsal

**Astra returned an unloaded wrist to its starting count in both directions. Power loss still caused a fall in both comparisons.** Keep [physical work paused](../../../ledger.md#so-101-next-checks). This experimental controller has no device mode. It cannot support an arm without power.

## Reproduce locally

Use Python 3.11 from the Northstar root. No viewer, camera or connected arm is needed.

```sh
./sim/so101/practice setup
./sim/so101/run-safety rehearse --trace > sim/so101/Saved/rehearsal.json
./sim/so101/run-safety accuracy > sim/so101/Saved/accuracy.json
sim/so101/Saved/venv/bin/python -B -m unittest discover -s tests/simulation -p 'test_safety*.py' -v
sim/so101/Saved/venv/bin/python -B -m unittest discover -s tests/simulation -v
```

The scripted reports separate request acceptance, measured completion and independent plant results. With `--trace`, a fresh ignored `sim/so101/Saved/safety/<run-id>/` holds the compressed JSONL tick log and the report for either scripted study. Keep traces local and outside the pilot's inputs. They include requests, decisions, packet times, commanded targets and simulated truth.

## Interactive simulation

```sh
./sim/so101/run-safety session --authorize-sim
```

Omit the flag to stay locked. The operator flag applies once after a clean 500 ms simulated startup. Any fault during startup blocks it. The simulator begins with position servos already holding a new synthetic pose. It never switches on a physical or simulated supply in response to a client.

Use a subprocess with one JSON line per exchange. The 30 ms observation lifetime is too short for typing. This minimal **scripted** client demonstrates a fresh request and the watchdog heartbeat.

```python
import json, subprocess, time

with subprocess.Popen(["./sim/so101/run-safety", "session", "--authorize-sim"],
                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as p:
    def send(**request):
        print(json.dumps(request), file=p.stdin, flush=True)
        return json.loads(p.stdout.readline())

    o = send(op="observe")
    if o["state"] == "ready":
        print(send(op="request_step", session=o["session"], seq=o["frame"]["seq"],
                   request_id="example", joint="wrist_roll", delta_deg=1.5))
        while True:
            time.sleep(.06)
            o = send(op="observe")
            if not o["active"]:
                print(o["result"], o["angles_deg"], o["reason"])
                break
    print(send(op="stop")["state"])
```

- **observe** returns state, active request, result, fault reason and hold status. Feedback contains arm, session, profile, sequence, acquisition and receipt milliseconds, six integer counts, reported goals in degrees, simulated power and fault flags. Angles and speeds use the [profile order](../twin/bench-v1.json) of pan, lift, elbow, wrist flex, roll and gripper. Missing estimates are null.
- **request_step** needs the observed session and sequence, a unique ID, one of `wrist_roll`, `shoulder_lift` or `elbow_flex`, and a signed change from that measured position. Only one move can be active. A return is a new decision. Refresh immediately before sending and abandon the decision if the session, counts or state changed. Check the result ID and measured completion before any next step.
- **stop** takes no arguments and latches even without fresh feedback. There is no client reset, raw target, power control or limit override. Restart the simulation as operator for a new interactive run. In policy tests only an explicit operator decision after fresh validation can reauthorize a latched controller. It discards the cancelled move.

## Evidence from Astra 6.3

Two separate baseline sessions used an isolated pilot inheriting the Codex session's `gpt-6.3-astra` model. The pilot saw the objective and public observations only. It chose the signed changes, return and stop. A local helper rechecked all six counts, session and state, attached a fresh sequence and polled every 60 ms during each move. This tested decisions between steps. The helper handled heartbeat timing. No model training or reserved cases were involved.

| Run | Outward request | Encoder feedback | Return requested | Final roll |
| --- | ---: | ---: | ---: | ---: |
| `0a10f88` before startup hardening | +1.5° | +1.49414° | −1.49414° | 0° |
| `037f4af` after hardening | −1.5° | −1.49414° | +1.49414° | 0° |

Both runs returned all six counts to their starting values. All four legs passed independent scoring, with at most 0.0260° link error and 0.152°/s peak speed in the settling windows. Neither run had a contact, range breach or numerical warning.

Abbreviated second transcript, in simulated milliseconds. The last request was a separate scripted refusal check.

```text
observe   ready       seq 1082  acquired 10816  received 10820  roll 2047
10822     roll-negative-01         −1.5°         accepted
11580     completed   roll 2030, −1.494140625°, six speeds zero at next observation
observe   ready       seq 2347  acquired 23466  received 23470  roll 2030
23478     roll-negative-return-02  +1.494140625° accepted
24240     completed   roll 2047, 0°, six speeds zero at next observation
32818     stop        latched, stopping
34124     scripted-latch-probe     +1°           {"ok":false,"error":"latched"}
```

## Scripted comparisons

Tested revision `037f4aff34c9fbe194040ec2137644c25d3ea917` from [the completed robustness study](https://github.com/lbakshi/northstar/commit/466469f66bf839b09abe6ad8db9843ca51994f17). MuJoCo 3.4.0, NumPy 2.4.6, `northstar-so101-bench-v1`, seed 101624. Two complete reports matched byte for byte.

Six paired out-and-back cases per condition used ±2° on wrist roll, shoulder lift and elbow flex separately. Each return used fresh counts, capped at 2°. Every leg required 200 ms within 0.25° and 1°/s on **all six** encoders. The independent scorer used actual link errors and speeds over the same window, at most 0.25° unintended motion on any other link over the leg, and checked contact, motor and link ranges and numerical warnings every 2 ms.

| Condition | Measured pairs | Actual link pairs | Worst link error |
| --- | ---: | ---: | ---: |
| Rigid, 4 ms delay | 6/6 | 6/6 | 0.0287° |
| Backlash | 6/6 | 0/6 | 0.5290° |
| Flex | 6/6 | 0/6 | 0.2547° |
| Variable delay | 6/6 | 6/6 | 0.0282° |
| Combined | 6/6 | 0/6 | 0.7542° |

Peak settled encoder error was 0.06641°, estimated speed 0.879°/s and unintended link travel 0.00494° or less. The 18 failures were absolute link errors hidden by the transmission, including on joints held still. No reversal contacted the table or violated a range.

The [study's transmission](../twin/README.md#7-backlash-mechanical-flex-and-timing) places ±0.5° play and 0.5°/N·m compliance after shoulder and elbow encoders. Both gaps start on the side matching the requested sign, with springs preloaded against gravity. Powered settling can change the engaged side before the move. Variable delay uses a shared uniform 2–6 ms lag, with interpolation before rounding. These powered trials isolate transmission and timing with nominal zeros, drag, gravity and count rounding. They omit the passive study's released trajectories, added noise, random offsets, fit and varied dynamics. They do not estimate real backlash.

### Joint accuracy experiment

**The elbow exceeded 0.25° in all 18 missed pairs.** The shoulder also missed in 13, including all 12 with backlash and the positive shoulder move with flex alone. In seven pairs only a held joint missed, in two only the requested joint missed and in nine both missed. All six failed wrist pairs had accurate wrist roll. A held link can be nearly stationary and still be offset from its target.

The [offline experiment](accuracy.py) compares two assumptions about the angle from the center of the backlash gap to one stop. Each cell gives passing pairs out of six and the worst settled link error on either leg. Every setting was run on every plant.

| Simulated plant | Original | Assume 0° half-gap | Assume 0.5° half-gap |
| --- | ---: | ---: | ---: |
| Rigid | 6 · 0.0287° | 6 · 0.1525° | 0 · 0.5922° |
| Backlash | 0 · 0.5290° | 0 · 0.3532° | 6 · 0.0917° |
| Flex | 0 · 0.2547° | 6 · 0.0788° | 0 · 0.3871° |
| Variable delay | 6 · 0.0282° | 6 · 0.1523° | 0 · 0.5917° |
| Combined | 0 · 0.7542° | 0 · 0.5792° | 6 · 0.1382° |

**No single setting solved all 30 pairs.** The zero-gap assumption passed 18 and made the rigid results less accurate. The 0.5° assumption passed 12 and broke every previously passing pair. Picking the matching column requires independent knowledge of the mechanism. In one comparison the rigid and backlash plants delivered the same 50 six-joint startup count packets at fixed delay, yet their elbow links were just over 0.50° apart. No one starting angle can be within 0.25° of both.

1. For each original pair, freeze both six-axis targets, including the measured, capped return. Keep those references solely in the scorer. Both adjusted trials start from fresh copies of the same plant, initial gap side and timing seed.
2. At the end of the 500 ms hold, a separate rigid model estimates the torque opposing gravity from the measured counts. Estimate the position servo deflection from its gain and use 0.25°/N·m compliance, midway between the two study values. Assume gravity has loaded one side of the gap. Sum the signed corrections and round to the nearest count. The estimator sees no plant labels, actual link angles, spring state or scorer verdicts.
3. Issue one simulated shoulder step and one elbow step through the existing supervisor. The first step retains the full error report, including the elbow awaiting adjustment. Check the shoulder error, speed and unintended motion at this intermediate stage. Require all six links in tolerance after setup and on both reversal legs. Keep all contact, range, warning and supervisor checks active. A rejected or interrupted step ends the sequence. Independent scores never drive the script, so a completed motor sequence can still fail the experiment.
4. The report groups equal startup count sequences by `history_id` within each run. See `runs[].summary` for counts and `cases[].trials` for setup, motor targets, fixed link references and per-joint peaks. Seed 101624 reproduces the original pairs. Reversing the initial gap side and using timing seed 101625 reproduced all pass counts. Worst matched error across the 18 misses was 0.1382° and 0.1389° respectively.

These results cover one synthetic starting pose and small unloaded reversals. The two adjustments add movement before the requested step. There is no automatic gap selection or change to interactive control. Do not transfer these assumptions or adjustments to the physical arm.

### Interruptions

All 12 cases latched, cancelled movement and refused the next request. **Zero unauthorized starts and zero automatic restarts.** Five bad startups and six invalid or replayed requests were refused. A separate partial-line subprocess test confirmed that blocked input did not pause the watchdog.

| Single interruption | Detection from injection | Controller observation |
| --- | ---: | --- |
| Explicit stop | 0 ms | Braked, measured hold |
| Silent client | 250 ms | Braked, measured hold |
| No packets | 28 ms | Feedback expired, hold unknown |
| Stale timestamp, reordered sequence, implausible jump, drive flag, unexpected goal | 10 ms each | Rejected first bad packet, hold unknown |
| Frozen counts with fresh timestamps | 110 ms | Tracking error, hold unknown |
| Drifting unrequested pan reading | 120 ms | Tracking error, hold unknown |
| Immediate power cut | 10 ms | Lost power, hold unknown |
| Power cut 600 ms after stop | 0 ms stop, 10 ms from cut | Measured hold became unknown |

The drift and drive cases perturb telemetry. A flagged drive does not itself cut power. A frozen reading that stays inside tolerance can be indistinguishable from a stationary joint. When control or feedback is uncertain the supervisor ceases updates. A powered position servo may retain its last setpoint. Only the scorer knows what followed.

### What happened after the stop

Each comparison started 200 ms into the same wrist move. Monitor for 1.5 s, including after contact. Require no contact, range breach or warning, at most 5° excursion and at most 1°/s throughout the last 200 ms. Times below start at interruption.

| Case | Pass | Table hit | Max joint change | Tool drop | Final peak speed |
| --- | --- | ---: | ---: | ---: | ---: |
| Controlled stop under power | Yes | None | 0.2975° | <0.001 mm | <0.001°/s |
| Immediate power loss | No | 678 ms | 24.2861° | 223.92 mm | 0.866°/s |
| Power lost during hold | No | 1,278 ms | 24.2861° | 223.92 mm | 11.600°/s |

Both impacts occurred 678 ms after loss of power. No catch, reset or restored power was modeled. These are single synthetic comparisons, not measured fall times.

## Supervisor assumptions

- The pure [policy](controller.py) receives a monotonic simulation clock and [delayed packets](bench.py). Scripted time advances in fixed 2 ms ticks. Interactive ticks follow wall-clock monotonic deadlines, independent of blocking input and output. This is a software simulation without real-time guarantees.
- A fresh six-joint packet arrives every 10 ms. Speed uses a count difference over at least 100 ms so one tick represents at most 0.879°/s. The jump and speed checks allow one count of rounding. A 30 ms age cap tolerates short gaps. A 250 ms client deadline permits multiple missed polls. No samples can prove a hold after feedback expires.
- The 2° step, 4° maximum displacement per joint from authorization and ±60° envelope inside saved, joint and actuator limits keep this experiment local. A cubic target ramp limits speed to 6°/s and acceleration to 30°/s². The 2 s deadline allows a small ramp and settling. Goal readback must agree with the recent command within 0.05°. A 0.5° tracking cutoff separates intervention from the stricter 0.25° completion criterion.
- With credible feedback and power, a stop decelerates the current reference at 30°/s² and fixes the resulting target. The hold is only marked measured after the settling window. A simultaneous feedback or authority failure cancels further outputs. These bounds apply to simulated commands and observations. They cannot bound gravity-driven travel.

**Next owner** — the bench operator must establish independent support against torque loss. Keep powered retries paused pending separate operator approval, fresh six-joint identity, calibration, pose, goal and fault checks, restrained stop verification and resolution of the unexplained speed readings. Never replay simulated poses on the bench. Codex can separately test motion history at new simulated poses where the load direction changes.
