# Pulse Lighting Pro 0.1.0 — release candidate 1

Release candidate for supervised evaluation. **Not a stable release** and not yet accepted on physical DMX hardware.

## In this candidate

- Approved enterprise interface (Figma): Dashboard, Fixtures, Patch, Effects, Timeline, Show Control, Visualizer, platform bar and status bar.
- Realistic 3D stage visualiser: GPU renderer on hardware GPUs (Windows, Ubuntu) with automatic vector fallback; adaptive frame rate.
- Patch conflict suggestions, live preflight checklist, GO paused on output faults with explicit re-arming.
- Hardware Manager:
  - automatic USB DMX discovery and identification by protocol family;
  - automatic driver selection, universe assignment for several interfaces, Connect/Disconnect and communication status;
  - RDM discovery on supported interfaces;
  - Art-Net node discovery (ArtPoll) and sACN receivers by IP;
  - hardware report export for acceptance.
- Output drivers: ENTTEC DMX USB Pro and compatibles, ENTTEC DMX USB Pro Mk2 (port 1), DMXking ultraDMX Micro, Open DMX / raw FTDI, unicast Art-Net and sACN. See `DRIVER_COMPATIBILITY.md`.
- Installation Output takes routes from Hardware Manager; no JSON preparation is needed.
- Effects and Pixel Map drive physical output: movement, intensity, colour and Pixel Map run through one resolved lighting state shared by the Visualizer and armed USB, Art-Net and sACN output, inside each fixture's reviewed ranges. Strobe is sent only when a fixture's review lists it. Blackout overrides every effect.
- macOS universal (arm64 + x86_64) DMG with local-network permission text.

## Verification so far

- Unit tests and workspace acceptance scripts on Python 3.12 and 3.13.
- CI builds, installs and runs the Windows installer, the Ubuntu package and the macOS app; installed-app self-tests, USB discovery reports and screenshots.
- The universal macOS workflow checks that every binary has both architecture slices, runs the app natively and under Rosetta (when available), and launches it through LaunchServices.

## Not yet verified

- Any physical DMX interface, fixture, RDM responder, Art-Net or sACN node. Use `HARDWARE_ACCEPTANCE_CHECKLIST.md`.
- The real GPU renderer on a hardware GPU (CI machines have software rendering only).
- Signed and notarised builds: no signing certificates are configured. The signed macOS path (hardened runtime, entitlements) is prepared but has not run.

## Known limitations

- ENTTEC Pro Mk2 port 2 needs ENTTEC's private API key: unsupported. Mk2 RDM is not offered.
- DMXking RDM, Open DMX RDM, uDMX and DMX4ALL: unsupported.
- sACN receivers cannot be discovered (E1.31 has no receiver discovery); add them by IP.
- The universal macOS build uses the vector 3D renderer (no universal GPU libraries).
