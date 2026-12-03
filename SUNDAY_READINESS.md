# Sunday readiness for December 6, 2026

**GO for a disarmed rehearsal with a prepared show. NO-GO for live physical moving heads or production network DMX from this preview.** Use an already approved controller for live output. Keep Pulse in preview until an isolated hardware test verifies the interface, exact fixture personality, safe channel values and behavior on signal loss.

## Install and rehearse

1. Download the appropriate preview artifact and extract the GitHub ZIP. Run the Windows x64 installer, open the macOS universal DMG and copy the app to Applications, or install the Ubuntu x64 DEB. The Windows preview is unsigned and macOS production notarization remains pending.
2. Start Pulse Lighting Pro. Confirm the dashboard says **DISARMED**. In **Show**, open a prepared show or its last-known-good JSON backup. Opening a show keeps blackout enabled and never arms physical output.
3. In disarmed preview, release blackout and click a scene card or **GO**. Use the master slider for overall brightness and the fixture faders for individual levels. **PAUSE** holds a transition and **STOP** cancels program playback. Press **F1** for help. Right-click the stage and choose **Off** if the visualization competes with rehearsing the show.
4. In **Scenes and Cues**, use **Service look → Store current look** to capture your own Prayer, Praise, Worship, Sermon, Choir, Offering or Closing look in a chosen executor. These names supply no fixture or channel defaults. Save the show after programming, then close and reopen the saved copy to verify it. Saving over the same file keeps one previous version as a `.bak` file.

## Software audit

| Area | Existing evidence and changes | Outstanding |
| --- | --- | --- |
| Physical output | Removed the legacy GUI-dependent sender. The isolated USB bench uses a worker with startup zero, blackout priority, a heartbeat watchdog, disconnect handling, and explicit reconnect. Candidate USB ports can be listed. The patch is checked before opening serial. Enabling test levels requires its own confirmation, and generic Restore and show replacement are blocked while the bench is connected. | Physical ENTTEC, receiver hold-last-look and fixture-specific blackout are unverified. Art-Net/sACN packet routing is simulated for Sunday. Network node discovery and live multi-universe output are unavailable. |
| Fixture intelligence | Custom profiles, local OFL import/evidence matching, manual mapping, simulated RDM, bulk addressing, overlap validation, fixture groups and persisted placement are exercised by the suite. | Active RDM, comprehensive profile replacement and real moving-head acceptance remain pending. Never infer a fixture profile from DMX response. |
| Controls and show workflow | Prior runs exercised shared preview programming, faders, colors, movement, optics, cues, fades and preview effects. Service look names use existing saved cues. | No production authorization for physical moving-head controls. Pixel Map is unavailable. The audit does not certify every control across all workspaces. |
| Beginner operation | Existing dashboard, F1 help, local placement editing, cue recall, master and simulated stage are retained. | Dedicated Easy/Professional lock, favorites, guided end-to-end patch wizard and local operator audit logging remain outstanding. |
| Audio | Device enumeration, simulated multichannel analysis and reconnect, timing, and audio-reactive preview have software coverage. A previous Windows WASAPI loopback test captured two channels before and after reopening. Manual mode needs no audio device. | Test Sunday's actual devices and routing. |
| Recovery | Validated show import/export, atomic saves, one previous-version backup, snapshots and disarmed restore. Prior fresh-process trial recovered a backup. | Periodic autosave, multi-version recovery retention and crash fault injection remain outstanding. |
| Performance | Benchmark utility runs Performance and Realistic modes at 32, 64, 128, 256, 512 and 1,024 patched fixtures using a mock USB writer. Workspaces and dashboard have scripted regression checks. | Three-hour service soak and physical timing remain pending. |

## Acceptance sequence

- Check that the ENTTEC appears and disappears in **Find USB interfaces**. Verify the actual device identity independently before opening a port.
- Connect only an isolated, verified single-channel dimmer or DMX analyzer. Start with blackout active. Confirm the requested channel and startup zero. Use **Enable isolated test levels** to allow the test level. Check that **Blackout USB bench** takes priority and shutdown returns the bench to zero while the link can still write.
- Unplug and reconnect the interface with the analyzer attached. Record the fixture's hold-last-look behavior and confirm the app requires a new arm from blackout.
- Keep moving heads outside Pulse's dimmer-only bench. On an approved controller and isolated fixture, verify model, personality, footprint, address, shutter/dimmer behavior and safe movement limits before testing any multi-attribute output.
- Treat full-rig testing and the complete service rehearsal as separate acceptance gates. See [hardware verification](HARDWARE_VERIFICATION.md#isolated-moving-head-acceptance) for detailed physical procedures.

## Preview downloads and test evidence

- [Windows and Ubuntu installer workflows on the preview branch](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/workflows/build.yml?query=branch%3Ainitial-v0.1-prototype)
- [macOS universal distribution workflow on the preview branch](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/workflows/macos-release.yml?query=branch%3Ainitial-v0.1-prototype)
- Previous verified packages for `0938988` remain available for [Windows](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47087815633/artifacts/15708143620), [macOS](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47087815591/artifacts/15708369169) and [Ubuntu](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47087815633/artifacts/15709673388). Use the latest successful preview workflow for the Sunday changes.
