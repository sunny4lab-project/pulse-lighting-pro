# Phase 4: Sunday service readiness (RCN Houston)

Branch `service/phase4-candidate`, created from `ui/workstation-redesign` at `5bf1b0d`. Nothing is
merged into `main` or `initial-v0.1-prototype`, and PR #1 is untouched. This is a **service
candidate, not a release**: it is not production-ready until Codex has verified it independently
and the owner has approved it after a supervised rehearsal on the rig.

Code revision: see the last commit on the branch (`git log -1`). The packaged app reports the
revision it was built from with `--version` and in its smoke test.

How each result was obtained is tagged in every table:

- **Physical**: observed on the owner's rig. Every physical result here is *reported by the owner*; Claude did not observe the fixtures.
- **Loopback**: Art-Net or sACN sent to 127.0.0.1 and received again in the same machine.
- **Simulated**: mock USB widgets in the test process, or no output at all.
- **Not tested**: not run in any form.

## 1. Requirement status

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1.1 | Large GO, Previous, HOLD / Resume, Stop | PASS (simulated) | Live deck; test_performance_deck, test_service_template |
| 1.2 | Grand master, BLACKOUT, Output ON/OFF always visible | PASS (simulated) | Top bar on every page; verify_reference_dashboard |
| 1.3 | Current and next cue | PASS (simulated) | Deck cards (kept at 1280×720 as in Figma 87:2237) |
| 1.4 | Cue progress and fade countdown | PASS (simulated) | Progress bar plus "Fading · 1.4 s left", "HOLD", "Next cue follows in …" |
| 1.5 | Fixture and universe connection status | PARTIAL | The deck shows fixture and universe counts and the output state, and Show Control shows each universe with its measured frame rate. Per-fixture RDM presence is not shown live (no RDM traffic during a show, by design). |
| 1.6 | Active effects indicator | PASS (simulated) | "N effects running" under the deck |
| 1.7 | Quick access to groups and to colour, intensity and position presets | PASS (simulated) | Looks / Group levels / Presets tabs. Presets come only from what the show holds. |
| 1.8 | Configurable quick looks | PASS (simulated) | Show › Service template…; saved with the show |
| 1.9 | Fullscreen, collapsible panels, keyboard shortcuts | PASS (simulated) | F11, Ctrl+\\, Live panel toggles, the shortcut table in `OPERATOR_QUICK_START.md` |
| 1.10 | Clear live vs preview distinction | PASS (simulated) | Green outline and "output live" while driving the rig; "Preview only — physical output is OFF" otherwise |
| 1.11 | Volunteer-friendly | PARTIAL | One-page quick start. Not yet tried by a volunteer. |
| 2.1 | Service order of 12 parts | PASS (simulated) | `service_template.py`; Create service show writes one cue per part |
| 2.2 | Editable colour, intensity, position, effect and transition per look | PASS (simulated) | Service template editor; validated input |
| 2.3 | Ten quick looks | PASS (simulated) | Warm white … Blackout; keys 1–0 |
| 2.4 | Owner's show and calibration never overwritten | PASS (simulated) | Create service show refuses the open file, writes a new one and restores the session; a test checks the open show's file is byte-identical afterwards |
| 3.1 | Fixture intelligence list | PARTIAL | Previous rounds' features are kept. The RGB discrepancy is explained in §3. |
| 3.2 | RGB discrepancy investigated before any change | PASS | §3. No profile or show was edited. |
| 4.1 | Simultaneous effect layers, crossfades, release, undo/redo | PASS (simulated) | Existing suite plus quick looks as undoable steps |
| 4.2 | Tap tempo | PASS (simulated / loopback) | OSC tempo and MIDI clock in verify_integrations |
| 4.3 | Blackout overrides everything | PASS (simulated, loopback) | verify_live_show (loopback): every dimmer 0 while output keeps running |
| 5.1 | DMX timing defect (late frames, 63 ms, heartbeat expiry) | PARTIAL | Two causes fixed and measured on Linux: interpreter contention, and a late frame after every blackout, which the rehearsal found. Up to 512 fixtures: 0 late frames, quiet and under load. Windows and macOS are **not measured on those systems**. See §4. |
| 5.2 | Rapid switching, resize, theme, saves, remote while output runs | PASS (simulated, Linux) | `benchmark_console --concurrent`; service rehearsal |
| 5.3 | Disconnect / reconnect returns in blackout, no auto-enable | PASS (simulated) | test_fixtures_workspace (reconnect reopens in blackout); physical unplug **not tested** |
| 5.4 | Long playback | PASS (simulated, Linux) | 110 minutes: no faults or errors, +2 MB RAM; 82 late frames led to the blackout fix. After the fix, 30 minutes with 0 late frames. §4.3 |
| 6.1 | Trusted workstation, no idle lock during playback | PASS (simulated) | test_local_operators (idle lock waits while a show runs) |
| 6.2 | Offline operation | PASS (simulated) | verify_offline_acceptance |
| 6.3 | Blackout and Output OFF without signing in | PASS (simulated) | Sign-in prompt states it; tests in test_fixtures_workspace |
| 6.4 | Workspace and preferences restored | PASS (simulated) | verify_config_persistence with a copy of the owner's settings folder |
| 7.1 | Save / Save As / Save a copy / duplicate | PASS (simulated) | test_show_storage |
| 7.2 | Backups, autosave retention, crash and unsaved recovery | PASS (simulated) | .bak on every Save; N retained snapshots; recovery opens with output off; verify_show_restart |
| 7.3 | Show compatibility | PASS (simulated) | verify_show_compatibility on copies of both owner shows: every section unchanged on open and save |
| 8.1 | Live and service-critical pages per the review frames | PASS (simulated) | Live 87:2237, Show Control 86:2243, Executors 87:1186. Comparison screenshots in `docs/release/figma/`. |
| 8.2 | Other review frames | **NOT DONE** | Listed in §6 (defects D1). No replacement designs invented. |
| 8.3 | Clipped fixture names | PASS (simulated) | Pool tiles keep the fixture number: "Mini 7x40…3" instead of eight "Mini 7x40W" |
| 8.4 | Inaccessible saved-view thumbnails | PASS (simulated) | Cards wrap onto rows; a ⋯ button gives Update / Rename / Delete without right-click |
| 8.5 | Five themes; 1280×720 to 2560×1440; Retina; 100–200 % | PARTIAL | 0 layout problems for all five themes at 1280×720 and 1920×1080; 0 at 100 % for all five sizes; 0 at 150 % (1920×1080). 2 short hint labels clip at 175–200 % (D6). Not checked on a real Retina screen (simulated 2880×1800 at 200 %). |
| 9.1 | OSC, Stream Deck, Companion | PASS (loopback) | verify_integrations 16/16 |
| 9.2 | MIDI, Ableton MIDI clock, MTC, LTC | PASS (simulated) | verify_integrations (no real MIDI port or audio interface) |
| 9.3 | Browser remote | PASS (loopback) | verify_remote_browser with Chrome: expiry, reload, permissions, blackout, revocation |
| 9.4 | Art-Net, sACN | PASS (loopback) | verify_live_show, test_network_dmx |
| 9.5 | Audio-reactive | PASS (simulated) | Existing unit tests; no audio interface used |
| 9.6 | ProPresenter, Ableton Link | Unsupported (shown as such) | Listed under "Not available in this version"; no control claims a connection |
| 9.7 | Missing macOS MIDI | PARTIAL | Root cause: python-rtmidi ships no universal2 wheel. The hosted workflow now merges the arm64 and x86_64 wheels. The local Mac build is arm64-only and installs the native wheel, so MIDI is included. **Not yet checked on the Mac.** |
| 10.1 | Benchmarks at 8 / 32 / 128 / 512 / 1024 fixtures | PASS (Linux, simulated) | §4 and `docs/release/benchmark_phase4_*.json` |
| 10.2 | Rehearsal longer than a service | PASS (simulated, Linux) | 110 minutes before the fix, 30 minutes after; §4.3 |
| 10.3 | Windows and macOS compared separately | **NOT TESTED** | The local build scripts write `installers/benchmark-windows.json` and `benchmark-macos.json` on those machines |
| 11.1 | macOS Apple Silicon installer | NOT TESTED | Owner builds locally: `bash packaging/build_local_macos.sh` |
| 11.2 | Windows installer | NOT TESTED | Owner builds locally: `packaging\build_local_windows.ps1` |
| 11.3 | Linux package from the final revision | PASS | `--version` reports the revision; smoke test passed (§5) |
| 12.1 | Backups, previous installer, rollback, single DMX owner | PASS (documented) | §7 |
| 12.2 | Supervised rehearsal, physical blackout and communication-loss checks | **NOT TESTED** | Owner, on the rig, before a Sunday (§7.4) |

