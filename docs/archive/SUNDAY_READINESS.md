# Sunday readiness for December 6, 2026

**GO for a disarmed rehearsal with a prepared show. NO-GO for live physical moving heads or production network DMX from this preview.** Use an already approved controller for live output. Keep Pulse in preview until an isolated hardware test verifies the interface, exact fixture personality, safe channel values and behavior on signal loss.

| Acceptance gate | Decision |
| --- | --- |
| Disarmed rehearsal | **GO.** Use a prepared show and keep the USB bench disconnected. |
| Isolated hardware bench | **GO to conduct the supervised analyzer/single-channel test. Hardware acceptance pending.** A technician must verify the interface identity and trace. |
| Live moving-head control | **NO-GO.** Moving heads are outside the dimmer-only bench. The exact fixture personality and safe behavior require separate physical acceptance. |
| Production network DMX | **NO-GO.** Art-Net and sACN are verified with simulated receivers. |

[Volunteer operating guide and rehearsal checklist](SUNDAY_VOLUNTEER_GUIDE.md) · [Workspace control acceptance inventory](WORKSPACE_ACCEPTANCE.md)

For Saturday, use the [hardware acceptance checklist](SATURDAY_HARDWARE_ACCEPTANCE.md). The new production-shaped output scheduler is a packet exercise only. The existing isolated dimmer bench is the only authorized physical output path in this build.

The RC includes a 32-head virtual church show, seven scene cues, saved cue favorites, and simulation-only Follow Music training. Demo files and their backups retain the physical-output block. Add Lights now also assigns editable preview positions. [Fixture configuration](../FIXTURE_CONFIGURATION_GUIDE.md) · [Troubleshooting](SATURDAY_TROUBLESHOOTING.md)

The RC installers were built from `f0f74c9`. Windows and Ubuntu passed packaged installation and startup plus the virtual church and recovery checks. The macOS universal DMG passed mounted startup. The Windows ZIP includes a standalone `Virtual Church Demo.json`, and all platforms can generate the same show from Home. [Windows x64](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47163650137/artifacts/15754362521) · [Ubuntu x64](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47163650137/artifacts/15754067972) · [macOS universal](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47163650335/artifacts/15755615732)

RC software evidence: 82 regression tests passed. The separate 45.1-second, 32-fixture service simulation recorded 15 cue recalls, 180 decoder checks, zero errors, 29.8 FPS, 20.5% of one CPU core and 49.2 MiB peak RAM. Observed memory grew 0.1 MiB. UI lateness was 2.04 ms p95 and decoder time was 0.21 ms p95.

Saturday preview adds an Add Lights workflow from a documented channel profile, an F2 Easy Mode for disarmed rehearsal, explicit local preference saving, Fan and Random movement previews, and an optional Director group restriction. Live input loss returns the Director to the manual fixture look. Remaining production blockers include a reviewed physical multi-attribute transport gate and acceptance evidence, active RDM and external device testing. Easy Mode is an operator workspace rather than an authenticated local permission boundary. Dedicated color/effect favorites, workspace layout persistence, operator activity logging, arbitrary custom movement curves and exhaustive control coverage remain open.

Saturday installer build `9f122fa` passed 82 local unit tests and cross-platform CI. A 45.1-second, 32-fixture run completed 15 cue recalls and 180 audio-reactive and packet samples with zero errors. It averaged 29.8 FPS and 22.6% of one CPU core, with 49.8 MiB peak working memory and no measured growth. UI callback lateness was 3.3 ms p95 and decoder time was 0.22 ms p95. [Windows x64](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47151030150/artifacts/15748898958) · [Ubuntu x64](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47151030150/artifacts/15749155333) · [macOS universal](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47151029896/artifacts/15749300445)

The priority control pass exercised all 20 executor cards across the two decks, the Live grand master and HOLD/Resume, 17 exact fixture attribute setters, all five palette types, timeline editing and playback, six dashboard navigation shortcuts, and corrupt recovery rejection. OSC was tested over loopback. MIDI discovery/open/close and OBS and ProPresenter connection controls exercised the adapters with simulated peers. The remaining control and hardware gaps are listed in the workspace inventory.

