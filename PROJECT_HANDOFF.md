# Project handoff

The official Figma file includes the Enterprise Fixtures frame (48:906), Dashboard (53:907), Patch (53:978), Visualizer (53:1049), Effects (53:1120), Timeline (53:1191), Show Control (53:1262), Hardware & Diagnostics (68:3, with its components in 69:3), and ten Sunday workflow states.

## Architecture

Enterprise Console owns the patch and coordinates programming and show playback. Installation Output validates fixture values and routes and shares the independent output scheduler. The USB driver registry handles adapter-specific validation and opening. Art-Net and sACN use the existing datagram transport. Keep the patch and show independent of the attached adapter.

## Hardware compatibility

| Route | Implemented | Software evidence | Physical evidence |
|---|---|---|---|
| ENTTEC DMX USB Pro 70304 | USB DMX with serial and firmware identity checks | Protocol tests and mocked serial | Pending device acceptance |
| Art-Net and sACN | Per-universe IPv4 unicast | UDP loopback | Pending device acceptance |
| DMXking ultraDMX Micro | One USB universe, device identity and reviewed serial and firmware | Mock serial identity and Widget DMX frame tests | Pending device acceptance |
| ENTTEC Pro-protocol compatibles (e.g. Eurolite USB-DMX512 PRO) | Identified by widget serial and firmware replies; use the ENTTEC driver | Mock widget tests | Pending device acceptance |
| ENTTEC DMX USB Pro Mk2 | Port 1 through the Widget Pro driver; port 2 needs ENTTEC's API key (not supported) | Mock widget tests | Pending |
| ENTTEC Open DMX USB and raw FTDI lines | Open DMX driver (host-timed), bound to the FTDI USB serial | Descriptor and mock tests | Pending |
| uDMX, Eurolite USB-DMX512 (non-PRO), DMX4ALL, Sunlite/SIUDI, Chauvet | Listed as **Unsupported** with the reason (`usb_known_devices.py`); never opened | Descriptor tests | — |

Hardware Manager (`usb_dmx.py`, `usb_dmx_families.py`, `hardware_workspace.py`) identifies the Micro and builds its route; to support another manufacturer add an interface family there (and a validated driver for output); it uses the same `port`, `case_serial` and `firmware` fields as the ENTTEC route. The driver checks DMXking manufacturer ID and Micro model ID before the reviewed serial and firmware. It sends DMX output only. [Vendor manual](https://dmxking.com/downloads/ultraDMX%20Micro%20User%20Manual%20%28EN%29.pdf) · [Identity protocol](https://wiki.openlighting.org/index.php/USB_Protocol_Extensions)

Non-serial interfaces (uDMX, SIUDI) are listed from a read-only USB enumeration: pyusb when installed, sysfs on Linux, the IOUSB registry on macOS; Windows lists serial interfaces only. Art-Net nodes are found by ArtPoll and checked every 10 s by a unicast ArtPoll while assigned; other sACN sources are found by listening to E1.31 universe discovery. sACN uses a source ID kept in the settings folder and per-universe sequence numbers.

Output reliability: the output worker paces frames against a fixed schedule and records rate, interval, jitter, late and dropped frames and write errors per route (`output_stats.py`). When a route fails the whole output stops with blackout latched, then reopens automatically once every patched universe has its route again, still in blackout (`quick_output.LiveOutput.fail/_watch`). Output OFF ends the wait. RDM discovery never opens a port that output owns.

## Acceptance traceability

| Figma area | Native entry and handler | Engine and transport | Evidence and gap |
|---|---|---|---|
| Fixtures inventory and position | fixture_console.py (layout, inspector), fixture_controls.py (Control, Attributes, DMX Map, Limits), position_presets.py (targets and aim), fixture_rename.py | Shared Programmer and patch, sampled by Installation Output | Rename across every show reference, controls on single and mixed selections, and aimed presets verified in software (test_fixtures_workspace.py). Macros (programmer macros, held fixture channels), Advanced (mounting and calibration), stage layer, Test/Identify/Home/Reset, fixture IDs, inventory paging and CSV export added; stage layers are not yet used by the Visualizer. Profile library (browse, import OFL/GDTF/QLC+/Lightkey, save) via profile_dialogs.open_profile_library; compact spacing below the page's natural height. |
| Safe frame evidence | safe_frame.py (proposal, review dialog, arming check), fixture_formats.py (defaults, inactive ranges, protected channels for OFL, QLC+, GDTF, Lightkey), installation_configuration.py | Installation Output safe frames | Verified in software (test_safe_frame.py, simulated); Lightkey 5.7.3/5.9.3 exports checked: capabilities carry no DMX defaults; the project Defaults Preset is read and recorded (angles/colour, never converted). Service-slot command conflicts need a cited source. |
| Guided fixture commissioning | fixture_commissioning.py (plans, record), fixture_commissioning_workspace.py, docs/release/PHYSICAL_ACCEPTANCE_TESTS.md | Installation Output programmer values within the review | Verified in software (test_fixture_commissioning.py, simulated). No physical run yet; requires owner authorization. |
| Show playback | Enterprise Console cue and fader handlers | Shared patch and playback mixer, sampled by Installation Output | Software regression coverage. Physical acceptance pending. |
| Output status and loss | Installation Output window and worker | USB identity or UDP transmission, safe frames and watchdog | Loopback and mock evidence. Receiver presence and physical signal loss require hardware verification. |
| Hardware & Diagnostics (68:3) | hardware_workspace.py (cards, interfaces and routes, Advanced settings), hardware_monitor.py (DMX output monitor, Fixture diagnostics) | HardwareManager, dmx_monitor.MonitorSource (transmitted frames or labelled preview), fixture_diagnostics.diagnose | Software and loopback (test_hardware_milestone.py, verify_hardware_output.py). An XLR cable fault is not visible to DMX output; only an RDM check (output off) shows fixtures that stopped answering. |
| Effects and Pixel Map | Effects and Pixel Map workspace handlers | Dynamic preview state | Physical output integration pending. |

Dedicated broadcast controls, vendor cue execution, and Home/Settings entry points for the demo and training were removed. The OBS, ProPresenter and Ableton Link adapters and the Link clock source were then deleted. Older shows with mappings under those sources still load.

The full-window stage view (`reference_dashboard.py`) hosts fixture positioning, mounting and yaw, backdrops, render quality and fullscreen. It opens from **Dashboard → Edit stage** or F12. Folding these tools into the native Dashboard and Visualizer remains open work.

Modules not imported by the console but kept on purpose: `church_demo.py` (virtual church fixture for `verify_virtual_church.py`), `soak_preview.py` and `production_enttec.py` (three-hour soak workflow), and `sign_commissioning_permit.py` (commissioning permit tool). Pure preview math and favorites live in `preview_math.py` so the show loader and engine import without Tk.

See [STATUS.md](STATUS.md) for the current state and next steps.