## 2. What changed in Phase 4

- **Live deck**: quick looks from the service template, Group levels and Presets tabs, fade
  progress and countdown, effects and output status, the green "live" outline, the keyboard map.
  At 1280×720 the layout follows Figma 87:2237: playback beside the quick looks, with current and
  next cards.
- **Service template** (`service_template.py`, `service_editor.py`): twelve service parts and ten
  looks, editable, saved in the show (a `service` key that older builds ignore). **Create service
  show…** writes a new file.
- **Show Control** to review frame 86:2243. Columns are Cue / Name / In / Out / Delay / Follow / FX,
  with no clipped headings. Previous / GO / HOLD / STOP sit under the stack. A Live preflight
  checklist goes with Open output arming, then Programmer override and a per-universe output
  monitor that shows the measured frame rate.
- **Executors** to review frame 87:1186: one bank card and ten strips that share the width. There is
  no sideways scrolling at 1280 px, and the keys keep their size at 200 %.
- **Storage**: Save show (Cmd/Ctrl+S, keeps `.bak`), Save show as (Shift), Save a copy.
- **Timing** (commit `f99d822`): §4.
- **Profiles**: a same-name profile is never replaced silently; the old one moves to `superseded/`.
  When the show's tested mapping differs from the library profile, patching asks which to use.

