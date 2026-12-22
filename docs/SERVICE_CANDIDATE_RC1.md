# Service candidate RC1 (frozen)

| | |
|---|---|
| Frozen code revision | **`a838f78`** (`service/rc1`). Commits after it on that branch change documents only. |
| Target | Sunday service, 26 December 2026 (a target, not an acceptance) |
| State | **Candidate.** Not production-ready until the owner validates this exact build on the church Mac Mini and rig. Nothing is merged into `main` or `initial-v0.1-prototype`. No stable release is published. |
| Nonessential work | Branch `ui/figma-completion`. It is not part of this candidate. |

Results are kept apart by how they were obtained:

- **automated**: tests and verify scripts, no output or mock USB;
- **loopback**: packets to and from 127.0.0.1;
- **owner-confirmed physical**: reported by the owner on the rig;
- **independently verified physical**: none.

## 1. What changed since `3fb9b67`

| Commit | Change | Kind |
|---|---|---|
| `d196791` | **Blackout stays latched during a communication fault.** While output is interrupted and waiting for the interface, releasing blackout is refused: the Blackout button and Esc, the top-bar toggle, GO, quick looks and remote (OSC) commands. Output still reopens in blackout and the operator releases it there. | Critical correction |
| `ca227e0` | **Versioned v2 profile** for the owner's 19-channel moving heads (RDM manufacturer 009B, model 0001, personality 1), built from the corrected show. | Requested |
| `048bb8d` | Small screens at larger text: 1280×720 at 125 % had 21 layout problems; now 0. Long labels, saved-view thumbnails while resizing, and real keystrokes in fields and dialogs now have tests. Saved-view thumbnails could stay blank; that is fixed. | Previously failed interface cases |
| `452ed10` | Integration Center laid out as Figma 87:1677 | Figma |
| `504faf6` | **Resizing could freeze the window.** From about 1150 px to 800 px on Fixtures, wrapping and the inventory's row count fed each other for ever, so Tk never returned. This was already in `3fb9b67`; verify_reference_dashboard found it. Fixed, with a regression test. | Critical correction |
| `39fbc01` | Keystroke tests run in their own process (test only) | Test |
| `659f088` | Dashboard metric labels never settled with the window hidden, a layout loop introduced in `048bb8d`. verify_show_compatibility found it. | Correction |
| `a838f78` | The Effects empty-layers hint wraps at 175 % | Layout |

## 2. Fixture profile v2 (owner's 19-channel heads)

File: `reference_artwork/owner_profiles/Betopper Mini 7x40W RGBW 4in1 Bee Eye LED Moving Head Light LM0740D copy 19CH RDM 009B-0001-P1 v2.json`.

- **Mapping:** taken from `Light-Preset-corrected.json`. All 8 fixtures in that show have the same mapping: Red 9, Green 10, Blue 11, White 12.
- **Channel 8** is `Unassigned ch 8`. There is no range or function for it, because none is documented.
- **No Linear CTO.** Every other channel is as in v1.
- **Versioning:** `revision: 2`, plus a `supersedes` note. Saving v2 never takes v1's file name and never moves v1 to `superseded/`.
- **Scope:** it matches only the same RDM manufacturer, model and personality with a 19-channel footprint. It is not in the example library, so RDM suggestions for other fixtures are unchanged.
- **Installed on the Mac Mini as a new file** in `~/.config/PulseLightingPro/fixture_profiles/`. SHA-256 of the three files after installing:
  - v2 (new): `d9c452c9…15b2`
  - v1 RDM: `359a51a9…fc58`, unchanged
  - v1: `80ae56ef…3e8a`, unchanged
- **In RDM import** both v1 and v2 now match the heads, so Pulse says "Several verified profiles match; choose one". The operator chooses; nothing is applied silently.
- `python install_owner_profile.py` adds the file to any console's library. It never replaces a file.

## 3. Results

See §6 for the rehearsal and the builds.

