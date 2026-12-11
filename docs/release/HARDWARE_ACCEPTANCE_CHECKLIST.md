# Supervised hardware acceptance checklist — 0.1.0 RC1

**Status: in progress.** Detection, identity, connection, universe assignment and RDM discovery passed on 2026-12-08 with an ENTTEC DMX USB Pro and the eight-fixture RDM rig (see `HARDWARE_VERIFICATION.md`). No DMX output has been sent to a fixture yet. Every result below must be filled in by the supervising engineer from what actually happens on the bench. Do not mark a step passed from emulated, simulated or CI results.

Run it in the app: **Hardware → Engineering tools → Supervised acceptance session…**. The session works with any interface or network node Hardware Manager has identified, captures detection evidence for each step, records your Pass / Fail / N/A with observations, and exports a JSON and Markdown record (with the hardware report). It never arms or sends output itself.

Output stays **disarmed** until the supervising engineer explicitly authorises the armed steps (section C): while a session is open and not authorised, Installation Output refuses to arm. Authorisation is accepted only after sections A and B are recorded without failures. Use one interface and one documented fixture at a time, on an isolated rig with the fixture's DMX chart at hand.

## Record

| Field | Value |
|---|---|
| Date / location | |
| Supervising engineer | |
| Operator account used (Lighting Engineer or Administrator) | |
| Computer, OS and version | |
| Pulse Lighting Pro build (installer name + SHA-256) | |
| Interface (manufacturer, model, case or USB serial, firmware) | |
| Fixture (manufacturer, model, mode, footprint, DMX address) | |
| Hardware report exported (Hardware Manager → Export hardware report…) | file name: |

Mark each step **Pass / Fail / N/A** and write what was observed.

## A. Detection (output disarmed)

| # | Step | Expected | Result | Observed |
|---|---|---|---|---|
| A1 | Plug in the interface; open Hardware. | Listed within a few seconds with port, manufacturer, model and protocol family. | | |
| A2 | Inspect identity. | Case serial and firmware match the label / vendor tool (widget interfaces); USB serial shown (raw FTDI). | | |
| A3 | Driver. | Expected driver selected automatically (see `DRIVER_COMPATIBILITY.md`); unsupported devices say so. | | |
| A4 | Connect, then Disconnect. | Connected with a heartbeat time (widget) or "Port open" (raw FTDI); Disconnect returns to Not connected. | | |
| A5 | Unplug while connected, then replug (possibly a different USB socket). | Unplugged shown; after replug the assignment follows the interface to its new port. | | |
| A6 | Art-Net / sACN only: Discover Art-Net nodes or add the receiver by IP. | Node listed with its output universes (Art-Net). | | |

## B. Configuration (output disarmed)

| # | Step | Expected | Result | Observed |
|---|---|---|---|---|
| B1 | Patch the documented fixture at its real address and mode. | Patch page shows the footprint with no conflicts. | | |
| B2 | Assign the interface (or node) to the fixture's universe. | Universe routing shows "Ready"; status bar shows the route. | | |
| B3 | RDM (only interfaces showing RDM "Supported" and RDM-capable fixtures): Discover RDM devices. | Fixture UID, model, address and footprint match the fixture menu. Unsupported interfaces must not offer discovery. | | |
| B4 | Installation Output → Configure installation. | USB/network routes come from Hardware Manager; no JSON or typed serials needed. Enter the fixture's safe values and ranges from its manual. | | |
| B5 | Show Control → Live preflight. | All checks pass except where expected. | | |

## C. Armed output — only after the supervisor authorises

Supervisor authorisation (name, time): ______________________