## 3. Fixture RGB discrepancy (investigated, nothing changed)

| Source | Red | Green | Blue | White | Ch 8 | Ch 12 |
|---|---|---|---|---|---|---|
| `Light-Preset.json` (13 Dec) and both library profiles | 8 | 9 | 10 | 11 | Red | Linear CTO |
| `Light-Preset-corrected.json` (17–18 Dec, physically tested) | 9 | 10 | 11 | 12 | unassigned | — |

On 17 Dec "White lit blue" on the rig with the original map, which fits a one-channel offset. The
owner approved the remap in a corrected *copy* of the show, and all eight heads (addresses 1, 20,
39, 58, 77, 96, 115, 134) then matched colours. The library profiles were not edited, so a head
patched from the library today would receive the old map. Pulse now offers the show's tested
mapping at patch time. Whether to correct the library profiles is the owner's decision; Pulse
keeps any replaced profile under `superseded/`.

## 4. Performance and stability (Linux, this VM)

Machine: 2-core cloud VM, Xvfb, Python 3.12. The output is simulated: mock ENTTEC widgets in the
process plus Art-Net / sACN on 127.0.0.1. A frame is *late* when it comes more than 60 ms (1.5 ×
40 ms) after the previous one. The watchdog keeps its normal setting in every run.

### 4.1 The timing defect

Root cause found on Linux: the output thread competed with the Tk thread for the interpreter.
Python's default 5 ms switch interval, combined with long Tk redraws, delayed frames past 60 ms.
Native file dialogs also stopped the Tk keepalive, so the 2 s heartbeat could black out the rig while
a Save dialog was open.

Fixes (`output_scheduling.py`, `quick_output.py`), active only while output runs:

- a 1 ms interpreter switch interval;
- a raised output-thread priority (macOS QoS user-interactive; Windows THREAD_PRIORITY_HIGHEST);
- Windows `timeBeginPeriod(1)`;
- macOS App Nap off (an NSProcessInfo activity, plus `NSAppSleepDisabled` in the bundle);
- the keepalive kept alive around every native dialog.

Each step fails soft and reports what took effect. Fault detection is unchanged.

