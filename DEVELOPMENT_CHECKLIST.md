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
- [ ] Implement and verify the remaining integrations and remote pairing. Current workspaces expose disconnected or disabled status.
- [ ] Build and verify platform installers. The standard workflow currently uploads PyInstaller bundles. The separate distribution workflow handles the macOS DMG.
