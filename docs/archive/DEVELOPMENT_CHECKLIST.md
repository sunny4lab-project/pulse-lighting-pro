# Corrective audit

Baseline `953120be794dbbc67af9d1ade2bbf379f27fca76`, development branch `initial-v0.1-prototype`, review in pull request #1.

- [x] Stop the Enterprise Console USB cleanup from writing to destroyed Tk widgets. Continue closing the bench session and attempting its shutdown frame.
- [x] Keep the legacy patch and arm validation active when Python assertions are disabled. Close its UDP socket on exit.
- [x] Correct the unsigned macOS workflow argument handling, use a universal Python runtime, and package the same Enterprise Console as the standard build.
- [x] Verify the corrected macOS packaging job and both executable architectures. The first follow-up fixed the argument order for Apple's `lipo`.
- [ ] Mount the DMG and verify app startup on macOS. Signing and notarization require configured release credentials.
- [x] Consolidate the two Show Manager tabs and preserve both existing file formats. Save stage dimensions, fixture positions, mounting, calibration, and preview optical mappings.
- [x] Project beam direction in both stage views and honor coarse and fine movement. Add stage zoom, pan, grid snapping, group labels, and fixture-specific preview calibration and optical ranges.
- [ ] Validate preview optics against manufacturer profiles. Gobo and prism previews use illustrative patterns and facets. Enter explicit shutter and wheel ranges from the fixture manual.
- [x] Show USB identity metadata, import and export custom fixture profiles, and surface failed or incomplete USB writes without losing the shutdown error.
- [ ] Exercise the physical output paths on isolated hardware. The legacy UI can arm Art-Net and ENTTEC output. The Enterprise Network Center has an explicit single-channel dimmer USB bench path. Routed network output and RDM packet primitives have no equivalent verified live path. Fixture safety, unplugging, and reconnection remain unverified.
- [x] Move isolated USB bench output and heartbeat expiry to a worker. Tk supplies one latest snapshot. A simulated stalled GUI triggers a zero-frame attempt without a Tk callback.
- [ ] Instrument physical output timing, shutdown, and disconnection behavior. A zero frame is an attempted shutdown output and fixture behavior depends on its verified profile. Legacy output still runs on the GUI thread.
- [ ] Profile background and rendering work. The legacy preview and service director redraw on timers, the stage rebuilds visible canvas items, and its per-frame mix visits the full patch. Measure CPU, memory, timing, and responsiveness before changing those paths.
- [ ] Verify optional audio input and supported device selection. The current preview uses the optional `sounddevice` adapter and defaults to the system input.
- [x] Exercise injected RDM collision resolution, mock USB reconnect, offline fixture matching, and decoded Art-Net/sACN preview frames. Hardware adapters and physical results are tracked in HARDWARE_VERIFICATION.md.
- [x] Wire palette recall, group masters, independent fades, timeline playback, movement phase, snapshots, programmer undo/redo, and backup-on-save into the preview.
- [x] Connect the rule-based Director to the 2D preview with manual override, optional audio input and bounded decision history.
- [x] Add opt-in loopback OSC, optional MIDI input and MIDI timecode monitoring, plus role-based HTTPS remote pairing.
- [x] Exercise OBS scene events and MIDI-timecode timeline playback with simulated sources. Verify HOLD pauses timeline progression.
- [ ] Verify the OBS adapter, MIDI timecode, and phone/tablet browser use with real devices. Dedicated adapters for the remaining vendors are pending.
- [ ] Complete visual parity with the approved Figma design. The application has dark workspace navigation and a focused visualizer.
- [x] Measure the Windows preview with simulated patches of 32 to 1,024 fixtures. Long-run tests and physical output timing remain pending.
- [ ] Verify the Windows and Ubuntu installers and the macOS DMG on supported physical hosts. GitHub Actions builds and smoke-tests the Windows and Ubuntu packages and checks the mounted macOS distribution.
