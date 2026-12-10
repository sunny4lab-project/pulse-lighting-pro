# Hardware verification

### ENTTEC candidate identity and acceptance record

In **Network Center → Find USB interfaces**, record the port, manufacturer, description and USB serial from the arming dialog. Compare them with the operating-system USB enumeration and the label on the intended interface. Unplug and reconnect that unit and confirm the same serial and the newly assigned port, if it changed. An FTDI match is only an interface candidate. Stop if two candidates cannot be distinguished.

Start with a DMX analyzer or verified single-channel dimmer on an isolated cable. Patch one documented slot and confirm startup zero before pressing **Enable isolated test levels**. Record the analyzer slot, start code, observed refresh intervals, blackout behavior, and whether the receiver holds any level during USB or DMX loss. Return to zero and disconnect the bench after each test. Repeat after reconnecting to prove a fresh manual arm is required. Record the app build, device serial, operator and date with the trace.

A moving head must pass the separate [isolated moving-head acceptance](#isolated-moving-head-acceptance) gate on a controller and fixture profile approved for its actual personality. Pulse's dimmer-only bench is unsuitable for that test.

All procedures below are pending. Software simulation is recorded in the automated test suite. Use isolated equipment, an independent physical disconnect, a DMX analyzer, and manufacturer-verified personalities. Begin disarmed and with blackout active. Never scan unknown fixture channels or test on a live rig.

| Test | Required equipment | Procedure | Expected result |
| --- | --- | --- | --- |
| ENTTEC enumeration and identity | ENTTEC DMX USB Pro, USB cable, Windows/macOS/Linux hosts | Enumerate before connection, after connection, and after unplugging. Compare identity and serial with the device. | Candidate appears only while present. A USB identity is not a fixture identity. |
| USB frame, blackout, and shutdown | ENTTEC USB Pro, isolated verified single-channel dimmer, DMX analyzer, disconnect | Arm from blackout. Vary the bench dimmer, engage blackout, then disconnect and exit. Capture frames. | Output starts at zero, matches the intended slot, and attempts a zero frame on shutdown. Other slots stay zero. |
| USB fault and reconnect | Same USB bench and analyzer | Disconnect while outputting, reconnect, and repeat with the GUI stalled. Try explicit reconnection only after blackout. | Fault is visible, no automatic rearm occurs, and the watchdog attempts zero while the interface still accepts writes. Document what the receiver holds after physical link loss. |
| Active RDM and collisions | RDM-capable interface and at least two addressed responders, including adjacent UIDs if available | Discover repeatedly with one then several units. Compare UID, model, personality, footprint and address against a reference controller. Include timeout and disconnect cases. | Correct responders are returned without duplicates, mutes are cleared, and unanswered queries never become inferred identities. |
| Non-RDM identification | Unbranded/non-RDM fixture, manual or verified channel chart, isolated rig | Record display mode and footprint, narrow candidates, confirm the detailed mapping from evidence, and test one known safe channel at a time only under an approved physical procedure. | No identity or channel assignment is inferred from ordinary DMX. Conflicts remain unresolved until verified. |
| Art-Net and sACN | Isolated network, supported nodes, packet capture, analyzer, verified dimmer | Verify universe and slot mapping, sequence, loss behavior, receiver timeouts and reconnect on each protocol. Exercise sparse and multiple universes. | Captured and received slots match the patch. Output does not automatically arm after a fault. Receiver loss behavior is recorded. |
| Moving-head safety and calibration | Verified fixtures and profiles, clear movement area, analyzer, disconnect | Check shutter/dimmer safe states, coarse/fine travel, orientation, pan/tilt limits and blackout before any shared operation. | Observed movement and shutter behavior stay inside verified limits. Unrestricted physical operation stays gated. |
| Audio and Dante | Supported audio interface, known test signal, Dante Virtual Soundcard where applicable | Measure clipping, latency, tempo and onset behavior, disconnect and device selection with repeatable audio signals. | Capture and recovery are observable. Manual override remains available during failure. |
| Surfaces and timing | Stream Deck 7.6+, Companion host, ATEM switcher, WING or MIDI interface, Ableton Live, phone/tablet, managed network, analyzer | Test the native Stream Deck installer, Companion ATEM program events, Ableton notes/program changes/faders, WING MIDI and audio, MIDI timecode, and role-scoped pairing over a trusted HTTPS certificate. Repeat with a device disconnect and sustained UI load. | Only mapped preview cues fire. Permissions and blackout survive reconnect, and measured timing and loss are documented. |
| Installation and launch | Windows x64, macOS Apple Silicon and Intel where supported, Ubuntu x64 | Install or mount the distribution, launch, smoke-test preview, close, and remove. Confirm signing and notarization separately from build success. | App starts disarmed and closes cleanly. Platform and signature status are recorded. |


## Physical verification record

Entries below come from tests on real equipment. Simulated and loopback results are kept separately in the automated test suite and are not repeated here.

### 2026-12-08 · ENTTEC DMX USB Pro on macOS · identity, connection and RDM discovery

| Item | Recorded |
| --- | --- |
| Date | 2026-12-08, evening (America/Chicago) |
| Operator | Project owner, signed in as the Pulse Administrator |
| Host | macOS (Mac model and macOS version not recorded) |
| Application build | `9d061cf` (branch `fix/rdm-physical-read-deadline`, CI run 48212261715, unsigned), merged as `045a7e4`. The earlier identity and connection steps used the RC1 universal DMG built from `c4465b8` |
| Interface | ENTTEC DMX USB Pro · Widget Pro protocol · USB ID 0403:6001 · USB serial EN489643 · case serial 02309643 · firmware 2.4 |
| Port | `/dev/cu.usbserial-EN489643` |
| Physical output | Disarmed throughout. No DMX levels were sent to fixtures |

| Step | Result | Status |
| --- | --- | --- |
| USB enumeration | Interface listed with USB ID and USB serial before any connection | **Physically verified** |
| First identity probe | `[Errno 16] Resource busy`: another program held the port. Cleared once the port was released; Pulse itself was confirmed to close its handles | Environment issue, resolved |
| Identity | Firmware 2.4 and case serial 02309643 read from the interface; ENTTEC driver selected automatically; RDM reported as supported (firmware 2.4, discovery and GET only) | **Physically verified** |
| Operator permission | Connect refused until a Pulse operator account was created and signed in, as designed | **Physically verified** |
| Connect and heartbeat | Connected, read-only heartbeat answered at 17 ms | **Physically verified** |
| Universe assignment | Interface assigned to universe 8 | **Physically verified** |
| RDM discovery, RC1 build `c4465b8` | Failed: "No ENTTEC widget reply for label 3". Cause: the reply deadline and the serial read timeout were equal, so replies were discarded unparsed. Fixed in `9d061cf` with a regression test using real serial read timing | Defect found physically, fixed |
| RDM discovery, build `9d061cf` | **PASSED.** "8 RDM devices found at 20:27:28". Device information was read from each responder | **Physically verified** |

The operator reports RDM manufacturer ID `009B` and model ID `0001` for these fixtures. **RDM channel report, 2026-12-08 23:35 (build `0057109`, fixture 009B:0AFE8196, software 13.00.00):** *Read channels from fixture (RDM)* on the physical fixture returned:

| Parameter | Result |
| --- | --- |
| SUPPORTED_PARAMETERS | Supported: 0x0080, 0x0081, 0x0082, 0x00E0, 0x00E1, 0x0121, 0x0400, 0x0600, 0x0601 (model description, manufacturer label, device label, personality, personality description, SLOT_DESCRIPTION, lamp hours, pan invert, tilt invert) |
| DEVICE_MODEL_DESCRIPTION | Supported: "LED WASH" |
| DMX_PERSONALITY_DESCRIPTION | Supported: 1 = "19CH" (19 channels, active), 2 = "47CH" (47 channels) |
| PRODUCT_DETAIL_ID_LIST | Not supported (not listed) |
| SLOT_INFO | Not supported (not listed) |
| DEFAULT_SLOT_VALUE | Not supported (not listed) |
| SLOT_DESCRIPTION | Listed as supported; not queried by that build because it waited for SLOT_INFO's slot list |

**Physically verified:** the fixtures do not declare channel functions (no SLOT_INFO), so a profile cannot be built automatically. Pan and tilt invert support confirms moving heads. **SLOT_DESCRIPTION, 2026-12-08 23:48 (build `c03ff5e`, same fixture):** the fixture answered SLOT_DESCRIPTION for all 19 channels, but none of the answers contained a usable name. That build mislabelled this as "19 of 19 channels named"; the next build counts answered and named separately and shows the raw reply bytes for inspection. **Physically verified: these fixtures cannot be identified channel by channel over RDM.** The profile must come from the manufacturer's DMX chart.

Library search (2026-12-08): of the bundled Open Fixture Library and QLC+ definitions, only the Clay Paky A.LEDA Wash K5 has both a 19- and a 47-channel mode, and it has four modes (19, 30, 40, 47) where this fixture reports two; it is not this fixture and its layout must not be used. No definition carries RDM manufacturer ID 009B.

**Operator's Lightkey project (2026-12-09 00:00, "Ruach to Hybrid PCL COLOR PICKER V2"):** universe 2 of the project patches MH25–MH32 at addresses 1, 20, 39, 58, 77, 96, 115 and 134 — the eight addresses RDM discovered on this rig — with the Lightkey profile "Betopper Mini 7x40W RGBW 4in1 Bee Eye LED Moving Head Light LM0740D copy", 19-channel mode: 1 Pan, 2 Pan fine, 3 Tilt, 4 Tilt fine, 5 Pan/tilt speed, 6 Zoom, 7 Intensity, 8 Red, 9 Green, 10 Blue, 11 Cool white, 12 Linear CTO, 13 Static Effect, 14 Dynamic Effect, 15 Effect Speed, 16–18 Background R/G/B, 19 Reset. That profile's second mode has 51 channels, while the fixtures report "47CH" as their second personality, so the profile is not an exact match for this firmware; only its 19-channel mode is relevant. This is the operator's own working show data, not the manufacturer's chart: **the mapping must still be confirmed on the fixtures** (Patch → Review RDM channel mapping) before physical output.

**Patched and confirmed, 2026-12-09 00:43–00:46 (build `ae474c7`+, PR #16):** the eight fixtures were imported from RDM with that 19-channel profile (from the Lightkey project), patched on Pulse universe 1 at 001–019, 020–038, 039–057, 058–076, 077–095, 096–114, 115–133 and 134–152 with no address conflicts, and all eight channel mappings were confirmed by operator "sunny" in Review RDM channel mapping. No DMX had been sent to the fixtures at that point.

**First physical DMX output, 2026-12-09 01:10 (operator "sunny", supervised):** Installation Output configured from the Hardware Manager route (ENTTEC DMX USB Pro, universe 1) with one review shared by the eight identical fixtures: safe frame `128,0,128,0,0,…,0` (pan/tilt centre, everything else 0), Pan 0–65535, Tilt 8192–57343, transmitted attributes Dimmer, Pan, Tilt, Red, Green, Blue, White, Zoom, MovementSpeed (0–255). The first arm attempt was refused with "Tilt is outside the reviewed range" (programmer tilt 0 after import), as designed; after centring pan/tilt in the Programmer, **Arm at safe frame** succeeded. **Physically verified: all eight heads moved to the centre position and stayed dark.**

**Individual control, 2026-12-09 01:26:** levels enabled; in the Programmer only fixture 001.001 was selected, White set to about 50 % and Dimmer to about 25 %. **Physically verified: fixture 1 lit white at a low level** (operator report). Colour channels, movement, group control, effects, scenes, blackout and USB loss are still to be tested (checklist section R). Neither bundled library (Open Fixture Library, QLC+) contains this manufacturer, so the rig needs a custom profile written from the manufacturer's 19-channel chart.

RDM responders captured in the operator's screenshot (4 of the 8 rows were visible; the list holds 4 rows without scrolling):

| UID | Manufacturer | Model | Address | Footprint | Personality | Software |
| --- | --- | --- | --- | --- | --- | --- |
| 009B:B43C2796 | Jiawei | LED WASH | 020 | 19 | 1/2 | 13.00.00 |
| 009B:B69C457B | Jiawei | LED WASH | 058 | 19 | 1/2 | 13.00.00 |
| 009B:D8BC419F | Jiawei | LED WASH | 001 | 19 | 1/2 | 13.00.00 |
| 009B:E1547966 | Jiawei | LED WASH | 096 | 19 | 1/2 | 13.00.00 |

The other four, captured at 21:25 in the *Import RDM fixtures* screen (build `456bf9c` of PR #16), all Jiawei LED WASH, 19 channels, personality 1/2:

| UID | Address |
| --- | --- |
| 009B:6DBA5CCB | 039 |
| 009B:1EADFCD4 | 077 |
| 009B:2AA32BA9 | 115 |
| 009B:0AFE8196 | 134 |

At 21:31 a further scan listed only 6 of the 8 (077 and 134 missing), and the import screen reported that the interface had no universe assigned. Across the session, scans of the same unchanged rig found 8, 0, 0, 8, 8 and 6 fixtures. Analysis of the discovery code found that a collided discovery reply that did not begin with the RDM preamble, or that the widget flagged as corrupted, was treated as silence (or ended the scan), skipping every fixture in that branch. PR #16 now treats any reply as a collision, as E1.20 requires, and repeats discovery until a pass finds nothing new. **Pending physical retest.** At 22:28 the operator reported that discovery took longer with that change and again found nothing while the interface was connected. Discovery now always runs on a freshly opened port (a connected interface is released and reconnected), asks each branch once with a shorter reply window (lost replies are caught by the next pass), and runs automatically once when an RDM-capable interface appears. At 22:42 automatic discovery reported "0 RDM devices found (1 pass · 3 branch queries, 1 collision, 2 silent)": the whole range answered, but no reply to either half arrived within the shortened 60 ms window. The window is back to 120 ms (the value that found all eight), stale input is discarded before each branch, and a pass that hears responders but resolves none is repeated (up to four passes). The interface showed no universe assignment at 22:42; no code path removes one except *Clear*.

Review against the physically verified PR #15 (22:50): the discovery exchange is back to PR #15's behaviour (wait for the widget's label-5 reply for up to 120 ms, two requests per branch); retained additions are any reply counting as a collision (E1.20), repeated passes, a fresh port per scan, a retried first query after opening, and keeping fixtures already found when a scan is interrupted or misses some. A simulated line whose replies arrive 80 ms late reproduces the 22:42 result with a 60 ms window (0 found, 1 pass) and finds all eight with 120 ms. Pending physical retest.

The complete rig: eight fixtures on universe 8 at 001, 020, 039, 058, 077, 096, 115 and 134, spaced exactly 19 apart with no overlaps. The import screen listed all eight with 0 address conflicts and *Needs a verified profile* for each, as designed.

**Repeat session, 2026-12-08 21:11–21:18 (build `ab439f0`, PR #16):** with the interface **connected** (heartbeat 3 ms), two discoveries reported "0 RDM devices found" with no error. After **Disconnect**, discovery found all 8 again; the visible rows (001, 020, 058, 096) matched the first scan exactly. Cause not yet identified; workaround: disconnect before discovering. The *Import into patch…* button stayed disabled after start-up (software defect, fixed in PR #16).

**Colour channel test, 2026-12-09 01:43 (fixture 001.001, armed, Dimmer about 25%, one colour channel at 255 at a time, the others at 0, via Exact DMX values):** the confirmed profile (taken from a user-made Lightkey profile) is **wrong for the colour channels**. Observed: profile Red (channel 8) → no visible change; profile Green (channel 9) → red; profile Blue (channel 10) → green; profile White (channel 11) → blue; all four at 0 → fixture dark. Physically established for this firmware in the 19CH personality: **channel 9 = red, 10 = green, 11 = blue**. Channel 8's function and the white channel (if any) are not established; they are not assumed. The channels outside 7–11 (including pan and tilt) are not physically verified yet either, since the Lightkey profile has now been shown to be unreliable for this firmware.

**Software follow-up to the colour test (2026-12-09, simulated, not physical):** the operator's Lightkey project was re-read: its 19-channel chart does place red, green, blue and cool white on channels 8–11, so the import read it correctly and the difference is between that chart and the fixtures. Pulse addresses DMX slots as start address + channel − 1 (checked against the ENTTEC label-6 frame), so the offset is not introduced by the output path. The review now offers *Correct channel mapping…* for all eight fixtures. `verify_rdm_rig.py --profile` passed in simulation with the Lightkey chart and with the colour-corrected chart (channel 8 no function, 9/10/11 red/green/blue, no white); neither is a physical result.

**Not yet verified on this rig:** a comparison of the RDM results with a reference controller; repeated discovery with collisions, timeouts and disconnects; the fixtures' channel mapping; any DMX output, including arming, levels, effects, strobe, blackout, and USB or DMX loss. Those rows of the procedure table above stay pending.

## External synchronization and audio

| Equipment | Procedure | Expected result | Status |
| --- | --- | --- | --- |
| SMPTE LTC generator and multichannel interface | Route LTC and program audio to separate channels. Exercise 24, 25, 29.97 drop and 30 fps, remove and reconnect the signal, and cross a drop-frame minute boundary. | Timecode locks at the configured rate, cue progression pauses on loss and re-anchors on the recovered frame without replaying missed cues. Program meters ignore the dedicated LTC channel when routed accordingly. | Pending physical capture |
| MIDI clock/MTC controller and supported interface | Run tempo and timecode, introduce a rate change, disconnect and reopen the input. Learn a CC and sweep it at both endpoints in preview. | Clock recovers, stale timecode is rejected, fader reaches its mapped values and DMX remains disarmed. | Pending physical controller |
## Isolated moving-head acceptance

**Sunday gate:** Approve a moving head for live use only after recording its exact model, fixture firmware, manufacturer's channel chart, selected personality, footprint, start address, and observed behavior on the isolated rig. The USB bench deliberately rejects moving heads. Start by validating the ENTTEC against a DMX analyzer. Any multi-attribute fixture check needs a controller and mapping approved for that personality. A zero DMX frame alone does not establish safe behavior for an unknown fixture.

1. Reserve the ENTTEC DMX USB Pro, known-good USB and DMX cables, a rated DMX terminator, an analyzer, and one moving head. Clear the movement and beam area and arrange an accessible fixture power disconnect. Keep the test rig physically isolated from the house DMX.
2. With only the analyzer connected, confirm the expected USB device appears and disappears with plug and unplug. Start with the app disarmed and preview blackout on. Use a verified single-channel analyzer patch to check the intended start address, valid 512-slot frames with start code zero, periodic transmission, and no activity on the other slots. Apply blackout while sending a nonzero level, then confirm zero takes priority after any transmission already in progress.
3. With the analyzer still attached, unplug USB while output is active. Confirm the software reports a fault and stops the session. Check whether the interface or receiver holds the last look. Reconnect with blackout enabled and confirm there is no automatic rearm. Verify that a new explicitly confirmed session starts at zero.
4. Compare the moving head's existing address and mode to the manufacturer's chart. Observe the controller's output on the analyzer before connecting the fixture. Verify dimmer and shutter safe values, coarse and fine movement, physical pan/tilt limits, zoom and gobo ranges, and reserved reset or lamp commands. Stop if the controller cannot express the required safe values or excludes required channels.
5. Once the mapping and safe startup frame are verified, connect only the isolated fixture. Test shutter closed first, then a low dimmer level and limited pan/tilt. Verify safe behavior on blackout, loss of DMX, power interruption and shutdown. Record the actual fixture response and analyzer trace for each step before authorizing wider use.

