# Release candidate status: service-ready build (target 26 Dec 2026)

> **Superseded by `docs/SERVICE_CANDIDATE_RC1.md`** (frozen candidate `a838f78`, branch `service/rc1`). This page records the state at `3fb9b67`.

Branch `service/phase4-candidate`. Nothing is merged into `main` or `initial-v0.1-prototype`, and
no stable release is published. This build is a **candidate**: it is not production-ready until the
owner validates this exact build on the church Mac Mini and rig and approves it.

Source revision of the code: **`3fb9b67`** (the commits after it change documents only).

How each result was obtained:

- **Automated**: unit tests and verify scripts, with no output or with mock USB.
- **Loopback**: Art-Net, sACN or OSC packets sent to 127.0.0.1 and received on the same machine.
- **Owner-confirmed physical**: reported by the owner on the church rig.
- **Independently verified physical**: none yet.

## Deliverables

| # | Deliverable | Where | Status |
|---|---|---|---|
| 1 | Windows installer | Owner builds: `packaging\build_local_windows.ps1` (installer with Inno Setup 6, plus a portable zip) | NOT TESTED (needs the Windows PC) |
| 2 | macOS installer (Apple Silicon DMG) | Owner builds on the Mac Mini: `bash packaging/build_local_macos.sh` | Built and smoke-tested on the Mac Mini at `1dc4734` (Python 3.12.10, macOS 15.7.9 arm64). **Rebuild at `3fb9b67` is waiting for the owner.** |
| 2b | macOS universal | Hosted workflow only (Intel and Apple wheels merged) | NOT DONE: needs approval for paid hosted runners |
| 3 | Exact source revision | Above. Each build stamps its revision into the app (`--version`) | PASS |
| 4 | Service template | Show › Service template…; `service_template.py` | PASS (automated) |
| 5 | Operator quick-start guide | `docs/OPERATOR_QUICK_START.md` | PASS |
| 6 | Keyboard shortcut reference | In the quick start | PASS |
| 7 | Performance and stability report | §3 here; `docs/PHASE4_SERVICE_READINESS.md` §4 | PASS (Linux); macOS and Windows NOT TESTED |
| 8 | Hardware test report | `docs/release/PHYSICAL_ACCEPTANCE_TESTS.md` §7 (owner-confirmed results) | PARTIAL: unplug, replug and fades on the rig not yet tested |
| 9 | Integration compatibility matrix | `docs/INTEGRATION_MATRIX.md` | PASS (loopback / automated) |
| 10 | Figma-versus-application screenshots | `docs/release/figma/` (12 pages) | PASS |
| 11 | Known defects register | §4 here | PASS |
| 12 | Rollback procedure | `docs/PHASE4_SERVICE_READINESS.md` §7 | PASS |
| 13 | Independent QA handoff | `docs/PHASE4_SERVICE_READINESS.md` §8 and §5 here | PASS |

## 1. Results by day of the brief

### Day 1: reliability

| Item | Status | Evidence |
|---|---|---|
| DMX frame timing instability | PASS (automated, Linux) | Interpreter switch interval and thread priority while output runs. Fixed the late frame after every blackout. Benchmark: §3. |
| Heartbeat expiry under concurrent load | PASS (automated, Linux) | 0 expiries in benchmarks and the rehearsal. Keepalive held around native dialogs. The watchdog is unchanged. |
| Unexpected output interruptions | PASS (automated) | 0 unexpected faults in 110 + 110 minutes of rehearsal |
| GUI interference with DMX scheduling | PASS (automated, Linux) | Longest Tk stall under 30 ms in the rehearsal; late frames were traced to the blackout path, not the GUI |
| Fixture label clipping | PASS (automated) | Pool tiles and stage labels keep the fixture number; table headings are measured at each text size |
| Overlapping text | PASS (automated) | 0 layout problems: five themes, 1280×720 to 2560×1440, 100–200 %, 2880×1800 at 200 % |
| Saved-view thumbnails | PASS (automated) | Wrap onto rows; a ⋯ button for each card |
| Window resizing and scaling | PASS (automated) | Same sweep |
| RGB mapping discrepancy | PASS (investigated, nothing changed) | `PHASE4_SERVICE_READINESS.md` §3; asked at patch time |
| Drivers, mappings, RDM, reconnection, blackout, effects, cues, show files preserved | PASS (automated) | Full test suite, the verify scripts, and show compatibility on copies of both owner shows |

### Day 2: interface (Figma review frames)

