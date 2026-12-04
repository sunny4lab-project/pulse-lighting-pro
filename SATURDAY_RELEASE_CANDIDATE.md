# Pulse Lighting Pro v1.0 release candidate · December 5, 2026

**GO for disarmed rehearsal and to conduct the supervised isolated ENTTEC analyzer or single-channel dimmer test. NO-GO for live moving-head control and production network DMX.** Physical acceptance has no evidence yet. Use the existing approved lighting controller for the service.

## Previously completed

Build `79faf89` adds recoverable animated pixel and curve cues, show-specific favorite looks and search, offline operator accounts for privileged commands, signed RDM sensor parsing and authorized mock configuration, and a documented preview-only moving-head profile. All 95 local regressions, offline desktop acceptance, two-size dashboard verification and three platform build workflows passed. [Operator accounts](OPERATOR_ACCOUNTS.md) · [RDM compatibility](RDM_COMPATIBILITY.md)

- [Expanded Windows installer and demo](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47271496786/artifacts/15811401724)
- [Expanded Ubuntu installer](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47271496786/artifacts/15810912530)
- [Expanded macOS universal DMG](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47271496665/artifacts/15811396721)

The [expanded hosted endurance run](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47271496712) completed successfully on `79faf89` in 10,800.1 seconds. It recorded 3,506 cue recalls, 41,662 decoder and audio samples, 351 autosaves and operator switches, one observed injected short write, and zero unexpected errors. It averaged 16.5 FPS and 25.0% of one core. Working set began at 58.7 MiB, peaked at 58.8 MiB, and ended at 25.3 MiB. UI callback lateness was 26.214 ms p95 and decoder time was 0.343 ms p95. [Raw log artifact](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47271496712/artifacts/15821757924)

The responsive follow-up retains the reference dashboard at its desktop size. Small client areas add fixed GO, STOP, blackout, master, output status and workspace shortcuts. The Programmer can switch side panels, executor banks scroll horizontally, and long workspaces scroll independently. Window size and interface scaling are local preferences. The desktop test covers seven client sizes through 1536 × 1024, and geometry bounds are unit-tested through 4K. OS-level display scaling, Retina and multi-monitor behavior still need native visual acceptance.

Responsive installer build `1066bee` passed 97 regressions and all three platform packaging checks. A separate 800 × 600 interaction pass exercised the 13 enterprise workspace routes. A 30-second expanded local simulation recorded 109 decoder checks and zero unexpected errors. It averaged 9.3 FPS and 46.7% of one CPU core with 55.5 MiB peak working set and 64.695 ms p95 UI lateness. The short local run leaves rendering performance unresolved.

- [Responsive Windows installer and demo](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47400863150/artifacts/15877611309)
- [Responsive Ubuntu installer](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47400863150/artifacts/15878265688)
- [Responsive macOS universal DMG](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47400863165/artifacts/15878021668)

The preceding programming preview added an RGB/RGBW fixture-cell Pixel Map, a bounded cubic curve editor, global favorites and two Chauvet personalities. The expanded build adds animated cue storage and local role gates as described above. Physical ENTTEC and RDM, multi-emitter fixture mapping, full legacy authorization coverage, favorites exchange and broader manufacturer coverage remain open. [Programming guide and fixture sources](PREVIEW_PROGRAMMING.md)

Build `640b97e` passed 92 regressions, the two-process offline workflow, dashboard checks at both window sizes, and all three installer workflows. A 45.1-second baseline run with 32 fixtures completed 15 cue recalls and 180 decoder checks with zero errors. It averaged 29.9 FPS and 20.9% of one CPU core, with 47.6 MiB peak working set and 2.113 ms p95 UI lateness. This short baseline did not exercise the editor windows continuously.

- [Windows installer and demo](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47267860438/artifacts/15809248012)
- [Ubuntu installer](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47267860438/artifacts/15808559673)
- [macOS universal DMG](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47267860446/artifacts/15809627526)

The follow-up engineering build `ee35241` adds an in-memory, multi-interface ENTTEC transport rehearsal backed by the existing multi-attribute scheduler. A short write latches a fault and still attempts safe-state delivery on the other universe. This path accepts only memory captures and cannot arm production hardware. The local regression suite passed 89 tests, the two-process offline workflow passed, and all three platform builds and startup checks passed in CI.

- [Follow-up Windows x64 installer and demo](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47266776776/artifacts/15808849289)
- [Follow-up Ubuntu x64 installer](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47266776776/artifacts/15808648147)
- [Follow-up macOS universal DMG](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47266776740/artifacts/15808413807)

The next expanded endurance run remains pending. The earlier hosted result below does not cover pixel mapping, custom curves or operator sessions.

The earlier Saturday candidates added the 32-head simulation-only church demonstration, fixture allocation and preview placement, Easy Mode and cue favorites, autosaves and restart recovery, manual override, local preferences, and a separately gated multi-attribute simulation. Earlier tests covered the key executor, palette, timeline, remote and integration paths. The approved dashboard and stage remain in place.

## Final software checks

