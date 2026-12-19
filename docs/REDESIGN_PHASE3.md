# Workstation redesign · Phases 3–8 (handoff to Codex)

Branch `ui/workstation-redesign` (from Stage 1, `docs/REDESIGN_STAGE1.md`). Not merged; no stable
release. Evidence below is **simulated** or **loopback** unless it says otherwise. No physical DMX
and no RDM were sent while this was developed; physical acceptance stays a separate step.

## Figma sources

| Mode | Frame | Implemented as |
|---|---|---|
| Live | 80:1358 *E · Performance Deck / Live operator* | `performance_deck.py` (page "Performance Deck") |
| Program | 80:1036 *D · Studio Workbench / Hardware* | Workspaces sidebar shell (`enterprise_theme.py`) and the Hardware & Diagnostics page (`hardware_workspace.py`, `hardware_monitor.py`) |
| Setup | 80:1485 *F · Guided Setup / Hardware* | `guided_setup.py` (page "Guided Setup", header with the four steps) |

Comparison images (Figma left, application right, 1536 × 1024): `compare_live_80-1358.png`,
`compare_program_80-1036.png`, `compare_setup_80-1485.png` (delivered with the handoff, not in the repo).

### Missing frames (identified, not invented)

- **Program pages other than Hardware.** 80:1036 draws only Hardware. Programmer, Fixtures, Scenes,
  Effects, Visualizer, Patch, Shows, Settings, Dashboard, Show Control and Timeline have no Studio
  Workbench frame. They keep their earlier Figma layouts (48:906, 53:907–53:1262, 73:549/73:734) inside
  the new shell and themes. The Programmer page (no frame since 37:906) is still dense at 1280–1536 px
  wide. **A Studio Workbench frame per page is needed before those layouts are redesigned.**
- **Setup steps 2–4.** 80:1485 draws only Connections. "Fixture patch" opens Patch Manager (53:978);
  "DMX monitor" and "Advanced" open Hardware & Diagnostics (80:1036) at the monitor / Advanced tab.
- **Integration Center.** No frame; built with the 80:1036 card language.
- **Mode switch in Program.** 80:1036 has no LIVE / PROGRAM / SETUP row. The row from 80:1358 / 80:1485
  is kept in Program so all three modes stay one click away, with GO / HOLD / STOP on its right (Program
  pages have no playback keys of their own).
- **Executors.** The executor fader bank of the former Live page has no frame in 80:1358; it is kept as
  the "Executors" entry in the Program sidebar so no playback feature is lost.

## What is implemented

**Shell per mode.** The control bar (PULSE · Current show ▾ · Master · Output · Blackout) is the same in
every mode. The Current show menu holds Open, Save, Recover and Show manager.
- Live has no sidebar. The mode row shows the rehearsal state and the show.
- Program has the Workspaces sidebar (collapsible, Ctrl+\\, automatic below 1400 px; Lock console and
  Switch operator stay at the bottom).
- Setup has the Hardware setup header (Scan now, Text size ▾) and the steps Connections, Fixture patch,
  DMX monitor and Advanced. Settings and Help sit on the right of the mode row.
- The footer shows output, blackout, the detected interface and the operator session.

**Live, Performance Deck.**
- Cue stack: rows with number, name and fade; the current cue is highlighted and the next is marked. A
  click or Enter jumps to a cue, through the same path as Show Control. Select stack ▾ offers all cues,
  the Timeline and each bank.
- Main stage preview: the console's own renderer, with Perspective / Top / Front and Fit stage, and the
  current and next cue cards.
- Playback: PREVIOUS, GO · NEXT CUE (Space or Enter), HOLD / RESUME, STOP PLAYBACK, Release programmer
  and Cue stack settings (opens Show Control). GO is disabled while an output fault is unacknowledged.
- Quick looks: Warm wash, Blue wash and White go through the programmer. Slow circle and Color chase are
  effect layers named "Quick look · …". Clear look removes those and releases. Every quick look is undoable
  and permission-checked, and the header says whether they drive the preview or live output.
- On a short window (1280 × 720, large text) the cue cards fold into the stack and the keys get lower,
  so GO, HOLD and STOP stay on screen.

