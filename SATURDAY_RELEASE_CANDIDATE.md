# Saturday release candidate · December 5, 2026

**GO for disarmed rehearsal and to conduct the supervised isolated ENTTEC analyzer or single-channel dimmer test. NO-GO for live moving-head control and production network DMX.** Physical acceptance has no evidence yet. Use the existing approved lighting controller for the service.

## Previously completed

The earlier Saturday candidates added the 32-head simulation-only church demonstration, fixture allocation and preview placement, Easy Mode and cue favorites, autosaves and restart recovery, manual override, local preferences, and a separately gated multi-attribute simulation. Earlier tests covered the key executor, palette, timeline, remote and integration paths. The approved dashboard and stage remain in place.

## Final software checks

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
