# Physical output status

## Locally reviewed Installation Output

**Hardware → Hardware Manager** finds USB DMX interfaces automatically. Interfaces are recognised by protocol family (`usb_dmx_families.py`), not by one manufacturer: DMXking widgets, the Widget Pro protocol used by ENTTEC and other manufacturers, and raw FTDI interfaces. Interfaces whose USB descriptor names a family with a query protocol are identified with read-only queries that report the case serial and firmware; other FTDI or serial devices are listed and probed only on request. Each interface shows its manufacturer, model, protocol family, the validated driver selected automatically (the operator can change it), RDM capability and communication status. Where the family supports RDM (Widget Pro firmware 2.4), **Discover RDM devices** lists the responders on that line with UID, manufacturer, model, address, footprint, personality and software, using discovery and GET requests only. Sign in as an Administrator or Lighting Engineer to choose a driver, assign the interface to a universe, or connect it for a read-only heartbeat. Assignments are kept in the operator settings folder and follow the interface's case serial to whichever port it is plugged into. No JSON preparation is needed.

**Installation Output** (button in Hardware Manager) arms the accepted installation. Keep external preview integrations and other physical sessions disconnected and choose **Configure installation** to enter the reviewed fixture limits and safe slot values. USB routes are taken from the Hardware Manager assignments, using the serial and firmware each interface reported; universes without a USB interface can use an explicit Art-Net or sACN receiver. Importing and exporting a JSON configuration remains available but is optional. The last reviewed configuration is remembered and offered again only if it still exactly matches the current patch, with USB ports updated to where each case serial is plugged in now. Restoring never arms output: arming from blackout and route confirmation are still required, and Hardware Manager releases the ports before output opens them. Arm while blacked out, then explicitly enable levels. The separate signed commissioning workflow remains available for supervised tests.

The configuration contains `fixtures` and `routes`. Each fixture record contains `entry` (the fixture name, universe, address, group, documented profile, safe slot bytes, movement limits and shutter/strobe limits in the commissioning guide), `chart` (the manual or chart reference), and `ranges` (transmitted attribute names and their reviewed inclusive bounds). Every fixture must exactly match the active patch. Map each patched universe number, as a JSON string, to one route. Use `{"protocol":"ENTTEC","port":"COM…","case_serial":"…","firmware":"…"}` for a documented ENTTEC 70304 or `{"protocol":"Art-Net","host":"…"}` / `{"protocol":"sACN","host":"…"}` for an explicit IPv4 unicast receiver. For USB routes Hardware Manager fills these fields from what the interface reports. Virtual fixture profiles are unsuitable for this route.

The worker sends full 512-slot frames at a nominal 25 Hz, starts at reviewed safe values, faults on a missed heartbeat or write failure, and attempts the safe frame before shutting down. USB routes check the widget serial and firmware reported by the device. UDP sends provide host-side evidence only. They cannot establish whether a receiver is present or confirm receiver behavior on signal loss. After a fault or blackout a fresh arm is required.

| Restriction | Disposition and reason |
|---|---|
| One fixture per physical session | Removed for Installation Output. Keep one fixture for the separate commissioning scope, whose earlier requirements deliberately isolated an individual test. |
| Signed permit for ordinary operation | Installation Output uses an authenticated local engineer or administrator and local data. The earlier requirement applied to supervised commissioning. Signing remains on that independent test route only. |
| Fixture quantities and vendors | No hard fixture-count or manufacturer list. The documented patch must fit address space and routed universes. One universe per ENTTEC 70304 reflects the widget's single DMX port. |
| Channel values, patch and unsafe startup | Explicit documented bounds and frozen patch identity protect against invalid addresses, unintended movement or service commands. A range violation faults instead of changing the requested value silently. |
| Service, strobe and automated physical effects | Reset/lamp/service slots stay at reviewed fixed values. Strobe, movement effect overlays, Pixel Map playback, AI/Follow Music and remote control remain disconnected from physical installation output pending dedicated command and safety integration. |
| Network mode | Unicast, one route per universe in this build. Multicast, broadcast, redundant routes and receiver feedback remain unimplemented. |
| Precision | Pan and tilt use coarse/fine output where mapped. Mixed dimmer playback uses the shared 8-bit mixer, expanded to both slots on a fine dimmer profile. |

Installation Output streams direct fixture and group programming, applied palettes and favorites, recalled scenes and cue fades, and mixed executor intensity with the grand master. While Installation Output is armed, both stage views read the last frames successfully written by the host. Receiver behavior still requires physical verification. Preview-only effects are suppressed during that session. Real hardware and production acceptance are pending.

## Earlier commissioning checkpoint

| Feature | Current route |
|---|---|
| ENTTEC 70304 USB serial and 512 slots | Physical route for the existing one-channel bench and separate signed single-fixture commissioning. Host writes and an analyzer have distinct evidence. |
| Programmer and master | Shared programmer values may be sent as individual confirmed commissioning pulses. Exact fixture and patch match, approved range, role, adapter and permit are enforced. |
| RDM identity, personality, firmware, addresses and sensors | Hardware Manager discovery (discovery and GET only) on interfaces whose family supports RDM, plus the signed GET-only commissioning path on reviewed firmware 2.4. Fixture Intelligence still offers an independent virtual workflow. Physical results require actual equipment. |
| Non-RDM profile and bulk configuration | Software patching uses documented chart data. No probing of unknown fixtures. |
| Art-Net and sACN | UDP packet writer exists. Installed application exposes simulated receivers and no accepted production network route. |
| USB multi-fixture / multi-interface | Reviewed scheduler and mock routing exist. Physical commissioning is one adapter and one fixture. Production routing remains disconnected. |
| Groups, colors, palettes, favorites, scenes, cue stacks, executors | Shared preview state and disarmed operation. Continuous physical playback remains disconnected. |
| Movement effects, curves, Pixel Map | Shared preview and saved dynamic cues. Physical automation remains disabled. Pixel Map still maps one cell per fixture. |
| AI Director, Follow Music and remote control | Preview and training routes. Physical automation and remote hardware commands remain disabled. |
| Blackout | Preview blackout, independent dimmer bench shutdown, and commissioning safe frame and disarm. Equipment behavior under lost signal requires analyzer evidence. |
| Visualizer | Draws shared programmer and playback state. It does not measure fixture position or show physical feedback. |

Simulation, isolated commissioning and Live Production have separate acceptance scopes. Live Production is not available in this build. Refer to the [commissioning guide](HARDWARE_COMMISSIONING.md) for pre-test approval without a completed production acceptance.
