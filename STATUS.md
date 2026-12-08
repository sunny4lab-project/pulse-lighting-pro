# Project status

The single source of truth for where Pulse Lighting Pro stands. Update this page instead of adding new dated readiness documents. Event-specific documents from earlier rehearsals are kept in [docs/archive](docs/archive/README.md).

## Summary

| Area | State |
| --- | --- |
| Software regression suite | Passing. Runs with or without Tk; dialog tests are skipped where Tk is unavailable. |
| Packaged startup and GUI acceptance scripts | Passing in CI on Windows and Ubuntu, and macOS packaging checks. |
| Physical DMX output | **Not verified on any real hardware.** Every route below is pending device acceptance. |
| Code signing | Not configured for Windows. macOS notarization requires release credentials. |
| Default branch | `main` holds only the initial commit. Development is on `initial-v0.1-prototype`. Merging requires the owner's explicit approval. |

## Output routes

| Route | Software evidence | Physical evidence |
| --- | --- | --- |
| ENTTEC DMX USB Pro 70304 | Protocol tests, mocked serial, identity checks | Pending |
| DMXking ultraDMX Micro | Mocked identity and frame tests | Pending |
| Art-Net, sACN (unicast) | UDP loopback | Pending |
| DMX4ALL, Eurolite, uDMX, generic FTDI | Not implemented | — |

Record physical results in [HARDWARE_VERIFICATION.md](HARDWARE_VERIFICATION.md). Keep simulated, loopback and physical evidence separate.

## Next steps, in order

1. **First physical acceptance.** One ENTTEC 70304, one documented fixture, a DMX analyzer, following [HARDWARE_COMMISSIONING.md](HARDWARE_COMMISSIONING.md). Record startup safe frame, blackout, cable unplug and replug, and fixture behavior on signal loss.
2. **First network acceptance.** One Art-Net or sACN node on an isolated network with packet capture.
3. **Feature freeze until 1 and 2 pass.** Only fixes found during acceptance.
4. **Fold the stage view into the native workspaces.** Fixture positioning, mounting, backdrop and render quality currently live in the full-window stage view (Dashboard → Edit stage, or F12).
5. **Finish the remaining workspaces against Figma.** The Figma file has no designs for Shows, Settings or Hardware, which are still plain control lists; designs are needed before restyling them. The Figma top bar (show picker, current-cue button, live-output badge) and engine status bar are not built yet. Figma's Fixtures, Patch and Effects frames have not been compared against the app.
6. **Real 3D on macOS.** The universal2 macOS bundle excludes moderngl and numpy (no universal2 wheels) and uses the vector renderer. Options: separate arm64 and x86_64 builds, or a Metal-free OpenGL path once wheels exist. Also measure CPU and GPU use of the real 3D view on typical Windows hardware.
7. **Release.** Tag a version, configure signing, and request approval to merge to `main`.

## Recent changes

- Real 3D stage (gpu_stage.py, OpenGL 3.3 via moderngl): lit floor, riser, back wall and LED screen, truss bars where fixtures are flown, fixture heads that turn with pan and tilt, volumetric beams and per-pixel spotlight pools. Used in the Visualizer, the Dashboard preview and saved-view thumbnails, with clickable markers, labels and selection drawn on top. Settings → 3D renderer: Auto (default: GPU only on real graphics hardware, decided by a short background check so software-only systems never load OpenGL), GPU, or Vector. Half resolution while moving, one full-resolution frame when still, nothing when nothing changes. Any GPU error falls back to the vector renderer.
- 3D interface look: bevelled buttons (pressed buttons sink), raised cards with drop shadows, inset fields with an accent focus rim, gradient table headings, rounded progress bars and scrollbar thumbs. Drawn once at start-up as small images (about 124 KB in total), so they cost nothing per frame.
- Adaptive stage preview (new default): up to 15 FPS while the stage changes, 5 checks a second when it is still, no drawing while minimised. Fade and cue timing are unchanged. 3D beams reuse canvas items instead of being recreated each frame. Measured: memory unchanged (about 60 MB); CPU equal or lower on every page, with animation now at 15 FPS for the CPU that 10 FPS used before.
- Timeline workspace (Figma 53:1191) built on the real cue sequence: transport, playhead, cue and console-fade tracks, zoom, cue inspector (edit wait, reorder, remove, GO) and cue markers. Timeline no longer opens the Scenes page.
- Show Control workspace (Figma 53:1262): current and next cue, grand master and output state, BLACKOUT, cue stack with states, GO NEXT CUE / Previous / Hold / Stop, output monitor. Dashboard's Open show control now opens it.
- Visualizer side panels from Figma: Stage layers (room, beams, one toggle per fixture group), Fixture inspector (patch, pan/tilt, live intensity, mounting, Open fixture controls) and Saved views (up to 12 cameras with live thumbnails, saved with the show under `stage.views`; older app versions ignore them).
- Visualizer: added a 3D perspective view, with orbit, pan and zoom, and beams traced from live pan/tilt. Added Figma view controls (Perspective / Top / Front, Grid, Fit stage, zoom bar). Labels are now unique and never overlap.
- Fixed the Visualizer staying blank when opened before the Dashboard: the hidden Dashboard canvas was taking every render frame.
- Dashboard: 3D stage preview, metric cards with details, transmitting/patched universes, universe fill bars and a numbered cue queue with the next cue marked, following Figma frame 53:907.
- Theme: dropdown and number-box arrows, and slider handles, now draw correctly on the dark theme.
- Restored operator access to the stage editing tools, which the native Dashboard change had left reachable only from tests.
- Installation Output remembers the last reviewed configuration and can export it. A remembered configuration is offered only if it still matches the patch and never arms output.
- Removed OBS, ProPresenter and Ableton Link adapters, which were outside the DMX-only scope. Removed the `websocket-client` dependency they required.
- Moved Tk-free preview math into `preview_math.py`, so the show loader and engine no longer import the GUI toolkit.
- Consolidated documentation: core documents in the repository root, reference guides in `docs/`, dated rehearsal documents in `docs/archive/`.
