# What was exercised, and how: candidate d724be7

**Simulated**: a stand-in for the USB interface inside the program. **Loopback**: real network messages, to this computer only.
**Physical**: seen by the owner on the church's lights. Physical results are from **earlier versions, 17 to 19 December**;
none exist for this candidate. A dash means no result of that kind.

| Function | Simulated | Loopback | Physical | Check |
|---|---|---|---|---|
| USB interface found, unplugged, found again | pass | - | in use on earlier versions; unplugging **not tested** | `test_hardware_drivers`, `test_usb_dmx`, rehearsal, `verify_service_show` |
| Several USB makes (ENTTEC, DMXking, plain FTDI) | pass | - | ENTTEC only | `test_hardware_drivers` |
| RDM discovery and identification | pass | - | 8 heads found, 8 December | `test_rdm_*`, `verify_rdm_rig` |
| Automatic profile matching | pass | - | - | `test_rdm_import`, `verify_rdm_rig` |
| Manual fixture set-up, patch, address clashes | pass | - | corrected mapping, 17 December | `test_patch*`, `test_fixtures_workspace` |
| Adding lights by hand: library, maker's file, typed channels | pass | - | - | `test_add_lights` |
| USB DMX output | pass | - | pass | `verify_service_show` (every byte), rehearsal |
| Art-Net and sACN output | pass | pass | - | `verify_live_show`, `test_network_dmx`, speed test |
| One fixture, groups, group masters | pass | pass | pass | `verify_service_show`, `verify_live_show` |
| RGB, RGBW and RGBA lights without a dimmer channel (Pulse dims the colours); amber and UV sent | pass | - | - | `test_calculated_dimmer`, mixed-installation check |
| Red, green, blue, white mixing | pass | pass | pass, all 8 | same |
| Pan, tilt (16 bit), dimmer | pass | pass | pass | same |
| Zoom | pass | pass | pass, first head | same |
| Movement, colour and intensity effects, several at once | pass | pass | pass ("effects") | `test_effect_layers`, `verify_live_show`, rehearsal |
| Position presets: store, recall, put in one cue | pass | - | - (no aimed positions stored yet) | `verify_service_show` |
| Scenes, cue stacks, executors, fades, hold, previous | pass | pass | cue fades **not tested** | `test_cue_playback`, `verify_service_show` |
| Timeline | pass | pass | - | `test_timeline_*`, `verify_live_show` |
| Grand master | pass | pass | - | `verify_service_show` |
| Blackout | pass | pass | first head; in a fade **not tested** | every live check, rehearsal |
| Hand changes over a cue, and Release | pass | pass | - | `test_edit_during_fade`, `verify_service_show` |
| Save, backup, autosave, recovery | pass | - | - | `verify_show_restart`, `verify_crash_recovery` |
| Visualizer and saved cameras | pass | - | - | `test_stage3d`, `test_stage_views`, `verify_workspaces` |
| MIDI, MIDI clock and timecode | pass (messages fed in) | - | no MIDI device used | `verify_integrations` |
| SMPTE LTC | pass (generated sound) | - | - | `verify_integrations` |
| OSC, Companion | - | pass | Companion program itself not used | `verify_integrations` |
| Stream Deck plugin | plugin test passes at GitHub | commands pass | no Stream Deck used | `verify_integrations`, GitHub job |
| Browser remote on phone and tablet | - | pass (Chrome as iPhone SE and iPad Mini) | no real phone used | `verify_remote_browser` |
| Trusted-workstation sign-in after a restart, until Lock | pass | - | - | `test_local_operators` |
| ProPresenter, Ableton Link, OBS | **not supported** | | | The Integration Center says so |
