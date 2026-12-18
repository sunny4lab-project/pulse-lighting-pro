# Redesign, stage 1: design system, navigation, trusted workstation

Branch `ui/workstation-redesign`, created from `initial-v0.1-prototype` at 3696035. Main, PR #1 and the
prototype branch are untouched. Figma references: Studio Workbench 80:1036, Performance Deck 80:1358,
Guided Setup 80:1485.

Evidence classes: **simulated** (Tk under Xvfb, no hardware) and **loopback** (Art-Net to 127.0.0.1,
mock USB widgets). Nothing in this stage was tested on physical hardware or on a real macOS Retina display.

## Implemented

| Area | What | Where |
|---|---|---|
| Type scale | Figma sizes at 100 %: secondary 14, body 16, labels 17, values/sections 21, subheadings 24, page 28, display 32 px. Every existing page font is mapped to a role; nothing renders below 14 px. | `design_system.py` (`TYPE`, `LEGACY_SIZE_ROLE`) |
| Interface scaling | 100 / 125 / 150 / 175 / 200 %, applied in place (named fonts and ttk paddings), no restart. Display DPI is handled separately (Windows/Linux pixels-per-point; macOS logical points, Retina doubling by the OS). Older 80–150 % settings map to the nearest step. | `design_system.py`, `interface_settings.py`, `operator_preferences.py` |
| Themes | Midnight (navy/cyan, the existing palette), Graphite (charcoal/lime, from 80:1036), Performance (plum/amber, 80:1358), Studio Light (ivory/forest, 80:1485), High Contrast (black/white). Every page inherits: page colours are mapped by role (surface ramp, accent, good, warning, fault); fixture, beam and effect colours are left alone. Switching re-themes open windows, canvases, table tags, ttk styles and the bevel images in place. | `design_system.py`, `depth_theme.repaint_all` |
| Live theme/scale changes | Including Tk's re-layout of every window: theme 0.3–0.4 s, text size 0.9–1.4 s on the test machine. During a change the output watchdog allows 60 s instead of 2 s and the frame being sent stays the same, so the rig is never blacked out by a slow redraw (loopback test: no gap over 0.5 s, levels unchanged). | `test_fixtures_workspace.test_theme_and_scale_changes_do_not_interrupt_output`, `LiveOutput.redraw_guard` |
| Persistent control bar | PULSE · LIGHTING PRO, current show, output state, Master, Output ON/OFF, Blackout, on every workspace. | `enterprise_theme.install_chrome` |
| Operating modes | LIVE / PROGRAM / SETUP switch; GO, HOLD and STOP beside it so they stay reachable with the sidebar collapsed. | same |
| Sidebar | Workspaces grouped OPERATE / PROGRAM / SYSTEM, collapsible to icons (button, Ctrl+\, Settings), auto-collapsed on narrow windows, scrolls on short windows, Lock console and Switch operator pinned at the bottom; state remembered. | same |
| Narrow layouts | Under 1250 px effective width (window ÷ text scale) the bar drops the output badge and cue name, GO shortens to "GO", the footer keeps engine, output, fixtures and the session. | same |
| Trusted Workstation Mode | Off until an Administrator turns it on. The operator is remembered and restored after a restart without a password: the database keeps the SHA-256 of a random 32-byte token; the token is in the macOS Keychain, Windows DPAPI, or a 0600 file. Remembered for at most 30 days. Passwords stay PBKDF2-SHA256 (600 000 rounds); none is stored in plain text. | `local_operators.py`, `secret_store.py` |
| Session timeout | Never / 5 / 15 / 30 / 60 / 240 minutes; default never on a trusted workstation, 15 minutes otherwise. | Settings › Workstation and sign-in |
| Administrator step-up | Accounts and workstation settings ask for an Administrator password (optional, on by default); it then holds for 5 minutes. A password sign-in counts. | `LocalOperators.step_up` |
| Lock console / Switch operator | Sidebar and Settings. A lock forgets the remembered token, so the console needs a password again, also after a restart. | `EnterpriseConsole.lock_console/switch_operator` |
| Authentication never interrupts playback | Follow and Timeline continue through a lock or timeout (scheduled cues bypass the permission check; manual GO still needs a permitted operator). Signing in no longer blacks out. Blackout and Output OFF work locked. | `go_cue(scheduled=)`, `programming_panel.advance` |
| Fewer sign-in prompts | An action that needs a sign-in opens the single sign-in window (user name prefilled) instead of an error box. | `command_allowed` |

## Not done in this stage (planned)

