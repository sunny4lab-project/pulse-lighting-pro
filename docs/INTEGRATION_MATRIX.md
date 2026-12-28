# Integration compatibility matrix

Revision `95377fe` or later, branch `service/phase4-candidate`.

Each result is tagged by how it was obtained:

- **Loopback**: real network packets on 127.0.0.1 within one machine.
- **Simulated**: the protocol is fed into the app's own decoder, with no real port or interface.
- **Owner-confirmed physical**: reported by the owner on the church rig.
- **Not tested**: not run at all.

No integration in this list was verified independently on physical equipment.

| Integration | Direction | Status | How verified | Notes |
|---|---|---|---|---|
| Art-Net | Pulse → nodes | PASS (loopback) | `verify_live_show`, `verify_hardware_output`, `test_network_dmx` | Per-universe sequence numbers checked |
| sACN (E1.31) | Pulse → nodes | PASS (loopback) | Same as Art-Net | |
| ENTTEC DMX USB Pro | Pulse → USB | PASS (simulated); **owner-confirmed physical** (17 Dec, Phase 4 brief) | Mock widget in tests; the rig | Fixture control, pan / tilt, effects and groups confirmed by the owner |
| OSC input (cue, master, blackout, tempo) | Remote → Pulse | PASS (loopback) | `verify_integrations` | Unknown addresses (for example `/pulse/arm`) are rejected; remote control can never arm output |
| Stream Deck plugin | Remote → Pulse | PASS (loopback) | Plugin's own test plus OSC decode | Uses the OSC paths |
| Bitfocus Companion | Remote → Pulse | PASS (loopback) | Generic OSC module paths | |
| Browser / tablet remote | Remote → Pulse | PASS (loopback) | `verify_remote_browser` with Chrome: pairing expiry, reload, permissions, blackout, revocation | HTTPS with paired sessions |
| MIDI notes / CC / program change | Controller → Pulse | PASS (simulated) | `verify_integrations` | No MIDI port used |
| Ableton Live MIDI clock (tempo) | Ableton → Pulse | PASS (simulated) | MIDI clock → 125 BPM | Tempo source "MIDI Clock" |
| MIDI Timecode (MTC) | → Pulse timeline | PASS (simulated) | Quarter frames → 01:02:03:04 at 25 fps | |
| SMPTE LTC (audio input) | → Pulse timeline | PASS (simulated) | Biphase audio decoded | No audio interface used |
| Audio-reactive (beat, level) | Audio → effects | PASS (simulated) | Unit tests | No audio interface used |
| Tap tempo | Operator → effects | PASS (simulated) | Live deck TAP / `T`; `test_service_template` | New in this revision |
| MIDI on macOS | | PARTIAL | | Root cause: python-rtmidi has no universal2 wheel. The local Apple Silicon build installs the native arm64 wheel, so MIDI is included there. **To be checked in the Integration Center of the Mac build.** The hosted universal build merges both wheels (workflow not run). |
| ProPresenter 7, OpenLP 3, FreeShow | Song and part, read only | Simulated | `test_presenters.py`, pretended programs with the documented or published form of answers | Never tried with real ones |
| Any other program | MIDI note, control or program change, OSC address, `/pulse/slide` | Simulated | `test_presenters.py`, `test_music_page.py` | Never tried with real ones |
| Any music program | MIDI clock with start, stop, continue and song position | Simulated | `test_presenters.py` | Never tried with real ones |
| Ableton Link | | Unsupported | Listed under "Not available in this version" | Not the same as MIDI clock, which is supported |
| RDM discovery (ENTTEC) | Pulse ↔ fixtures | PASS (simulated) | `verify_rdm_rig` | Never started automatically |

Remote control (OSC, Stream Deck, Companion, browser) follows the operator permissions. Any
remote can trigger Blackout. No remote can turn physical output on.
