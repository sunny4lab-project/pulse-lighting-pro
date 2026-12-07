# Physical output status

## Locally reviewed Installation Output

**Network Center → Installation Output** connects an accepted physical installation. Sign in as an Administrator or Lighting Engineer, keep external preview integrations and other physical sessions disconnected, and choose **Configure installation** to enter the reviewed fixture limits, safe slot values and per-universe routes. An existing JSON configuration can also be imported, and the current one exported. The last reviewed configuration is remembered in the operator settings folder and offered again when Installation Output opens, but only if it still exactly matches the current patch. Restoring never arms output: arming from blackout and route confirmation are still required. Arm while blacked out, then explicitly enable levels. No external signing key or developer approval is required for this route. The separate signed commissioning workflow remains available for supervised tests.

The configuration contains `fixtures` and `routes`. Each fixture record contains `entry` (the fixture name, universe, address, group, documented profile, safe slot bytes, movement limits and shutter/strobe limits in the commissioning guide), `chart` (the manual or chart reference), and `ranges` (transmitted attribute names and their reviewed inclusive bounds). Every fixture must exactly match the active patch. Map each patched universe number, as a JSON string, to one route. Use `{"protocol":"ENTTEC","port":"COM…","case_serial":"…","firmware":"…"}` for a documented ENTTEC 70304 or `{"protocol":"Art-Net","host":"…"}` / `{"protocol":"sACN","host":"…"}` for an explicit IPv4 unicast receiver. Fill these fields from actual hardware and documentation. Virtual fixture profiles are unsuitable for this route.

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
| RDM identity, personality, firmware, addresses and sensors | Physical GET-only commissioning on reviewed firmware 2.4. Fixture Intelligence still offers an independent virtual workflow. Physical results require actual equipment. |
| Non-RDM profile and bulk configuration | Software patching uses documented chart data. No probing of unknown fixtures. |
| Art-Net and sACN | UDP packet writer exists. Installed application exposes simulated receivers and no accepted production network route. |
| USB multi-fixture / multi-interface | Reviewed scheduler and mock routing exist. Physical commissioning is one adapter and one fixture. Production routing remains disconnected. |
| Groups, colors, palettes, favorites, scenes, cue stacks, executors | Shared preview state and disarmed operation. Continuous physical playback remains disconnected. |
| Movement effects, curves, Pixel Map | Shared preview and saved dynamic cues. Physical automation remains disabled. Pixel Map still maps one cell per fixture. |
| AI Director, Follow Music and remote control | Preview and training routes. Physical automation and remote hardware commands remain disabled. |
| Blackout | Preview blackout, independent dimmer bench shutdown, and commissioning safe frame and disarm. Equipment behavior under lost signal requires analyzer evidence. |
| Visualizer | Draws shared programmer and playback state. It does not measure fixture position or show physical feedback. |

Simulation, isolated commissioning and Live Production have separate acceptance scopes. Live Production is not available in this build. Refer to the [commissioning guide](HARDWARE_COMMISSIONING.md) for pre-test approval without a completed production acceptance.