- **On `659f088`:** every verify script passed: workspaces, priority_controls, rdm_rig, show_restart, saturday_preview, virtual_church, offline_acceptance, reference_dashboard, stage_visualizer, preview_websocket, integrations, hardware_output recover, live_show (copy of the corrected show plus a copy of the owner's profiles, loopback), show_compatibility (copies of both owner shows), config_persistence (copy of the settings folder) and remote_browser (Chrome).
- **On `a838f78`:** unit tests, workspaces, show_compatibility and the 175 % sweep were re-run.

| Check | Result |
|---|---|
| Unit tests | 561 passed. The 5 real-keystroke tests run in their own process. |
| 1280×720 at 125 % | 0 problems (21 before) |
| Layout sweep: 5 sizes at 100 %, 5 themes, 125 / 150 / 175 / 200 %, 2880×1800 at 200 % | 0 problems |
| Long fixture and cue labels (copy of the corrected show, long cue names), 1280×720 and 1920×1080, 100 % and 125 % | 0 problems |
| Saved views while resizing (1920 → 1280 → 1600 → 1366 → 1280, 100 % and 125 %) | PASS: every card inside the pane, every thumbnail drawn |
| Real keystrokes (focus and `event_generate`) in Entry, Spinbox, Combobox and Text, and in a dialog, for every Live key and Ctrl/Cmd+Z, Y, A, S, Shift+S | PASS: nothing acts. Esc only turns blackout on. |
| Manual and remote commands during a communication fault | PASS (automated, mock USB): blackout held |

## 4. Installation package

| Platform | How | State |
|---|---|---|
| macOS Apple Silicon | `PYTHON=/usr/local/bin/python3.12 bash packaging/build_local_macos.sh` on the Mac Mini, giving `installers/PulseLightingPro-macOS-local.dmg` + `SHA256SUMS-macos-local.txt` | Waiting for the owner's build at `a838f78` |
| Windows x64 | `powershell -ExecutionPolicy Bypass -File packaging\build_local_windows.ps1` in a GitHub ZIP of `service/rc1`, giving the installer (with Inno Setup 6), the portable zip and `SHA256SUMS-windows-local.txt` | Waiting for the owner's build |
| Ubuntu x64 | `packaging/linux.sh` | See §6 |

Install steps, checksums and settings folders: `docs/release/INSTALL.md`. Unsigned builds: the
first launch needs right-click › Open on macOS, or More info › Run anyway on Windows.

**What an install keeps:** the settings folder is never part of the package. It is
`~/.config/PulseLightingPro/` on macOS and `%LOCALAPPDATA%\PulseLightingPro\` on Windows, and it
holds preferences, profiles, hardware assignments, operators and the installation settings.
Installing, reinstalling or rolling back the app does not touch it. Show files stay where the
operator saved them.

## 5. Rollback

1. Turn output off and close Pulse.
2. Copy the settings folder and the show file somewhere safe.
3. Reinstall the previous DMG, which is kept in `Downloads` with its checksum. Settings and shows carry over. An older build ignores the v2 profile's two new keys and loads it as a normal profile.
4. If Pulse cannot run the service, use Lightkey with the backed-up project: `PHASE4_SERVICE_READINESS.md` §7.

To remove only the v2 profile, delete its file from `fixture_profiles/`. The v1 files were never changed.

## 6. Rehearsal, builds, persistence

A result appears here only once it is measured.

**110-minute service rehearsal on `a838f78` (automated: mock USB plus loopback, Linux VM with 2 cores). PASS.**

- 32 fixtures; a USB unplug and replug every 15 minutes (7 faults). During every fault the harness also pressed Blackout off, GO and a quick look, and sent a remote master change.
- 164,686 frames: **0 late, 0 dropped**. Longest interval 56.4 ms (the limit is 60 ms). 0 late frames inside fault windows.
- **7 of 7 faults correct:** output stopped, blackout was held through the manual and remote commands, and output reopened in blackout.
- 165 blackout checks with 0 failures. 0 action errors, 0 loopback sequence errors, 0 unexpected output faults.
- RAM 69.3 → 72.2 MB. Widget count unchanged (2081). Longest Tk stall 37.6 ms.
- Actions performed: GO 818, quick looks 323, effects 165, group 165, OSC remote 165 + remote cue 165, blackout 165, hold 161, previous 165, master 165, saves 110.
- The 14 write errors are the 7 injected unplugs (2 each), by design.
- Data: `docs/release/rehearsal_110min_a838f78.json`.

The same rehearsal on `452ed10` also passed (`rehearsal_110min_452ed10.json`: 0 late, 7 of 7 faults correct). The later commits change layout code only.

**Linux package at `a838f78`. PASS (automated).**

- `PulseLightingPro-Ubuntu-x64.deb`, SHA-256 `e813faee03ec92c8e235944af9fdbc17391139492d6dc5ae3ab965ecaf936144`.
- `--version` gives `a838f78912ddc3f253c8d8afeccd639d3b23f763 (packaged)`. The packaged `--smoke-test` passes. The v2 profile is bundled.
- **Persistence:** the packaged app was started twice on a copy of the owner's settings folder with the v2 profile added. Preferences, installation settings, USB assignments and all three profiles were byte-for-byte unchanged afterwards. Only `operators.sqlite3` changed, because it records sessions.
- Settings and shows live outside the package, so installing does not touch them.

**macOS (Mac Mini) and Windows: NOT TESTED.** Waiting for the owner's local builds at `a838f78`. After the Mac build: check `--version` in the running app, the benchmark log (K1) and the native MIDI backend in the Integration Center.

## 7. For Codex: independent verification of this exact candidate

Check out `service/rc1`. The code is **`a838f78`**, and `git diff a838f78 service/rc1 -- '*.py'` must
be empty. Please do not rely on the results in this document.

1. `xvfb-run -a python3.12 -m unittest discover -p 'test_*.py'`.
2. `python3.12 verify_small_screens.py --sizes 1280x720 --scale 125`. Then the same check with
   `--show <copy of a show with long fixture and cue names>`, and the full sweep in
   `PHASE4_SERVICE_READINESS.md` §8.
3. `python3.12 verify_service_rehearsal.py --minutes 110 --fault-every 15 --json out.json` on each
   platform. Every injected fault must show `blackout_after_manual_commands: true`.
4. Try to release blackout while output is interrupted:
   - unplug the interface, or use the mock in `test_fixtures_workspace.py`
     `test_output_reconnects_in_blackout_after_a_route_fault`;
   - then try Esc, the Blackout button, GO, a quick look, `/pulse/master` and `/pulse/cue`.
5. Profile v2:
   - it changes no existing file;
   - it matches only RDM 009B:0001 P1 with 19 channels;
   - its mapping equals the corrected show;
   - channel 8 has no invented function.
6. Real keystrokes: `test_shortcut_keystrokes.py`. Repeat the checks by hand on macOS and Windows.
7. On the packaged app:
   - `--version` gives `a838f78`;
   - on macOS and Windows, settings, profiles and the show survive install and restart.

Report each finding with the revision it was seen on.