For the church computer, use preview build `a88c5b5`. The hosted Windows and Ubuntu jobs passed installation, packaged startup and the expanded control and fresh-process recovery checks. The macOS distribution job passed mounted DMG startup. [Windows x64](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47144705254/artifacts/15746465202) · [Ubuntu x64](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47144705254/artifacts/15745957494) · [macOS universal](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47144705210/artifacts/15744229794)

[Final Saturday release candidate evidence and installer links](SATURDAY_RELEASE_CANDIDATE.md)

## Install and rehearse

In **Show Manager**, autosave begins after saving or opening a named show. Set the interval to 15–3600 seconds, or 0 to disable it, and retain 1–20 versions. Use **Recover an autosave**, select the original show and choose a completed snapshot. Recovery opens in blackout with physical output disarmed. Save the recovered copy to a named show before autosave resumes. Autosave pauses while the USB bench is connected or a transition is active.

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
| Recovery | Periodic project autosave retains configurable completed versions. A subprocess crash during a snapshot write left the original show and older completed versions available. The Tk recovery flow checks disarmed blackout and restored cue contents. | Retention and timing settings are set per application session. Unsaved, unnamed shows do not autosave. |
| Performance | Benchmark utility runs Performance and Realistic modes at 32, 64, 128, 256, 512 and 1,024 patched fixtures using a mock USB writer. Workspaces and dashboard have scripted regression checks. | Hosted three-hour soak passed on build 159eee4. Physical timing remains pending. |

## Acceptance sequence

