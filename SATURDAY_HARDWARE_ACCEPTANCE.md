# Saturday hardware acceptance · December 5, 2026

**GO to rehearse with Pulse disarmed and to conduct a supervised isolated USB bench test. NO-GO for moving-head or production network output from this build.** A successful bench test does not enable the simulated multi-attribute scheduler or authorize a moving head.

## Bring to the test

- The exact preview installer and a backed-up service show.
- The actual ENTTEC DMX USB Pro and its USB cable.
- An isolated DMX analyzer or a documented single-channel dimmer, appropriate DMX cables and a terminator.
- An independent physical disconnect, an approved lighting controller, and one supervised operator.
- For the separate moving-head gate, the fixture's exact model, firmware, manufacturer channel chart, selected DMX personality and a clear travel area.

## Run the gates in order

| Gate | Test and record | Pass condition |
| --- | --- | --- |
| Disarmed startup | Open the prepared show and then an autosave after restarting. Verify cue assignment and blackout. | Pulse says DISARMED and restoring a show never enables output. |
| Interface identity | Open Network Center and choose Find USB interfaces. Match the candidate port, manufacturer and USB serial to the actual unit. Unplug and reconnect to confirm that it is the same unit. | The device is unambiguous. A generic FTDI candidate alone is insufficient. |
| Isolated dimmer or analyzer | Connect only the isolated analyzer or verified dimmer. Patch the documented single-channel slot, connect from blackout and observe startup zero. Enable test levels explicitly, ramp up and back down, then black out. | The intended slot changes and every other slot stays zero. Capture start code, slot count and frame spacing, including jitter during GUI activity. |
| Loss and rearm | While observing the analyzer, unplug USB, observe the receiver's actual state and reconnect. Ask the technician to arm a fresh session. Test shutdown while still connected and record the final trace. | No automatic rearm. Behavior on signal loss is recorded. Safe shutdown is validated only while the interface can still transmit. |
| Separate isolated moving-head acceptance | Use the approved controller. Confirm personality, full footprint, address, coarse/fine order and every slot's documented safe state. Check shutter, strobe, dimmer and safe pan/tilt range. Test blackout, loss of signal, reconnect and power cycle inside the cleared area. | No unintended movement, light or strobe. Capture evidence for the exact fixture and personality. **Pulse's dimmer-only bench must not be used for this gate.** |
| Full installation | On the approved controller, verify each fixture, addresses, groups and network routing. Test supervision, loss and the independent physical disconnect. | No address conflicts or unexplained signals. The approved controller remains in charge. |
| Service rehearsal | Run the complete cue order and transitions. Rehearse without audio input, recover from a backup, and practice returning control to the house operator. | Volunteers can finish the service using the approved lighting controller even if Pulse is unavailable. |

## Evidence before any later production enablement

Record build SHA, date, operator, interface serial, fixture personality, address, expected state, observed state and analyzer capture for each test. Keep the evidence with the show log.

The software-side packet exerciser must pass profile validation, address conflict detection, byte encoding, per-fixture safe states, startup blackout, watchdog, disconnect and explicit reset tests. Its only outputs are in-memory USB packets and simulated network receivers. The app exposes no production arm route.

A future physical release needs a reviewed, separate production transport gate and the above physical evidence for the specific deployment. The operator must then arm explicitly. In this preview, keep Pulse disarmed during the service and fall back to the existing approved lighting controller.
The separate ENTTEC multi-interface acceptance path accepts memory captures only. Its host-write counts and safe-state attempts are software evidence. Before the isolated dimmer/analyzer procedure, use **Network Center → Local operator accounts** to create and sign in as an Administrator or Lighting Engineer. Locking or expiration stops the bench session and requires reconnecting with explicit confirmation. Live moving heads require separate engineering review and fixture acceptance.