- **Phase 3 workspaces**: the pages themselves (Live per 80:1358, Program, Setup per 80:1485) are still the existing layouts at the larger type. At 1280 × 720 and 1366 × 768 the Programmer, Fixtures, Timeline and Show Control pages are cramped: some labels truncate and the pages scroll. Text is not shrunk to fit.
- Remaining hard-coded colours stay in the page modules; they are mapped centrally by role, not yet replaced by tokens. The Inter font is used when installed; it is not bundled (macOS and Windows fall back to the system UI font).
- Phase 5 (dockable panels, saved layouts, multi-monitor, configurable shortcuts), Phase 6 (Integration Center) and the remaining Phase 7 items.
- Real macOS Retina screenshots: the 2880 × 1800 image is emulated (200 % text on a 2880 × 1800 virtual screen).

## Known limitations

- A theme change walks every widget and a text-size change re-lays out every workspace (all are built at start-up): up to 1.4 s on the Tk thread here; on the Windows CI runner a theme plus size change took 4–11 s. Output keeps sending the current frame; fades and the screen pause for that time, so change the text size before the show, not during a fade.
- On macOS the console keeps the system UI font family and only changes sizes (Inter is used on Windows and Linux when installed).
- The colour mapping is one-to-one by nudging near-identical results by one RGB step; colours are role-accurate, not a hand-tuned per-page palette.
- The token file backend (Linux) relies on OS file permissions; anyone with access to this OS account can restore the session, as intended for a trusted workstation.

## Performance (simulated + loopback, 2 cores, Xvfb)

`benchmark_console.py --seconds 15` before (3696035) and after (e7c9c22). Raw data: `docs/release/benchmark_baseline_3696035.json`, `benchmark_stage1_e7c9c22.json`.

| Fixtures | Idle CPU | Active CPU | RSS active | Workspace switch median / max | DMX rate | Jitter | Late / dropped (15 s) |
|---|---|---|---|---|---|---|---|
| 8 | 1.6 → 1.3 % | 3.5 → 3.3 % | 69 → 69 MB | 45 / 88 → 42 / 153 ms | 25.0 Hz | 0.24 → 0.17 ms | 0 / 0 |
| 32 | 1.6 → 1.3 % | 4.8 → 4.6 % | 70 → 71 MB | 46 / 95 → 39 / 138 ms | 25.0 Hz | 0.13 → 0.27 ms | 0 / 0 |
| 128 | 1.6 → 1.3 % | 8.8 → 8.8 % | 73 → 73 MB | 43 / 101 → 37 / 131 ms | 25.0 Hz | 0.33 → 0.45 ms | 0 / 0 |
| 512 | 1.5 → 1.4 % | 22.5 → 22.0 % | 82 → 82 MB | 46 / 99 → 36 / 142 ms | 25.0 Hz | 3.9 → 3.7 ms | 2/2 → 0/0 |
| 1024 | 1.7 → 1.5 % | 37.2 → 35.9 % | 98 → 100 MB | 52 / 109 → 53 / 189 ms | 25.0 Hz | 11.4 → 9.3 ms | 12/12 → 10/10 |

Startup 0.50 → 0.51 s in process (0.84 → 0.85 s wall). Show save / load at 1024 fixtures: 21.5 → 23.2 ms / 55.5 → 56.6 ms. The slower first visit of a workspace (max) comes from laying out the larger type once.

## CI

GitHub Actions "Pulse Lighting build" (unit tests and installers on Windows, macOS and Ubuntu) passes on this branch. The universal macOS DMG workflow ("macOS distribution") only runs for `initial-v0.1-prototype` or on manual dispatch, so this branch has the per-platform installers, not the DMG.

Installers verified at commit `b38cdad` (run 50258023228), artifact digests:

| Artifact | SHA-256 |
|---|---|
| installer-macos-latest | `b92cd730cbc45647b15078a2e042f07543a4df6b4a179547bc1b80cdc39a38a5` |
| installer-windows-latest | `96c659afe974a9ba1cfcd64c2db893d00ce0a1d38e706c1475bb7f55febc77f0` |
| Commissioning-Portable-Windows-x64 | `d6a23341a4e855c37539592c2bc9b94c1253a484ecff3b5ff54c0285de24265f` |
| installer-ubuntu-latest | `72f7044cd827be8d90f49c55fad03d6c6c4e9a48f01650d05ae6835117aabe9e` |

This page was updated after that run with `[skip ci]`; the code is the same as `b38cdad`.

## Reproduce

```
xvfb-run -a python3.12 -m unittest discover -s . -p "test_*.py"     # 484 tests
xvfb-run -a python3.12 verify_workspaces.py                          # and the other verify_*.py scripts
xvfb-run -a python3.12 verify_live_show.py <show.json> <profiles>    # Art-Net loopback
xvfb-run -a python3.12 verify_hardware_output.py recover             # mock USB + loopback
xvfb-run -a -s "-screen 0 1536x960x24" python3.12 benchmark_console.py --seconds 15 --json out.json
```
