# Supervised hardware acceptance checklist — 0.1.0 RC1

**Status: not yet performed.** No physical DMX interface or fixture has been tested. Every result below must be filled in by the supervising engineer from what actually happens on the bench. Do not mark a step passed from emulated, simulated or CI results.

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

## D. Sign-off

| Item | |
|---|---|
| All required steps passed | Yes / No |
| Defects found (with hardware report file) | |
| Supervisor signature | |