| 1024 fixtures, 15 s | Late / dropped | Longest interval | Heartbeat fault |
|---|---|---|---|
| Before, quiet | 2–3 / 2–3 | 63.6–68.3 ms | none |
| Before, operator load | 4 / 4 | 69 ms | none |
| After, quiet (3 runs) | 0 / 0 | 58.0–59.6 ms | none |
| After, operator load (3 runs) | 0 / 0 | 57.3–58.4 ms | none |

"Operator load" means a workspace switch, cue GO, effect change, show save, level change, window
resize or theme change every 0.4 s. The longest Tk stall was 327–354 ms, during theme changes. The
Windows timer path and macOS App Nap path have unit tests with mocks only. **They are not measured on
Windows or macOS.**

### 4.2 Benchmarks by rig size

Startup to the first idle main loop: 1.02 s (fresh process).

| Fixtures (universes) | Idle CPU | Output-on CPU | Under operator load CPU | RAM idle → output on | Workspace switch median / max | Late / dropped (quiet) | Longest interval (quiet) | Late / dropped (load) | Longest interval (load) | Write errors | Longest Tk stall (load) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 8 (1) | 1.9 % | 4.1 % | 16.7 % | 69.8 → 72.5 MB | 37.0 / 127.6 ms | 0 / 0 | 41.7 ms | 0 / 0 | 40.8 ms | 0 | 366.1 ms |
| 32 (1) | 1.9 % | 5.3 % | 20.8 % | 70.2 → 72.8 MB | 45.7 / 186.5 ms | 0 / 0 | 41.3 ms | 0 / 0 | 42.3 ms | 0 | 419.2 ms |
| 128 (2) | 2.0 % | 10.6 % | 23.6 % | 71.2 → 74.2 MB | 49.9 / 143.6 ms | 0 / 0 | 41.9 ms | 0 / 0 | 41.9 ms | 0 | 353.5 ms |
| 512 (8) | 2.0 % | 23.9 % | 36.9 % | 74.0 → 87.3 MB | 39.3 / 286.5 ms | 0 / 0 | 50.8 ms | 0 / 0 | 49.5 ms | 0 | 435.1 ms |
| 1024 (16) | 2.1 % | 39.3 % | 56.4 % | 75.6 → 99.1 MB | 88.1 / 322.6 ms | 2 / 2 | 68.0 ms | 0 / 0 | 58.8 ms | 0 | 343.1 ms |

Data: `docs/release/benchmark_phase4_e334177.json` (15 s per size). The machine is idle apart from
the benchmark, which runs output and the operator-load script in the same process.

- Up to 512 fixtures (8 universes): no late frames, with or without operator load.
- At 1024 fixtures (16 universes) on this 2-core VM: 2 late frames (68 ms) in the quiet run and 0
  under load. The earlier three runs had 0. 1024 fixtures is at the edge of this machine; the service
  rig has 8 heads on 1 universe.
- RAM stays at 70–100 MB. The longest Tk stall (about 0.35–0.44 s) is a theme change; output
  continues during it.

### 4.3 Service rehearsal

A 110-minute rehearsal (longer than a service) ran with output on throughout: 32 fixtures, mock
ENTTEC plus Art-Net / sACN loopback, the normal watchdog, and `verify_service_rehearsal.py`. Every
2.5 s it did one of the following, in a fixed rotation:

- GO, Previous, or HOLD then Resume;
- a quick look;
- add an effect, or stop effects;
- a group master change, or a grand master change;
- blackout on, check, then off;
- an OSC remote command (master, or a cue).

It also saved the show (.bak) and an autosave snapshot every minute.

| Result | Value |
|---|---|
| Frames sent | 165,050 at 25.0 Hz, jitter 0.08 ms |
| Output faults, heartbeat expiries, write errors | 0, 0, 0 |
| Blackouts (165): output kept running and dark every time | 165 / 165 |
| Errors in any operator action (go 825, look 330, saves 110, remote 330, …) | 0 |
| Memory | 68.1 → 70.1 MB (+2.0 MB over 110 min); Tk widget count unchanged (1973) |
| Longest Tk stall | 25.7 ms |
| CPU (mean, one core) | 5.6 % |
| **Late frames** | **82 (0.05 %), each one interval (≤ 79 ms)** |