| # | Step | Expected | Result | Observed |
|---|---|---|---|---|
| C1 | Arm from blackout in Installation Output and confirm the route. | Armed; fixture stays dark (blackout). Hardware shows "In use by output" with a write rate. | | |
| C2 | Enable levels; raise the dimmer. | Fixture intensity follows. | | |
| C3 | Shutter / strobe channels. | Open, close and strobe as the chart says. | | |
| C4 | Pan and tilt (moving heads). | Moves to the expected positions; fine channels smooth. | | |
| C5 | Colour (wheel or RGB/CMY). | Colours match the programmer. | | |
| C6 | Gobo and prism, where the fixture has them. | Correct slots and rotation. | | |
| C7 | Cue playback: GO through 3+ cues with fades. | Cues and fades reproduced. | | |
| C8 | Emergency BLACKOUT. | Immediate blackout of the fixture. | | |
| C9 | Signal loss: unplug the interface (or the node's network cable). | Output fault shown, GO paused, Show Control banner "physical output unknown"; fixture behaves per its own DMX-loss setting. | | |
| C10 | Recovery: reconnect. | Output stays disarmed; re-arm required in Installation Output. Re-arm from blackout and resume. | | |
| C11 | Disarm. | Output stops; Hardware returns the port. | | |

## R. RDM multi-fixture rig — individual and group control

The acceptance rig is the **eight RDM fixtures discovered on 2026-12-08**: 19-channel footprint, personality 1 of 2, universe 8 on the ENTTEC DMX USB Pro, addresses 1, 20, 39, 58, 77, 96, 115 and 134. The steps apply to any RDM rig; nothing in Pulse is specific to this fixture model. Run section C on one fixture first, then this section with all of them.

| # | Step | Expected | Result | Observed |
|---|---|---|---|---|
| R1 | Write the fixture profile from the **manufacturer's 19-channel chart** for the active personality. Use the standard attribute names (Dimmer, Pan, PanFine, Tilt, TiltFine, MovementSpeed, Strobe, Shutter, Red, Green, Blue, White, Zoom…); give every other channel its own name. | Profile validates; footprint 19. | | |
| R2 | Hardware → Discover RDM devices, then **Import into patch…**. Choose the profile for one fixture and keep *Use it automatically…* ticked. | All fixtures show *Ready* with *RDM identity*; no conflicts; universe taken from the interface. | | |
| R3 | Group *Wash* (or similar) → **Import selected into patch**. | All fixtures patched at their discovered addresses in one group; blackout on. | | |
| R4 | Patch → **Review RDM channel mapping**. On each fixture's display check mode/personality and address; check the chart against the manual. Confirm. | Installation Output refused before confirmation; all confirmed afterwards. | | |
| R5 | Installation Output → Configure. Review the first fixture (safe frame from the manual, ranges), then apply the same review to the identical fixtures. | One review covers all identical fixtures; routes from Hardware Manager. | | |
| R6 | Home pan/tilt inside the reviewed ranges, then arm from blackout (supervisor authorised). | Armed; all fixtures dark. | | |
| R7 | **Individual:** select one fixture; raise its dimmer and change its colour. | Only that fixture responds. | | |
| R8 | **Group:** select the group; dimmer, colour (RGBW), zoom, pan/tilt. | All fixtures respond together; positions match the Visualizer. | | |
| R9 | **Effects:** movement (circle), colour (rainbow) and intensity (pulse), with spread. | Effects run on the fixtures and match the Visualizer; tilt stays inside its review. | | |
| R10 | **Scenes:** store two looks, GO between them with a fade. | Looks recalled on all fixtures with the fade. | | |
| R11 | **BLACKOUT** with effects running. | Immediate blackout of every fixture. | | |
| R12 | Unplug the interface while armed, then replug. | Fault shown, GO paused, no automatic re-arm (as C9–C10). | | |

The same sequence is rehearsed in software by `verify_rdm_rig.py` with simulated hardware and a test channel layout. That rehearsal is not physical evidence.

### R — remaining steps for the next rig session (state on 2026-12-09)

Done on the rig: discovery, import of all eight (universe 1, addresses 1–134), mappings confirmed, Installation Output reviewed, armed at safe frames, dimmer and light on fixture 1. The colour test showed the Lightkey chart's colours one channel off; correct it first (step 0). Record each result in `HARDWARE_VERIFICATION.md`.

Before starting: sign in as Administrator or Lighting Engineer (sign-ins lapse after 15 minutes without activity; an armed session then disarms at safe frames and says so). Keep a hand near **BLACKOUT**.

| # | Do | Look for |
|---|---|---|
| 0 | Output disarmed. Patch → **Review RDM channel mapping** → select fixture 1 → **Correct channel mapping…**: ch 8 *No function*, ch 9 *Red*, ch 10 *Green*, ch 11 *Blue*; save, apply to all 8. Confirm all 8 again. Installation Output → Configure again (leave White out). | All 8 corrected at unchanged addresses; review lists 8 confirmed. |
| 1 | Arm, enable levels. Programmer: fixture **001.001** only, Dimmer 25 %. Exact DMX values: Red 255 alone, then Green alone, then Blue alone (others 0). | Red, green, blue in that order. Stop if not. |
| 2 | Same fixture: Position pad, small drag right, then small drag up. | Pan turns, then tilt; smooth; stays inside the reviewed tilt range. Note which way "right" and "up" move the head. |
| 3 | Zoom dial up and down; Movement speed dial. | Beam widens/narrows; movement slows/speeds. |
| 4 | Select group **RDM** (all 8). Dimmer 25 %, one colour, small pan/tilt move. | All 8 respond together and match the Visualizer. |
| 5 | Effects: circle (movement), rainbow (colour), pulse (intensity), each with spread. | Runs on all 8, matches the Visualizer, tilt never leaves its range. |
| 6 | Store two looks as cues; GO between them with a fade. | Both looks recalled on all 8 with the fade. |
| 7 | With an effect running, press **BLACKOUT**. | All 8 dark at once; Installation Output disarms (BLACKOUT always disarms it). |
| 8 | Arm again from blackout. Armed, unplug the ENTTEC USB; replug. | Fault shown, GO paused; output stays disarmed until you arm again. |
| 9 | Disarm. | Output stops; Hardware returns the port. |

Not established and not driven: channel 8's function, a white channel, the fixture's own effect, background and reset channels (held at their safe values).

## D. Sign-off

| Item | |
|---|---|
| All required steps passed | Yes / No |
| Defects found (with hardware report file) | |
| Supervisor signature | |