| Page | Frame | Status |
|---|---|---|
| Live Performance Deck 1280×720 | 87:2237 | PASS |
| Programmer | 85:1348 | PASS: heading with the selection, Release / Store cue, ten executors fit, dials never overlap |
| Fixtures | 85:1875 / 85:2149 | PARTIAL: headings and tiles fixed. The preview column layout differs from the frame. |
| Effects | 85:2365 | PASS: already matched the frame |
| Show Control | 86:2243 | PASS |
| Visualizer | 86:2084 / 88:1186 | PARTIAL: earlier approved layout; saved views fixed |
| Patch | 86:1401 | PASS: structure matches; table headings fixed |
| Hardware / Guided setup | 87:1807 / 87:1904 / 87:2143 | NOT DONE: earlier approved layout |
| Timeline | 86:2426 | PARTIAL: same tracks and inspector; long cue names on the canvas are cut |
| Scenes | 86:1186 | PASS: cards per frame, every control kept |
| Shows | 87:1399 | PASS |
| Settings | 87:1531 | PASS: cards; layout differs slightly |
| Integration Center | 87:1677 | PARTIAL: earlier approved layout |
| Executors | 87:1186 | PASS |
| Dashboard | 85:1186 | PASS: structure matches |
| Component states | 88:1411 | PARTIAL |

Fullscreen (F11), collapsible panels, five themes, text size 100–200 % and persistent workspace
preferences: PASS (automated). Touch-friendly: PARTIAL (large keys on Live; not tried on a touch screen).

### Day 3: service workflow

| Item | Status |
|---|---|
| GO, Previous, HOLD, Resume, Stop, grand master, BLACKOUT, Output ON/OFF | PASS (automated) |
| Current and next cue, fade progress | PASS (automated) |
| Fixture groups, quick looks, colour palettes, position presets | PASS (automated) |
| Active effects, hardware status | PASS (automated) |
| BPM and tap tempo | PASS (automated): TAP / `T` |
| Manual overrides | PASS (automated): count shown, `R` releases |
| Service template (12 parts, including Pre-service and Post-service) with intensity, colour, position, movement and transition | PASS (automated); never overwrites the owner's show |
| Fixture intelligence (USB detection, ENTTEC, RDM, profiles, Lightkey import, GDTF / OFL, conflicts, multi-universe) | PASS (automated): existing suite unchanged |
| Effects (layers, groups, cue recall, live speed / spread / depth) | PASS (automated); **owner-confirmed physical** for effects |
| Integrations | See `INTEGRATION_MATRIX.md`; ProPresenter and Ableton Link are clearly unsupported |

### Day 4: performance, sign-in, recovery, builds

| Item | Status |
|---|---|
| 8 / 32 / 128 / 512 / 1024 fixture benchmarks | PASS (Linux, §3); macOS FAIL / NOT TESTED (K1: the benchmark tool stalled); Windows NOT TESTED |
| Service-length rehearsal with effects, cues, manual changes, workspace switching, remote commands, saving, blackout and **hardware fault simulation** | PASS (automated, Linux) after a harness fix: §3 |
| No heartbeat expiry in normal operation; watchdog not relaxed | PASS (automated) |
| Trusted workstation, remembered operator, offline, no idle lock during playback, Blackout and Output OFF without signing in | PASS (automated) |
| Autosave, unsaved and crash recovery, show compatibility, hardware assignment, cue / effect / workspace persistence | PASS (automated); recovery never turns output on |
| macOS Apple Silicon DMG, Windows installer and portable, checksums | Linux PASS; macOS built at `1dc4734`, rebuild at `3fb9b67` pending; Windows NOT TESTED |

### Day 5

| Item | Status |
|---|---|
| Codex service-critical defects | NOT STARTED: waiting for Codex |
| Full regression suite, all verify scripts, interface comparisons | PASS (§2) |
| Installed-application smoke tests | Linux PASS; macOS PASS at `1dc4734`; Windows NOT TESTED |
| Validation on the church Mac Mini and rig with the owner | NOT TESTED |
| Lightkey fallback and rollback documented | PASS |
| Freeze the accepted build | Waiting for owner acceptance |

## 2. Test runs on `3fb9b67`

- Unit tests: **548 passed** (Xvfb, Python 3.12).
- Verify scripts, all passed:
  - workspaces, priority_controls, rdm_rig, show_restart, saturday_preview, virtual_church,
    offline_acceptance, reference_dashboard, stage_visualizer, preview_websocket, integrations (16/16);
  - hardware_output recover;
  - live_show on a copy of the owner's corrected show (loopback);
  - show_compatibility on copies of both owner shows;
  - config_persistence on a copy of the owner's settings folder;
  - remote_browser (Chrome).
- Layout sweep, 0 problems everywhere:
  - 1280×720, 1366×768, 1536×1024, 1920×1080 and 2560×1440 at 100 %;
  - five themes at 1280×720 and 1920×1080;
  - 125 % and 150 % at 1920×1080; 175 % and 200 % at 2560×1440;
  - 2880×1800 at 200 % (Retina-like, simulated).
- Linux package from `3fb9b67`: `--version` and the packaged smoke test passed. SHA-256
  `6bd5f6c8831ea4d80500e0b23d4c995a03a5f5e5748ffaee9e3694da0bfc5f98`.

## 3. Performance (Linux VM, 2 cores; mock USB plus loopback)

Startup to the first idle main loop: 1.21 s.

