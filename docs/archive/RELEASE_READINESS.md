# Release readiness

The artifacts are intended for offline preview and the explicitly armed, isolated single-channel dimmer bench. Simulated results and physical hardware results are recorded separately. The prototype branch and pull request are the review surfaces.

## Verification gates

- [x] Run the Python regression suite and compile all source files. The Windows audit passed 54 automated tests.
- [x] Start the desktop interface windowed, with physical DMX disarmed, preview in blackout, and the browser remote stopped.
- [x] Navigate the 13 Enterprise workspaces in a real Tk window and exercise the fixture-to-preview workflow.
- [x] Verify fixture programming, group master, palette recall, undo and redo, all ten live executor faders, bank switching, cue playback, snapshots, backup-on-save, and disarmed show recall.
- [x] Verify stage beam intensity from shared fixture and master levels, verify blackout suppresses the beam, and keep the canvas stable between identical static frames.
- [x] Test mobile and tablet viewports over local HTTPS. Exercise expired invites, operator and viewer roles, authorized blackout, rejected operator blackout, reload recovery, revocation, and pairing again. The test is run in Chromium with emulated devices and a temporary certificate.
- [x] Test simulated OBS and ProPresenter mappings through the real workspace callbacks. Test MIDI, local OSC and Companion-compatible path-only controls. Verify audio channel selection with an injected PortAudio backend.
- [x] Run a 60-second, 1,024-fixture animated preview and a 10-second static preview. Verify the isolated bench worker continues writing to a mock serial port during a Tk stall and attempts a zero frame before Tk resumes.
- [x] Build and exercise the Windows and Ubuntu installers in CI. Build the universal macOS DMG and verify its contents, both executable architectures and the packaged startup smoke test in CI.
- [ ] Obtain signed release artifacts where required. macOS notarization requires release credentials. Windows signing is not configured.
- [ ] Complete purchased device, physical network and hardware verification using [HARDWARE_VERIFICATION.md](../../HARDWARE_VERIFICATION.md).

## Enterprise workspace audit

| Workspace | Software coverage |
| --- | --- |
| Enterprise Programmer | Attribute programming, target group updates, cue store, master and blackout through shared state |
| Live Console | Ten faders, bank switching, preview playback and blackout |
| Patch Manager | Mapped slot count and automatic selected-universe refresh |
| Fixture Intelligence | Simulated RDM discovery, profile validation and safe evidence-based matching |
| Stage Visualizer | Focused layout, stage markers, actual mixed intensity and static redraw suppression |
| Scenes and Cues | Group master, color palettes, undo/redo, cue-stack GO and timeline coverage |
| Effects Engine | Navigation, movement unit tests and sustained animated preview |
| AI Director | Rule-based look and manual override |
| Network Center | Simulated Art-Net and sACN, and mocked USB lifecycle and heartbeat |
| Integrations | Simulated vendor cue routing, OSC receiver and MIDI mapping |
| Remote Control | Default disabled, HTTPS API and browser role verification |
| Show Manager | Snapshot, atomic save, backup-on-save, recall of levels and timeline |
| Settings | Navigation and shared stage grid setting |

The audit exercises representative controls and intentionally mocks destructive, physical or vendor-specific operations. It does not certify exhaustive manual interaction with every widget or every OS layout.

## Figma comparison

Compared actual Windows Programmer and Live Playback screenshots with the approved Enterprise frame. The Programmer includes a paged four-column fixture pool, a position pad, circular attribute dials, RGB swatches, a ten-channel playback deck and a cue/output monitor. Compact windows page the fixture pool and retain scrolling programmer columns. The stage retains its physical aspect ratio and supported top/front projections. The reference's 3D toggle and command line remain deferred. [Approved Enterprise frame](https://www.figma.com/design/Jskv4kOlpFENqQ7bgIGAkX?node-id=3-78)

## Reproduce

- Run `python -m unittest discover -v` and `python verify_workspaces.py`. On Linux with no display, use `xvfb-run -a python verify_workspaces.py`.
- For browser verification, install `playwright` and `cryptography`. Run `python -m playwright install chromium`, then `python verify_remote_browser.py`. Use `--browser-path` to use an existing Chromium executable.
- Run `python benchmark_preview.py --fixtures 1024 --seconds 60`. Review the separate [performance notes](../PERFORMANCE.md) and the [integration guide](../INTEGRATIONS.md).