**Defect found and fixed.** The 82 late frames were not caused by the GUI: the Tk thread never stalled
more than 26 ms. A traced 8-minute run put every late frame within 80 ms after a blackout. Blackout
wakes the output loop so the safe frame goes out at once. That extra frame used up the next
scheduled slot, so the following frame came up to ~79 ms later.

The same loop drives physical output (`InstallationOutput`), so the rig had the same gap after each
blackout. Fixed in `production_preview.py` (commit `e334177`): the schedule stays where it was after
an early wake. A regression test fails on the old code and passes on the new.

After the fix: a 30-minute rehearsal with the same script had **0 late and 0 dropped frames** in
45,095 frames. The longest interval was 45.0 ms, with 45 blackouts, 0 faults, 0 errors and RAM
67.7 → 69.5 MB. The 110-minute run has not yet been repeated on the fixed code, so that is the first
Codex check.

Data: `docs/release/rehearsal_110min_53b0b2f.json` (revision `53b0b2f`, before the fix) and
`docs/release/rehearsal_30min_e334177.json` (after).

### 4.4 Test runs on the final code (`e334177`)

- Unit tests: 545 passed (`python3.12 -m unittest discover -p 'test_*.py'`, Xvfb).
- Verify scripts, all passed:
  - workspaces, priority_controls, rdm_rig, show_restart, saturday_preview, virtual_church,
    offline_acceptance, reference_dashboard, stage_visualizer, preview_websocket, integrations (16/16);
  - hardware_output recover (mock USB and loopback);
  - live_show on a copy of the owner's corrected show and profiles (Art-Net loopback);
  - show_compatibility on copies of both owner shows;
  - config_persistence on a copy of the owner's settings folder;
  - remote_browser (Chrome);
  - small_screens at all five sizes (0 problems);
  - service_rehearsal.

## 5. Builds

| Platform | Built here | Status |
|---|---|---|
| Linux .deb | yes | Built from `e334177` (the final code revision; later commits are documents only). `--version` from the extracted package reports `e33417781bce…`; the packaged smoke test (start, every mode, quit) passed. SHA-256 `36f033a6…8f7e772d8f`. Not attached to the repository. |
| macOS (Apple Silicon) | no: needs a Mac | Owner runs `bash packaging/build_local_macos.sh` on the Mac mini. It writes the .dmg, runs the packaged smoke test and writes `installers/benchmark-macos.json`. No hosted runner is used. |
| Windows x64 | no: needs Windows | Owner runs `powershell -ExecutionPolicy Bypass -File packaging\build_local_windows.ps1`. It writes the installer, smoke test and `installers\benchmark-windows.json`. |

Each build writes `build_info.json` with the commit it was built from. Check that
`PulseLightingPro --version` (or the smoke-test line) shows the same commit as `git log -1` on `service/phase4-candidate`.
The apps are not code-signed (deferred). On the Mac, first launch needs right-click › Open.

## 6. Known defects and gaps

| ID | Defect | Severity for Sunday | Notes |
|---|---|---|---|
| D1 | Review frames not yet implemented: Dashboard 85:1186, Programmer 85:1348 / 85:1684, Fixtures 85:1875 / 85:2149, Effects 85:2365, Scenes 86:1186, Patch conflict 86:1401, Visualizer preview 86:2084, Timeline 86:2426, Shows recovery 87:1399, Settings 87:1531, Integration Center 87:1677, Guided Setup 87:1807 / 87:1904 / 87:2143, Visualizer stage design 88:1186; component states 88:1411 only partly applied | Low (Program and Setup pages) | Pages work in their earlier approved layouts. Fixtures at 1280×720 keeps its inventory below the fold. |
| D2 | Windows and macOS timing not measured | **High until measured** | Run the local build scripts; compare `benchmark-*.json` with §4 |
| D3 | One late frame (≤ 79 ms) after a blackout | Fixed in `e334177` | §4.3. At 1024 fixtures on a 2-core VM, 2 late frames remain in one of four quiet runs. |
| D4 | Library profiles keep the original RGB map | Medium | §3; prompt at patch time |
| D5 | Physical unplug / replug, blackout during a fade and cue fades not tested on the rig | **High until tested** | §7.4 |
| D6 | At 175–200 % two hint lines clip by a few pixels (Effects layer legend, Shows file path) | Low | Text only; controls unaffected |
| D7 | Stage labels for long fixture names were cut without a sign ("Mini 7x4 8") | Fixed | Now "Mini 7x… 8"; the pool tiles likewise |
| D8 | macOS universal MIDI fix in the hosted workflow not run | Low | Local arm64 build includes the native MIDI backend |
| D9 | Volunteer usability not tried with a real volunteer | Medium | Quick start written |
| D10 | Not code-signed | Low | Gatekeeper / SmartScreen prompt on first launch |
| D11 | `verify_workspaces` F12 step fails on a fresh Xvfb display without a window manager | Test harness only | Passes on the regular test display |
| D12 | Figma 87:2237 shows six quick looks; the deck has the ten looks the brief asks for | Intentional | Ten in one row at 1280×720, two rows of five when beside playback |