| Fixtures (universes) | Idle CPU | Output on | Under operator load | RAM idle → on | Workspace switch median / max | Late / dropped (quiet) | Longest interval (quiet) | Late / dropped (load) | Longest interval (load) | Write errors |
|---|---|---|---|---|---|---|---|---|---|---|
| 8 (1) | 1.7 % | 3.6 % | 17.6 % | 70.5 → 73.3 MB | 40.8 / 137.4 ms | 0 / 0 | 41.6 ms | 0 / 0 | 42.1 ms | 0 |
| 32 (1) | 1.7 % | 4.6 % | 19.6 % | 71.0 → 73.7 MB | 38.8 / 150.2 ms | 0 / 0 | 40.9 ms | 0 / 0 | 41.8 ms | 0 |
| 128 (2) | 1.8 % | 8.5 % | 24.3 % | 71.9 → 74.9 MB | 37.2 / 176.3 ms | 0 / 0 | 41.7 ms | 0 / 0 | 43.9 ms | 0 |
| 512 (8) | 1.6 % | 21.1 % | 38.3 % | 74.8 → 87.6 MB | 45.7 / 174.7 ms | 0 / 0 | 52.1 ms | 0 / 0 | 49.8 ms | 0 |
| 1024 (16) | 1.8 % | 34.1 % | 53.6 % | 76.2 → 98.8 MB | 54.1 / 211.7 ms | 0 / 0 | 58.3 ms | 1 / 1 | 60.9 ms | 0 |

Data: `docs/release/benchmark_final.json`. Each size ran 15 s quiet, then 15 s under operator load.
Operator load means a workspace switch, GO, effect change, save, level change, resize or theme
change every 0.4 s.

- Up to 512 fixtures (8 universes): no late or dropped frames.
- At 1024 fixtures (16 universes) on this 2-core VM: one frame at 60.9 ms under load, just over the
  60 ms limit. The church rig is 8 heads on one universe.
- The longest Tk stall (0.34–0.41 s) is a theme change; output keeps running during it.

**Service rehearsals** (`verify_service_rehearsal.py`, 32 fixtures, normal watchdog). Every 2.5 s:

- GO, Previous, or HOLD then Resume;
- a quick look;
- add an effect, or stop effects;
- a group or grand master change;
- blackout on, check, then off;
- an OSC remote command.

Each run also saved the show (.bak) and an autosave snapshot every minute.

| Run | Code | Result |
|---|---|---|
| 110 min | `53b0b2f` | No faults, 0 errors, +2 MB RAM. **82 late frames**, traced to blackout; fixed in `e334177`. |
| 30 min | `e334177` | 0 late, 0 dropped |
| 110 min, a USB unplug / replug every 15 min (7 faults) | `95377fe` | 164,684 frames: **0 late, 0 dropped**, longest interval 45.1 ms, RAM 68.6 → 71.9 MB, widget count unchanged, 0 unexpected faults, 0 action errors. 6 of the 7 faults passed every check. **FAILED** on one test-harness race: at minute 45 the script's own delayed "blackout off" fired inside the fault window. Even so, Pulse reopened in blackout, never with the previous look. The harness was fixed in `608b836`. |
| 30 min, an unplug every 5 min (5 faults) | `608b836` harness, same app code | **PASS**: 0 late, 0 dropped, 5 of 5 faults: output stopped, blackout held, reopened in blackout |

Rehearsal data is in `docs/release/rehearsal_*.json`. Fault windows are counted separately: each
unplug is a write error by design.

## 4. Known defects register

| ID | Defect | Severity | State |
|---|---|---|---|
| K1 | macOS timing benchmark stalled at 8 fixtures (the test tool, not the app) | Medium | Open: the next Mac build writes a diagnostic log |
| K2 | Windows and macOS DMX timing not yet measured | High until measured | Owner runs the local builds |
| K3 | Unplug / replug, blackout during a fade and fades not tested on the real rig | High until tested | Supervised rehearsal |
| K4 | Library fixture profiles keep the original RGB map | Medium | Owner's decision; Pulse asks at patch time |
| K5 | Review frames not yet implemented: Guided Setup ×3, Integration Center, Visualizer ×2; Fixtures and Timeline partly | Low (Setup and Program pages) | Earlier approved layouts remain |
| K6 | macOS universal build not produced | Low | Needs hosted runners (approval) |
| K7 | At 1024 fixtures (16 universes) a 2-core VM can show a late frame | Low (the rig is 8 heads) | Measure on the Mac Mini |
| K8 | Not code-signed | Low | First launch needs right-click › Open |
| K9 | Volunteer usability not tried with a volunteer | Medium | |

## 5. For Codex (independent QA)

Start from `PHASE4_SERVICE_READINESS.md` §8. Also:

- run `verify_service_rehearsal.py --minutes 110 --fault-every 15` on each platform;
- try every Live key while a text field or dialog has focus;
- check the twelve Figma comparison images against the frames in file `Jskv4kOlpFENqQ7bgIGAkX`.

Report each finding with its revision.
