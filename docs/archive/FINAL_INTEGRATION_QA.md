# Pulse Lighting Pro final integration QA

## Scope

The Enterprise GUI remains a windowed Tkinter application. All new mappings use the shared preview command queue and stored executors. The browser remote and local integrations are stopped by default. In the Enterprise Console, external inputs and physical arming are mutually exclusive. External events cannot restore blackout or arm a transport. The 2D visualizer, separated USB bench, and fixture safety requirements remain in place.

## Results

| Area | Verified |
| --- | --- |
| Enterprise desktop | All 13 workspace destinations open. Fixture paging and multi-selection, position pad and circular dimmer, playback and FLASH release, shared faders, output occupancy and disarmed project recall were exercised in Tkinter. Scrollable fixture and integration panels, aligned programmer/output-monitor columns and an actual stage frame counter improve the Figma comparison. |
| Fixture profile data | The editor and import reject duplicate JSON fields, ambiguous channel names, non-integer offsets, incomplete fine-channel pairs and invalid RDM identity tuples. Simulated comparisons distinguish matching an identity, inconclusive evidence and incompatible footprint, model, personality or address. |
| RDM and non-RDM workflow | Discovery collision handling and identity results use simulated responders. Guided identification records observed mode, footprint and manufacturer or model evidence. Candidate results never patch or probe a fixture. Real behavior and manufacturer channel-chart confirmation remain required. |
| Native Stream Deck | Elgato CLI validated and packaged the plugin. Two Node tests verified manifest-compatible registration and a simulated native key event with a real localhost UDP receiver. Stream Deck 7.6 or newer is required. The actual Elgato desktop host and physical deck still need a trial. |
| Ableton and WING | Mock MIDI tests cover channel filtering, program-change bank selection, faders and GO in one batch. Ableton can use a virtual MIDI bus. WING can supply MIDI, an explicitly configured bridge event, or audio; direct mixer control is unavailable. |
| Blackmagic ATEM | The app consumes named program events over loopback OSC from a configured Companion bridge. Tests cover decoder, project round trip, cue mapping, blackout preservation and refusal during a mocked physical session. Direct SDK use and a physical switcher trial are pending. |
| Pulse Studio DAW | A generated stereo 24-bit/48 kHz PCM fixture verified the Director's WAV analysis path. The DAW source documents the export format. Direct transport sync requires a DAW event interface. |
| OBS and ProPresenter | OBS retries after an identified connection drops with bounded backoff. ProPresenter treats first responses and reconnects as baselines and backs off on failure. Mock/loopback tests exercise routing; mapping data survives project round trips. Real vendor sessions are pending. |
| Browser remote | Local HTTPS phone/tablet emulation verifies expiry, reload, scoped blackout, revocation and re-pairing. Real-device HTTPS and certificate trust remain pending. |

The 59-test Python suite and two Stream Deck tests cover the major shared controls and failure paths. This audit does not certify every peripheral, firmware version, or every possible OS/widget interaction. The reference's deferred 3D and command-line facilities remain out of scope. The native layout scales and scrolls instead of preserving fixed Figma pixel dimensions.

## Extended simulation

A Windows Tk soak ran for 180.2 seconds at 1,024 fixtures and 32 simulated universes. It drove animated rendering and repeated cue fades. All 714 decoder snapshots agreed between Art-Net and sACN. Measured output was 29.7 rendered FPS, 35.7% of one logical core, and a 45.1 to 46.1 MiB working set. The p95 UI callback delay was 7.03 ms and the simulated encoding/decoding p95 was 1.742 ms. These are software measurements, not physical DMX or network timing. Multi-hour soak and cable-loss behavior remain open.

Reproduce with `python soak_preview.py --seconds 180 --fixtures 1024`, `python -m unittest discover -v`, `python verify_workspaces.py`, and `node --test integrations/test_streamdeck.mjs`. Use the Playwright instructions in [RELEASE_READINESS.md](RELEASE_READINESS.md) for browser checks.

## Distribution gates

- The interactive Windows installer offers **Launch Pulse Lighting Pro**. The unattended path skips launch so the CI smoke test can open the installed executable independently.
- Windows default builds remain unsigned. On a signing workstation, sign the application files as appropriate, then enable the Inno Setup `SignWindows` define and provide the `PulseSigning` tool (for example `ISCC.exe /DSignWindows '/SPulseSigning=signtool sign /a /fd SHA256 $f' packaging/windows.iss`). For release signing, configure an approved certificate selection and timestamp service. Verify the resulting signatures on the executable, installer and uninstaller.
- The macOS workflow supports unsigned development packaging, Developer ID signing and a separate notarization gate. Certificate-based signing requires the certificate and identity. Notarization requires all configured Apple account values and a signing certificate; incomplete configuration fails before packaging. Preserve the workflow's DMG verification and startup smoke test for signed builds.
- Obtain production signing credentials only for an authorized release. Complete physical equipment tests using [HARDWARE_VERIFICATION.md](../../HARDWARE_VERIFICATION.md). See [INTEGRATIONS.md](../INTEGRATIONS.md) for supported vendor paths and setup.