## 7. Fallback and rollback

### 7.1 Before every Sunday on Pulse

1. Back up, to a USB stick and to another folder:
   - the Lightkey project (*Ruach to Hybrid-PCL COLOR PICKER V2*) and its fixture files, from Lightkey's own export or by copying the project file;
   - `Documents/Light-Preset-corrected.json` and `Light-Preset.json`;
   - the settings folder `~/.config/PulseLightingPro/` (`fixture_profiles/`, `preferences.json`, `installation.json`, `usb-dmx.json`).
2. Keep the previous Pulse installer (the build you used last Sunday) next to the new one. Do not
   delete it until the new build has run a full service.

### 7.2 One program owns the DMX interface

Only one program may have the ENTTEC open. Quit Lightkey before turning Pulse output on, and turn
Pulse output off and quit Pulse before opening Lightkey. Two programs on one interface give
flicker or no output.

### 7.3 Rolling back during a service (two minutes)

1. Press `Esc` (blackout), then Output OFF, then quit Pulse.
2. Open Lightkey with the backed-up project. Its patch and looks are unchanged by Pulse.
3. After the service, reinstall the previous Pulse installer if needed. Show files from this
   build open in earlier builds: the `service` key is ignored there.

### 7.4 Supervised rehearsal on the rig (owner, before the first Sunday)

With someone watching the heads:

- Run the service template from Pre-service to Post-service with fades.
- Press blackout during a fade: it must go dark at once.
- Unplug the ENTTEC while output is on. Pulse must show the fault and turn output off. Replug: Pulse
  must reopen **in blackout** and must not bring back the previous look.
- Leave it running for at least the length of a service.
- Record the results in `docs/release/PHYSICAL_ACCEPTANCE_TESTS.md` §7.

Source rollback: nothing is merged. The branch can be dropped; `ui/workstation-redesign` at
`5bf1b0d` is the previous state.

## 8. Codex QA handoff

Branch `service/phase4-candidate`. Please verify independently. Do not rely on this document's results.

1. `xvfb-run -a python3.12 -m unittest discover -p 'test_*.py'`: expect all tests to pass.
2. `verify_*.py`: workspaces, priority_controls, small_screens (`--sizes 1280x720,1366x768,1536x1024,1920x1080,2560x1440`, then `--scale 150`, then each `--theme`), integrations, live_show (with a copy of the owner show and profiles; loopback), show_compatibility (copies), config_persistence (a copy of the settings folder), remote_browser (`--browser-path`), show_restart, rdm_rig, offline_acceptance.
3. Timing: `python3.12 benchmark_console.py --concurrent --seconds 30` on Linux, Windows and macOS. Late frames must be 0 and there must be no heartbeat fault. Report any non-zero result as a defect; do not raise the threshold.
4. `python3.12 verify_service_rehearsal.py --minutes 110` on each platform.
5. Check the Figma comparisons in `docs/release/figma/` against the review frames.
6. Things to try to break:
   - the shortcuts while typing in a field, and with a dialog open;
   - Create service show against the open file;
   - recovery: must never arm output;
   - patching a library head into the corrected show.
7. Record findings in the defects register above. Physical results only from the owner's supervised run.