- Check that the ENTTEC appears and disappears in **Find USB interfaces**. Verify the actual device identity independently before opening a port.
- Connect only an isolated, verified single-channel dimmer or DMX analyzer. Start with blackout active. Confirm the requested channel and startup zero. Use **Enable isolated test levels** to allow the test level. Check that **Blackout USB bench** takes priority and shutdown returns the bench to zero while the link can still write.
- Unplug and reconnect the interface with the analyzer attached. Record the fixture's hold-last-look behavior and confirm the app requires a new arm from blackout.
- Keep moving heads outside Pulse's dimmer-only bench. On an approved controller and isolated fixture, verify model, personality, footprint, address, shutter/dimmer behavior and safe movement limits before testing any multi-attribute output.
- Treat full-rig testing and the complete service rehearsal as separate acceptance gates. See [hardware verification](../../HARDWARE_VERIFICATION.md#isolated-moving-head-acceptance) for detailed physical procedures.

## Preview downloads and test evidence

The acceptance suite uses observable results for key workflows across the console. It checks stored fixture attributes and patch footprints, group and individual selection, fader-bank isolation, momentary flash release, cue and palette recall, undo/redo, stage blackout and grid state, an audio-reactive Director look and manual override, OBS and ProPresenter cue routing, network packet decoding, and show recovery. Workspace navigation is checked for all 13 destinations. Individual control coverage is still incomplete, particularly physical discovery and vendor-specific device paths, and this run is not a certification of every visible control.

The three-hour service simulation uses the Windows desktop app, repeating synthetic PCM, alternating cues, fader adjustments and two simulated protocol receivers. It logs cumulative CPU, RAM, recalls and errors each minute and timing percentiles at completion. A running test is not a completed soak.

Acceptance build `5d29570` passed 77 local regressions, dashboard and workspace checks, browser and TLS WebSocket tests. A fresh process recovered Choir on bank 2 executor 4, including the cue-stack assignment. The device identity, startup zero, deliberate enablement, slot isolation, blackout and disconnect were exercised with a mocked port.

In a completed 45.2-second acceptance run with 32 fixtures, 15 recalls and 180 audio-reactive preview samples passed without errors. UI callback lateness was 4.1 ms p95 and simulated decoder time was 0.29 ms p95. It averaged 29.5 FPS, used 26.5% of one CPU core and held 49.3 MiB working memory.

The local three-hour attempt produced its last checkpoint at **480.1 seconds** and stopped before writing a completion summary. It recorded **160 cue recalls**, **1,914 decoder checks**, **1,914 audio-reactive samples** and **zero reported errors** through that point. Cumulative CPU was **24.8% of one core**. Sampled working memory increased from **49.2 MiB** at the first logged minute to **49.9 MiB** at the last checkpoint. These are checkpoint measurements. True peak memory and final timing percentiles are unavailable for this interrupted run. The replacement [hosted three-hour Windows run](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47143025711) completed successfully. See the final release candidate report for measurements.

Build `159eee4` passed the Windows hosted-runner install and startup check with system Python environment variables cleared and PATH restricted to Windows system directories. The frozen executable checked serial, WebSocket, audio and MIDI dependencies and exercised Pillow/Tk rendering. This is a clean build-runner check rather than hardware acceptance or a test on a separate volunteer computer. Download [Windows x64](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47143025799/artifacts/15745790598), [Ubuntu x64](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47143025799/artifacts/15744393699), or [macOS universal](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47143025814/artifacts/15745243197).

Separate Windows processes prepared and autosaved Choir, then recovered it, switched executor banks, applied the saved cue, and returned to blackout while physical output remained disarmed. The workspace suite also exercised changes to effect pattern, rate and depth and checked plotted motion, plus grid, snap and strobe settings.

Acceptance installers for `5d29570`: [Windows x64](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47141619155/artifacts/15744037523), [Ubuntu x64](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47141619155/artifacts/15743032641), and [macOS universal](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47141619158/artifacts/15744034060).

Preview build `871b1cd` passed Windows and Ubuntu install/start checks and the universal macOS DMG mount and startup check. Download the [Windows x64 installer](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47139033726/artifacts/15743090814), [macOS universal DMG](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47139033704/artifacts/15745390167), or [Ubuntu x64 installer](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47139033726/artifacts/15743990456).

Locally, 76 regression tests, navigation across 13 workspaces, and the dashboard checks at two sizes passed. With a mock serial port, the USB UI rejected an unsuitable patch before opening the port, then sent startup zero, required explicit test-level enablement, wrote only slot 37, and returned to zero on blackout. The Prayer service look was saved and reopened from its backup while disarmed and blacked out.

The Windows benchmark ran for approximately five seconds per quality and fixture count. The full patch remained loaded while the stage rendered pages of fixtures. Peak working-set and CPU values are from the test process. The maximum observed interval between mocked USB writes was 63 ms.

| Fixtures | FPS Performance / Realistic | CPU % of one core | Peak RAM MiB |
| ---: | ---: | ---: | ---: |
| 32 | 20.7 / 18.2 | 39.6 / 60.3 | 53.4 / 58.6 |
| 64 | 22.2 / 18.0 | 51.9 / 62.2 | 60.1 / 63.4 |
| 128 | 22.4 / 18.7 | 52.8 / 61.9 | 65.7 / 71.2 |
| 256 | 22.6 / 14.0 | 53.1 / 51.9 | 71.2 / 78.0 |
| 512 | 22.8 / 14.3 | 55.0 / 53.5 | 78.7 / 85.9 |
| 1,024 | 22.6 / 13.8 | 54.0 / 54.7 | 88.1 / 97.7 |

A separate 120.2-second continuous preview run recalled alternating cues across 1,024 fixtures and 32 simulated universes. It completed 477 decoding checks with matching Art-Net and sACN slots, averaged 29.9 FPS and 32.9% of one CPU core, and used 49.3–50.4 MiB working memory. UI callback lateness was 5.7 ms at the 95th percentile. These are simulated checks.
The ENTTEC production transport rehearsal accepts only in-memory sinks. Its multi-universe routing and partial-write tests do not change the isolated bench or moving-head acceptance gates.
Disarmed rehearsals can now use the Pixel Map, curve positions and favorite looks described in [Preview programming](../PREVIEW_PROGRAMMING.md). Neither the physical acceptance gates nor the earlier three-hour endurance evidence have changed.
The expanded three-hour workflow is separate from the earlier hosted run. A 12.2-second expanded scenario check completed with zero errors and exercised dynamic cue sampling, an operator sign-in, favorite recall, autosave recovery, and an observed simulated USB fault. This is a short check only.