**Program, Hardware & Diagnostics (80:1036).**
- Summary cards for Interfaces, Universes, Output and Fixtures.
- Interface cards (USB and network nodes) and "+ Add network node".
- Inspector with Run RDM check and four tabs:
  - Overview: serial, firmware, route, interface state, RDM check, patched fixtures and the presence note.
  - Routes: universe routing, driver, universe, assign, connect.
  - Diagnostics: findings and guidance.
  - Advanced: the full interface table, inspector, RDM devices, network nodes, engineering tools and
    Advanced output review.
- DMX monitor: universe ▾ (with a percent option), ‹ 1–48 of 512 ›, Pause / Resume, 48 channel tiles,
  and a channel inspector with the transmission statistics.

**Setup, Guided Setup (80:1485).**
- Interfaces found, each with serial, firmware, DMX route, RDM support and DMX line (RDM answers).
- Configure route, Run RDM check (asks first, refused while Output is on) and + Network node.
- A next-step card: connect hardware, then patch fixtures, then route a universe, then check the DMX line.
- Open saved show.
- Cards for Universes, Physical output and Patched fixtures.

**Workspace customisation (Phase 5).** These are remembered per workstation in the allowlisted
preferences:
- the last mode, Program page and Setup step;
- the start mode (Last used, Live, Program or Setup);
- the sidebar state;
- the Live view (Perspective / Top / Front) and which Live panels are shown (stage preview, quick looks,
  current and next cue cards).

Settings › Workspace layout also has "Reset workspace layout", which restores the Figma defaults.
Shows, routes and accounts are never changed.

**Integration Center (Phase 6).** Audited live state:
- OSC (local UDP);
- Companion and the Stream Deck plugin (both use OSC);
- MIDI ("Not available" when the build has no `mido` backend);
- control mappings, tempo and sync, MTC / LTC timecode;
- the browser remote and WebSocket;
- audio input.

Each card opens that control's existing settings page. "Not available in this version" lists DMX,
Art-Net or sACN input as a control source, an HTTP control API, and cloud or multi-console sync. None of
these is offered as a control.

**Performance (Phase 7).** The text-size delay came from Tk keeping every hidden scrolled page mapped
inside its canvas, and from window-level `<Configure>` handlers firing for every child widget.
- Hidden pages are now unmapped until shown (`enterprise_theme.hide_while_unmapped` /
  `hide_hidden_pages`).
- Window handlers run only for the main window (bind tag `PulseWindow`).

Measured locally (`tools/measure_interface_changes.py`, ms, three changes each):

| Page | Text size before (b38cdad) | Text size now | Theme before | Theme now |
|---|---|---|---|---|
| Live / Dashboard | 786 · 1368 · 1094 | 268 · 327 · 503 | 412 · 384 · 382 | 151 · 148 · 135 |
| Programmer | 944 · 1181 · 1141 | 283 · 292 · 302 | 408 · 391 · 374 | 172 · 171 · 160 |
| Hardware | 934 · 1231 · 1207 | 225 · 246 · 237 | 457 · 441 · 441 | 149 · 148 · 140 |
| Fixtures | 942 · 1191 · 1127 | 312 · 301 · 284 | 441 · 379 · 385 | 157 · 157 · 147 |
| Setup | — | 195 · 217 · 183 | — | 149 · 148 · 141 |

The Windows CI runner was 4–11 s before; it has not been re-measured (no hosted run was started).
The remaining time is Tk redrawing the visible window. Output is guarded during a change (watchdog
allowance 60 s, heartbeat every 150 widgets) and `test_theme_and_scale_changes_do_not_interrupt_output`
passes.

## Benchmarks (simulated output, Art-Net loopback 127.0.0.1)

`benchmark_console.py --seconds 15` at 0536ed0 (`docs/release/benchmark_phase3_0536ed0.json`):

