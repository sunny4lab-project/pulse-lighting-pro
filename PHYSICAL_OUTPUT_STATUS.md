# Physical output status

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
