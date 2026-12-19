# Redesign corrective round

Branch `ui/workstation-redesign`. This round starts at 91f4466. All results are **simulated or loopback**. No physical DMX or RDM was transmitted, and physical output stayed disarmed throughout.

## Changes

| Item | Commit | Result |
| --- | --- | --- |
| 1. Stage labels overlap | 14d8a00 | `stage3d.place_label` measures each label as it is drawn (`canvas.bbox`). A label that would overlap a marker, another label or the canvas edge is dropped. Tested at 100 % and 200 % text size. |
| 2. Live at 1280×720 / 1366×768 | 9174708 | Short screens use tighter key styles. Playback and Quick looks sit side by side when their measured widths fit. Every key is visible without scrolling. `FitScroll` re-grids a canvas that Tk left unmapped, which had caused a blank Live page at 125 %. |
| 3. Scaling/theme timing on Windows | b4a696c | **Not measured: no Windows machine is available.** `PulseLightingPro --measure-interface OUT.json` measures the installed app. `packaging/build_local_windows.ps1` runs it automatically. The packaged Linux build measured scale changes ≤ 378 ms and theme changes ≤ 599 ms (first Live switch; later switches 155–193 ms). |
| 4. Figma font | 6ebb2b1 | Inter 4.1 (rsms/inter release zip) is bundled in `fonts/Inter` with its SIL OFL 1.1 licence (`THIRD_PARTY_NOTICES.md`). Each process registers it privately (Windows `AddFontResourceExW`, macOS `CTFontManagerRegisterFontsForURL`, Linux fontconfig). It was verified with the system Inter excluded. Tk has no semibold, so Semi Bold renders as Bold. |
| 5. 1 024-fixture pacing | ab2a850 | Repeated runs of 3696035 gave 11–15 late frames, so this was spread rather than a new regression. The root cause was full garbage-collector passes holding the GIL during `_tick`. The show is now frozen for the collector while output runs, and the threshold is restored on stop. Final benchmark: 0 late, 0 dropped, max interval 59.5 ms. |
| 6. Browser remote (Playwright) | — | `verify_remote_browser.py --browser-path /usr/bin/google-chrome` passed with Playwright 1.66.1 and Chrome for Testing 158. Covers expiry, reload, permissions, blackout and revocation. |
| 7. Integration Center | 871348b | Every card's Settings button opens the page that holds its controls. Tests run OSC start and stop with a `/pulse/master` message reaching the master, plus tap tempo and MIDI discovery with and without the MIDI backends. Timecode opens the LTC settings. |
| 8. Show and settings compatibility | 4828ed8 | `verify_show_compatibility.py`: a 3696035 show and the operator's Light-Preset.json open and re-save unchanged. The only addition is `timeline_settings` with its defaults, and 3696035 reopens the re-saved files. `verify_config_persistence.py` on a copy of the operator's settings: preferences, accounts DB, USB assignments and fixture profiles are kept. Theme, size and layout persist through close, and the old revision reads them. |
| 9. Production application | 4828ed8 | The redesign is in `enterprise_console.py`, the packaged entry point, not a separate prototype. `--smoke-test` on the packaged binary checks the Live, Program and Setup shells, the Integration Center and the bundled font. `test_production_entry.py` covers the same entry point. Later starts reopen the last mode. |
| 10. Lighting functionality | — | Full suite: 506 tests OK, also OK with the system Inter excluded. All verify scripts pass (list below). |

## Verification at 3d15685

`verify_workspaces`, `verify_rdm_rig` (simulated rig), `verify_priority_controls`, `verify_show_restart`, `verify_saturday_preview`, `verify_virtual_church`, `verify_offline_acceptance`, `verify_reference_dashboard`, `verify_stage_visualizer`, `verify_preview_websocket`, `verify_hardware_output recover` (mock USB and loopback), `verify_live_show` with the operator show (Art-Net loopback), `verify_remote_browser`, `verify_show_compatibility`, `verify_config_persistence`: all passed.

Benchmark (`docs/release/benchmark_corrective_b4a696c.json`, 15 s per size, Linux/X11, source run):

| Fixtures | Idle CPU | Active CPU | Active RSS | Jitter | Late/dropped |
| --- | --- | --- | --- | --- | --- |
| 8 | 2.0 % | 3.9 % | 70.5 MB | 0.21 ms | 0/0 |
| 32 | 2.0 % | 5.0 % | 71.4 MB | 0.12 ms | 0/0 |
| 128 | 2.0 % | 9.3 % | 74.5 MB | 0.61 ms | 0/0 |
| 512 | 2.0 % | 21.8 % | 83.8 MB | 3.38 ms | 0/0 |
| 1 024 | 1.8 % | 34.4 % | 99.2 MB | 8.88 ms | 0/0 |

## Remaining defects and limits

- Program pages other than Hardware still use their earlier layouts inside the new shell. They are waiting for Studio Workbench Figma frames and have not been redesigned without them.
- Windows scaling/theme timing and the local macOS/Windows acceptance builds were not run: there is no Windows machine, and no macOS shell is reachable. Run `packaging/build_local_macos.sh` or `packaging/build_local_windows.ps1` on the target machine.
- Semi Bold renders as Bold (Tk limitation).
- Physical hardware was not tested in this round.