| Fixtures | Universes | Idle CPU / RSS | Active CPU / RSS | DMX rate · jitter | Late / dropped | Save / load |
|---|---|---|---|---|---|---|
| 8 | 1 | 1.7 % / 69 MB | 3.6 % / 70 MB | 25 Hz · 0.08 ms | 0 / 0 | 1.6 / 7.2 ms |
| 32 | 1 | 1.8 % / 69 MB | 4.6 % / 71 MB | 25 Hz · 0.13 ms | 0 / 0 | 1.9 / 8.1 ms |
| 128 | 2 | 1.8 % / 70 MB | 8.2 % / 74 MB | 25 Hz · 0.6 ms | 0 / 0 | 3.7 / 11.7 ms |
| 512 | 8 | 1.8 % / 73 MB | 21.9 % / 85 MB | 25 Hz · 3.2 ms | 0 / 0 | 12.3 / 26.1 ms |
| 1024 | 16 | 1.8 % / 77 MB | 35.5 % / 100 MB | 25 Hz · 11.5 ms | 16 / 16 | 22.9 / 47.3 ms |

Startup: 0.53 s in-process, 0.96 s for a new process. Workspace switch: median 40–44 ms, max 150 ms.
Baseline 3696035: 1024 fixtures at 37.2 % with 12 / 12 late / dropped. The 1024-fixture frame pacing is an
open limitation.

## Regression results (local, Linux, Xvfb)

- `python3.12 -m unittest discover`: 497 tests, OK. New: `test_performance_deck.py` (deck, quick
  looks, permissions, panels, Setup, Integration Center, preferences). Updated: navigation and
  hardware-page tests in `test_fixtures_workspace.py`.
- Passed: `verify_workspaces`, `verify_rdm_rig`, `verify_priority_controls`, `verify_show_restart`,
  `verify_saturday_preview`, `verify_virtual_church`, `verify_offline_acceptance`,
  `verify_reference_dashboard`, `verify_stage_visualizer`, `verify_preview_websocket`.
- `verify_hardware_output.py recover` passed (mock USB widgets and loopback).
- `verify_live_show.py` passed with an operator show and profiles, over Art-Net loopback. The operator's
  files are not committed.
- `verify_remote_browser.py` was not run: Playwright is not installed here.
- Screenshots: Live, Program (Hardware) and Setup at 1280×720, 1366×768, 1536×1024, 1920×1080 and
  2560×1440; Live in all five themes and at 125–200 %; emulated Retina (2560×1440 at 200 %).

## Builds

- Local Linux: PyInstaller 6.22.3 with the CI command, then `packaging/linux.sh` →
  `installers/PulseLightingPro-Ubuntu-x64.deb`. `--smoke-test` passed and the packaged app opens.
- Windows and macOS installers: not built. They need the hosted runners, which were not started
  (authorisation required). Pushes on this branch use `[skip ci]`.

## Known limitations

- Program pages other than Hardware: no Studio Workbench frame (see above). The Programmer is the
  densest at 1280–1536 px.
- The stage preview draws fixture names that overlap at small sizes, the same as the Visualizer.
- At 1280 × 720 the Live quick looks sit below the playback keys and need a scroll. At 175–200 % on
  1920 × 1080, pages scroll.
- Inter is not bundled; the platform font is used. Retina is emulated, not measured on a Mac.
- MIDI needs `mido` / `python-rtmidi`. The CI Windows and Linux builds install them; the macOS build
  does not.

## Reproduce

```
xvfb-run -a -s "-screen 0 2600x1500x24" python3.12 -m unittest discover
xvfb-run -a python3.12 verify_workspaces.py            # and the other verify_*.py scripts
xvfb-run -a python3.12 verify_hardware_output.py recover
xvfb-run -a -s "-screen 0 1600x1100x24" python3.12 tools/measure_interface_changes.py
xvfb-run -a -s "-screen 0 1600x1100x24" python3.12 benchmark_console.py --seconds 15 --json out.json
python3.12 -m PyInstaller --noconfirm --windowed --name PulseLightingPro --add-data reference_artwork:reference_artwork \
  --hidden-import serial --hidden-import mido.backends.rtmidi --hidden-import PIL._tkinter_finder \
  --collect-submodules glcontext --hidden-import moderngl enterprise_console.py && bash packaging/linux.sh
```