The release freeze adds CSV, TSV and JSON fixture migration to Patch Manager. It supports exact profile matching, group assignment and bulk updates by fixture name, and rejects a conflicting final patch before applying it. Imports force blackout and make the resulting show simulation-only. The existing isolated ENTTEC dimmer-only bench and simulated multi-attribute output remain separate.

- **87 automated regressions passed locally**, including fixture exchange round trips, invalid profiles and address ranges, and atomic conflict rejection.
- The offline prepare and recover test exercised both migration buttons on a 32-fixture project. It verified address and group changes, preserved stage placement, and played all seven service cues after recovery in a fresh process. On the final build, the two source desktop processes started in 924 and 900 ms and shut down cleanly.
- [CSV template](reference_artwork/patch_templates/virtual-patch.csv), [JSON template](reference_artwork/patch_templates/virtual-patch.json), and [fixture migration guide](FIXTURE_CONFIGURATION_GUIDE.md#fixture-patch-migration). Lightkey exchanges can be normalized from CSV/TSV. A real Lightkey export sample and native project compatibility remain unverified.

### Verified v1.0 installers

Build `3784e3e` passed the Windows, Ubuntu and macOS workflows. Windows and Ubuntu installed and exercised packaged startup on hosted runners. The universal macOS DMG passed mounted-app startup. The full simulated service workflow ran in separate source desktop processes. It remains pending as a step-by-step test inside the installed executable on the church computer.

- [Windows x64 installer and demo ZIP](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47265662565/artifacts/15809415508)
- [Ubuntu x64 installer](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47265662565/artifacts/15808801629)
- [macOS universal DMG](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47265662530/artifacts/15808746772)

The final build's 45.2-second 32-fixture simulation ran 15 cue recalls and 180 decoder checks with zero errors. It averaged 29.7 FPS and 32.0% of one CPU core. The working set began at 51.6 MiB and peaked and ended at 51.8 MiB. UI callback lateness was 5.066 ms p95 and decoder time was 0.375 ms p95.

### Previous verified installer build

Build `83be071` passed **83 regressions** and the Windows, Ubuntu, and macOS workflows. Windows and Ubuntu installed and launched the packaged app, then exercised the offline workflow in the source desktop app. The universal macOS DMG passed mounted-app startup. The Windows build includes the offline fixture profile and the installer ZIP includes the standalone 32-head demo.

- [Windows x64 installer and demo ZIP](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47262322148/artifacts/15807386776)
- [Ubuntu x64 installer](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47262322148/artifacts/15806477980)
- [macOS universal DMG](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47262322213/artifacts/15807012224)

A separate 45.1-second run of this candidate completed 15 cue recalls and 180 simulated decoder checks without errors. It averaged 29.8 FPS and 23.4% of one core, with 49.2 MiB initial and 49.3 MiB peak and final working set. UI callback lateness was 2.485 ms p95, and decoder time was 0.306 ms p95.

- The new **Hardware Diagnostics Center** opens from Network Center. It reads the simulated patch and existing USB bench status and exports JSON. It introduces no output route.
- Offline desktop automation loaded a bundled synthetic fixture profile, added 32 heads across four groups, checked collision-free addresses and unique stage positions, stored seven service looks, changed movement pattern and rate, and exercised simulated Follow Music and manual override. A separate app process recovered the autosave in blackout and played all seven cues. The diagnostic export confirmed the expected slot values and absence of an active bench. Network connect and send operations were disabled in this test.
- Mock transport tests still cover fixture-specific safe bytes, coarse/fine limits, shutter/strobe restrictions, blackout, watchdog failures and explicit rearming. Host write counts and short-write reporting have a direct regression test. These tests verify software only.

## Hosted three-hour soak

The [hosted Windows run](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47143025711) passed on build `159eee4`. It ran **10,800.2 seconds**, with **3,553 cue recalls**, **42,635 decoder checks and audio-reactive samples**, and **zero reported errors**. It averaged **26.4 FPS** and **28.5% of one CPU core**. Sampled working set began at and peaked at **56.2 MiB**, then ended at **17.3 MiB**. The measured change was **−38.9 MiB**. UI callback lateness was **9.746 ms p95** and decoder time was **0.313 ms p95**. This was an earlier build and used simulated receivers. [Raw soak artifact](https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/47143025711/artifacts/15762555161)

## Operator material and unresolved gates

- [Volunteer operating guide](SUNDAY_VOLUNTEER_GUIDE.md) and [fixture configuration guide](FIXTURE_CONFIGURATION_GUIDE.md).
- [Hardware diagnostics guide](HARDWARE_DIAGNOSTICS_GUIDE.md) and [Saturday hardware checklist](SATURDAY_HARDWARE_ACCEPTANCE.md).
- [Compatibility matrix](UNIVERSAL_INTEGRATION.md), [workspace control audit](WORKSPACE_ACCEPTANCE.md), and [troubleshooting](SATURDAY_TROUBLESHOOTING.md).
- The bundled offline profile is synthetic. Documented manufacturer-specific profiles, real receiver timing, signal loss behavior, moving-head safe states and a separate physical production gate remain required.
- Volunteer ease of use was exercised through scripted operator actions. No first-time human operator trial or physical network deployment was performed.
