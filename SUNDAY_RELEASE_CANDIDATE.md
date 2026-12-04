# Pulse Lighting Pro · Sunday release candidate

**GO for disarmed rehearsal. GO to conduct supervised acceptance on the isolated dimmer or analyzer bench. NO-GO for Pulse live moving heads, physical RDM, and production network DMX.** Use the approved house controller on December 6, 2026. The production scheduler and USB RDM transport still require a separate engineering approval and a reviewed physical activation route after hardware evidence is collected.

## Software acceptance

The dashboard and rendering settings stay in place. The command layer rejects fixture additions, bulk additions and removals while physical output is active. The desktop test verifies this gate and confirms that the patch remains unchanged. The new build workflows produce SHA-256 manifests for the installers. The packages are preview builds. Windows production signing and macOS notarization are pending.

The latest physical inventory on the development Windows host found COM1 and Bluetooth serial ports COM5 and COM6. No ENTTEC adapter was present. No serial writes or on-wire timing claims came from that inventory.

For independent engineering review, run `python -m unittest test_fixture_discovery test_phase2 test_sunday_bench test_production_preview` from the checkout, then `python verify_virtual_church.py`, `python verify_workspaces.py`, and `python soak_preview.py --expanded --seconds 30 --fixtures 32`. These exercise mock ENTTEC discovery and safe states, the single-channel safety gate, the 32-head show, authorization, playback and simulated receivers. They can run with the physical interface disconnected.

## Hardware compatibility

| Path | Candidate status |
|---|---|
| ENTTEC DMX USB Pro 70304 | Isolated single-channel dimmer/analyzer bench software available. Real identity, serial output, timing and loss behavior pending. |
| ENTTEC 70304 with RDM firmware 2.4 | Mock-verified adapter framing, scan and review. Live discovery gate locked pending separate acceptance. |
| ENTTEC Pro Mk2 and Open DMX USB | Outside the qualified transport scope. See the [vendor evidence and RDM procedure](RDM_COMPATIBILITY.md). |
| Documented moving heads and non-RDM fixtures | Profile and patch preparation available. Live moving-head transport stays disabled. |
| Art-Net and sACN | Simulated receivers only in this candidate. |

## Physical acceptance

Record the package SHA-256, source commit, adapter model and serial, fixture model and firmware, personality, universe, start address, operator, and expected and observed states for every step. Save analyzer captures alongside the show backup.

| Gate | Church evidence required |
|---|---|
| 70304 USB identity and recovery | Confirm case serial, device presence, unplug/replug identity and the detected port. Confirm that reconnect does not rearm. |
| Isolated single-channel bench | With an analyzer or one verified dimmer, check startup zero, selected universe and slot, frame spacing and jitter, master, blackout, disconnect and final zero when the port can still transmit. The dimmer bench never drives a moving head. |
| Separate RDM engineering bench | Confirm RDM firmware and review the protocol gate. Compare identity, address, personality, profile match and overlap warnings against a known responder and analyzer. Confirm discovery sends no SET or DMX levels. [RDM review procedure](RDM_COMPATIBILITY.md) |
| Separate one-fixture acceptance | Use the approved controller with the exact channel chart and a clear movement area. Test dimmer, pan, tilt, color, gobo, prism, focus, zoom, strobe, movement speed and shutter only where documented. Record unsupported attributes. Keep reset, lamp and service channels protected. Verify blackout, signal loss and power-cycle behavior. |
| Installed rig and service | On the approved controller, confirm the complete patch, groups, rehearsal cues, independent blackout and operator handoff. Collect evidence before considering any future Pulse production arm gate. |

[Beginner quick start](SUNDAY_QUICK_START.md) · [All bench gates](SATURDAY_HARDWARE_ACCEPTANCE.md) · [Fixture setup](FIXTURE_CONFIGURATION_GUIDE.md) · [Volunteer backup and recovery](SUNDAY_VOLUNTEER_GUIDE.md)
