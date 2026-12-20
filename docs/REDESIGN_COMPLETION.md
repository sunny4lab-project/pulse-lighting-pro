# Redesign completion round: handoff for Codex verification

Branch `ui/workstation-redesign`. The code under test is **86af27d7f995068453dc7b855c1e20f195c64895**; later
commits change documents and benchmark files only. All results below are **simulated or loopback**.
No physical DMX or RDM was transmitted, and output stayed disarmed throughout. This is not a
production release: it waits for Codex verification and the owner's approval.

## 1. Workspaces and Figma

The Figma file still has three approved Studio Workbench / Performance Deck / Guided Setup frames:
80:1036 (Hardware), 80:1358 (Live) and 80:1485 (Setup). All three are implemented in the production
application. The other workspaces have no approved frame, and no replacement layouts were invented
for them. They keep their earlier Figma layouts (48:906, 53:907–53:1262, 73:549/73:734) inside the new
shell, themes and scaling, now without clipping at 1280 × 720 and 1366 × 768.
**The redesign is therefore not complete.** The exact frames needed, with every control each page
must keep, are listed in [FIGMA_FRAMES_REQUIRED.md](FIGMA_FRAMES_REQUIRED.md) (18 items).

## 2. Production UI

| Requirement | Result |
| --- | --- |
| No clipping at 1280 × 720 and 1366 × 768 | `verify_small_screens.py` visits Live, Setup and all 15 Program pages in the real console. **0 problems at 100 % text**, in Midnight and in Studio Light. At 125 % text, 21 and 16 small items remain (labels and buttons a few pixels short, Show Control / Timeline / Effects slightly wider than the window, reachable by scrolling); they are listed in `docs/release/small_screens_125.json` |
| How it was fixed (no redesign) | `fluid_text.py`: long hint lines wrap, side-by-side button rows continue on a second line, wide tables narrow their columns, and captions shorten in steps ("Fit stage" → "Fit", "Perspective" → "3D"). Each change is undone when the window is wide again. Page headers put their actions under the title when both do not fit. Fixture pool tiles size their columns to the names. The Visualizer side panel scrolls. Hardware summary cards wrap to their share of the page |
| Blackout, Output, Master accessible | Checked on every page at both sizes by the same script |
| Fixture labels in the visualizer | Measured and placed clear of markers (previous round, 14d8a00). Still correct in the screenshots |
| Themes and scaling | All five themes and 100–200 % unchanged. Packaged Linux app: text-size change 169–669 ms, theme change 119–159 ms (`interface-timing-linux-packaged.json`) |
| Sign-in interruptions | The idle lock no longer interrupts a running show. While output is live or the timeline runs, the operator's session is kept alive. Lock console and Switch operator still end it, and a locked console is never unlocked by a show (`test_local_operators.ShowKeepsSessionTests`). Trusted Workstation, remembered operator, the 5-minute Administrator step-up, and Blackout / Output OFF without sign-in are unchanged |
| Saved shows and hardware configuration | `verify_show_compatibility.py` and `verify_config_persistence.py` passed (3696035 shows, the operator's Light-Preset.json and a copy of the Mac settings). Closing the app now always saves the mode, page and layout; before, they were saved only once the window had reported its size |
| Production application | `PulseLightingPro --version` prints the source revision recorded at build time (`build_info.json`). The packaged self-test fails if that record is missing. First start opens Fixtures; later starts reopen the last mode (checked on the installed package) |

## 3. Hardware and fixture intelligence (simulated)

| Item | Where | Evidence |
| --- | --- | --- |
| Automatic USB interface detection | `usb_dmx.py` (descriptor families, identity probe, automatic driver) | test_usb_dmx (35), verify_hardware_output |
| RDM discovery and identification | `rdm_discovery.py`, `enttec_rdm.py`, `rdm_fixture_info.py` | test_rdm_discovery_line (11), test_rdm_fixture_info (11), test_rdm_serial_timing (4), verify_rdm_rig |
| Manufacturer, model, personality matching | `rdm_import.py`, `fixture_intelligence.py` | test_rdm_import (36): no match without an RDM identity or with another personality or footprint; test_fixture_profiles: unknown manufacturer gets no suggestion |
| Fixture profile import | `fixture_formats.py`, `profile_library.py`, Lightkey import | test_fixture_profiles (13), test_lightkey_import (6), test_patch_exchange (4) |
| Guided identification of non-RDM fixtures | `fixture_commissioning.group_plan` address check (one fixture lit at a time; the operator confirms) | test_fixture_commissioning (12) |
| Automatic universe routing | `quick_output.auto_assign`; assignments follow the interface by serial | test_quick_output (13), test_usb_dmx assignment tests |
| ENTTEC DMX USB Pro | `usb_dmx.py`, `production_enttec.py` | protocol and emulated-widget tests; physical RDM discovery recorded 2026-12-08 (earlier) |
| Art-Net and sACN | `network_dmx.py`, `network_nodes.py` | test_network_dmx, test_network_nodes (10), verify_live_show (Art-Net loopback) |
| DMX channel monitoring | `hardware_monitor.py`, `dmx_monitor.py` | verify_workspaces, test_hardware_milestone (17) |
| Connection failure and recovery | `output_controller.py`, `installation_output.py` | verify_hardware_output recover, verify_offline_acceptance |
| No guessed channel mappings | Undocumented channels are held, never driven; RDM slot names do not build a profile | test_fixture_profiles, test_rdm_fixture_info, test_fixture_commissioning |

## 4. Integration Center (`verify_integrations.py`, real console, 16/16)

| Integration | How exercised | Result |
| --- | --- | --- |
| OSC | Loopback UDP into the console | master, cue, tempo, blackout work; an unknown address is rejected; output stays disarmed |
| Stream Deck plugin | Its addresses decoded by the console; `integrations/test_streamdeck.mjs` (Node 22) | passed |
| Bitfocus Companion | Generic OSC paths (`/pulse/cue/1/2`) in loopback | cue fired |
| MIDI | Console decoder, no port | CC 7 → Master, notes 36–45 → cues |
| Ableton Live | MIDI clock (simulated) → 125.0 BPM; its notes fire cues | supported through MIDI |
| Timecode | MTC quarter frames → 01:02:03:04 · 25 fps, shown on the card; LTC biphase decoder | passed |
| Browser and tablet remote | `verify_remote_browser.py`, Playwright 1.66.1 + Chrome for Testing 158 | passed |
| **ProPresenter network API** | — | **Not supported.** Listed under "Not available in this version"; use ProPresenter's MIDI output or Companion → OSC |
| **Ableton Link** | — | **Not supported.** Listed; Ableton tempo arrives as MIDI clock |
| No false status | After the paths are stopped, no card reports a connection | passed |

The macOS universal release build does not bundle the MIDI backend (unchanged); its MIDI card says
"Not available". The Windows, Ubuntu and local Linux builds include it.

## 5. Performance (Linux/X11, source run, 15 s per size: `benchmark_completion_86af27d.json`)

| Fixtures | Idle CPU | Idle RSS | Active CPU | Active RSS | DMX rate | Jitter | Max interval | Late / dropped |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 8 | 1.8 % | 69.8 MB | 3.2 % | 70.6 MB | 25 Hz | 0.09 ms | 40.4 ms | 0 / 0 |
| 32 | 1.6 % | 70.2 MB | 4.1 % | 71.6 MB | 25 Hz | 0.17 ms | 41.1 ms | 0 / 0 |
| 128 | 1.7 % | 71.0 MB | 7.4 % | 74.5 MB | 25 Hz | 0.36 ms | 42.7 ms | 0 / 0 |
| 512 | 1.7 % | 73.8 MB | 17.8 % | 84.8 MB | 25 Hz | 2.25 ms | 47.5 ms | 0 / 0 |
| 1 024 | 1.8 % | 77.8 MB | 28.8 % | 98.6 MB | 25 Hz | 6.63 ms | 59.3 ms | 0 / 0 |

The 1 024-fixture pacing regression was caused by full garbage-collector passes during output (fixed
in ab2a850; 0 late and 0 dropped here). Startup takes 0.51 s in process and 0.93 s wall time.

For GUI redraws, every page was measured idle for 5 s: 0 widget reconfigurations per second, except
Hardware, whose node table was rebuilt every refresh (now only on change). Pages that do not show the
stage draw nothing.

**Windows and macOS runtime were not measured**: no Windows machine or macOS shell was reachable from
this workspace. Run `packaging/build_local_windows.ps1` or `packaging/build_local_macos.sh` on the
machine; each builds the package, runs the self-test and writes `interface-timing-*.json`.

## 6. Local production build

| Item | Value |
| --- | --- |
| Source revision | 86af27d7f995068453dc7b855c1e20f195c64895 (`git archive` of that commit) |
| Builder | Ubuntu 24.04 cloud workspace, Python 3.12, PyInstaller 6.22.3 (no hosted runner, no paid build) |
| Executable | `dist/PulseLightingPro/PulseLightingPro` (sha256 6d6710a4…0ec16157) |
| Installer | `installers/PulseLightingPro-Ubuntu-x64.deb` (sha256 5c3f5217…6c68808) |
| `--version` (installed) | `{"revision": "86af27d7…", "source": "packaged", "built": "2026-12-20T03:04:23Z"}` |
| Startup | Installed `--smoke-test` passed, also with the system Inter removed |
| Operation and shutdown | The installed app opened Fixtures on first start; LIVE was clicked; WM_DELETE_WINDOW closed the process cleanly and saved the mode; the second start opened Live |

## 7. Regression at 86af27d

- Unit tests: 516 OK, and 516 OK with the system Inter excluded.
- verify_workspaces, verify_rdm_rig (simulated), verify_priority_controls, verify_show_restart,
  verify_saturday_preview, verify_virtual_church, verify_offline_acceptance, verify_reference_dashboard,
  verify_stage_visualizer, verify_preview_websocket, verify_integrations, verify_hardware_output recover
  (mock USB and loopback), verify_live_show (operator show, Art-Net loopback), verify_remote_browser
  (Playwright), verify_show_compatibility, verify_config_persistence and verify_small_screens: **all passed**.

## 8. Remaining defects and limits

1. **Workspaces without approved Figma frames** keep their earlier layouts (see §1 and the frame list).
2. **Fixtures → Fixture controls with a selection at 1280 px** is dense. Tabs now fit on two rows, but
   the intensity card caption, the preview's Test / Home buttons and the narrow pan/tilt pad are still
   tight (needs frame #3, 1280 × 720 variant).
3. **125 % text on 1280 × 720 / 1366 × 768:** 21 / 16 small truncations, plus three pages that scroll
   sideways by up to 20 %.
4. **Windows and macOS** builds, runtime benchmarks and interface timing were not run: no environment.
5. **Semi Bold renders as Bold** (Tk supports normal and bold only).
6. **ProPresenter API and Ableton Link** are not implemented (stated in the app).
7. **The macOS universal build has no MIDI backend.**
8. **Physical hardware** was not tested in this round; physical acceptance stays a separate,
   supervised session.
