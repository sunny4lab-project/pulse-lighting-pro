# Corrective audit

Baseline `953120be794dbbc67af9d1ade2bbf379f27fca76`, development branch `initial-v0.1-prototype`, review in pull request #1.

- [x] Stop the Enterprise Console USB cleanup from writing to destroyed Tk widgets. Continue closing the bench session and attempting its shutdown frame.
- [x] Keep the legacy patch and arm validation active when Python assertions are disabled. Close its UDP socket on exit.
- [x] Correct the unsigned macOS workflow argument handling, use a universal Python runtime, and package the same Enterprise Console as the standard build.
- [ ] Verify the corrected macOS job, both executable architectures, DMG contents, and app startup on macOS.
- [ ] Consolidate show persistence. The two Show Manager tabs use different paths and can restore different subsets of state. Preserve both existing file formats when consolidating.
- [ ] Verify and complete stage geometry. The front view includes mount elevation but shares the same beam drawing routine with the top view. Fixture-specific calibration, optical mappings, and workspace pan and zoom need tests and implementation.
- [ ] Exercise the physical output paths on isolated hardware. The legacy UI can arm Art-Net and ENTTEC output. The Enterprise Network Center has an explicit single-channel dimmer USB bench path. Routed network output and RDM packet primitives have no equivalent verified live path. Fixture safety, unplugging, and reconnection remain unverified.
- [ ] Move output timing off the GUI thread before enabling live operation. The bench callback currently shares Tk scheduling, so its timeout can only be evaluated after the GUI loop resumes. A zero frame is an attempted shutdown output and fixture behavior depends on its verified profile.
- [ ] Profile background and rendering work. The legacy preview and service director redraw on timers, the stage rebuilds visible canvas items, and its per-frame mix visits the full patch. Measure CPU, memory, timing, and responsiveness before changing those paths.
- [ ] Verify optional audio input and supported device selection. The current preview uses the optional `sounddevice` adapter and defaults to the system input.
- [ ] Implement and verify the remaining integrations and remote pairing. Current workspaces expose disconnected or disabled status.
- [ ] Build and verify platform installers. The standard workflow currently uploads PyInstaller bundles. The separate distribution workflow handles the macOS DMG.
