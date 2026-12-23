# macOS freeze correction: verification package

| | |
|---|---|
| Code under test | **`a096e8a88eb8c74c99e06d63fa2b11a7296f6b2d`** on `fix/caption-fit-freeze`. Later commits on the branch change documents only. |
| Base | `a838f78` (the frozen `service/rc1` candidate) |
| Installer | `PulseLightingPro-macOS-local.dmg`, 24,239,542 bytes, Apple Silicon, ad-hoc signed, not notarized |
| SHA-256 | `adab6cf8044b228ed14ace52e60a87416e04094054d3a0ed70c9d895a1b0fd7f` |
| Built | 2026-12-23 04:16 UTC on the church Mac mini (Apple M4, macOS 15.7.9) |
| State | **Candidate.** Not accepted for a service. Nothing is merged; no release is published; no GitHub build was run. |

Every result here is **simulated or loopback** unless a line says otherwise.
**No physical test was done on this version.** Earlier physical results are untouched but were
obtained on earlier versions.

## 1. The fault

On macOS, several `<Configure>` callbacks changed the thing they measured. Each change caused another
callback, so `update_idletasks` never returned. The window froze, and Tk could then crash
(exit 139). Aqua makes this worse: it also sends `<Configure>` to children that only move.

| Place | What repeated |
|---|---|
| `fluid_text.short_texts` | Short captions fitted again by their own change (the prepared correction) |
| `fixture_console` type rows | Library icons shown and hidden for ever; the prepared correction alone still crashed here |
| `fluid_text.flow` | Wrapped control rows re-entered themselves |
| `patch_workspace` | Every map resize rebuilt the page inside its own layout |
| `enterprise_theme.scroll_column`, `workspace_layout.FitScroll` | Pages with two resting widths went back and forth |
| `fixture_console` panes | Panes fitted while the page was hidden |
| `performance_deck.adapt` | Short and tall layouts alternated |

Fitting now runs in slices of at most 0.35 s, so the output keepalive runs in between. Repeated
passes that do not help are limited.

## 2. Results on `a096e8a`

| Check | Kind | Result |
|---|---|---|
| Layout sweep, 16 px steps, 100–200 %, 4 window sizes, all themes, Inter | automated | Passed: 9 of 9 jobs, 5,909 steps, longest stall 1,241 ms with 5 jobs in parallel |
| The same sweep, fallback typeface | automated | Passed: 9 of 9 jobs, 5,909 steps, longest stall 1,069 ms with 5 jobs in parallel |
| Unit tests, one process per file | automated | 78 files, 571 tests: 558 passed, 12 skipped, **1 failed** (`test_font_assets`, §3) |
| 14 verify scripts: workspaces, priority_controls, reference_dashboard, stage_visualizer, config_persistence, live_show, integrations, offline_acceptance, show_compatibility, rdm_rig, show_restart, saturday_preview, virtual_church, preview_websocket | automated / loopback | All passed. Owner files were used as copies only. |
| App from the DMG: start and shut down | packaged | 5 of 5, exit 0 |
| Slowest text-size change / theme change, from the DMG | packaged | 486 ms / 187 ms |
| Owner's settings (a copy) after running the app | packaged | Unchanged except `operators.sqlite3`, the session log |
| Native MIDI | virtual CoreMIDI port | Round trip passed. No MIDI device was attached. |

**DMX timing (mock USB and loopback): 0 late, 0 dropped, 0 write errors at every size.**

| Fixtures | Longest interval, quiet / loaded (limit 60 ms) | CPU, output on / loaded |
|---|---|---|
| 8 | 42.0 / 42.0 ms | 18.8 / 48.5 % |
| 32 | 42.0 / 42.1 ms | 20.0 / 47.5 % |
| 128 | 42.6 / 43.2 ms | 23.2 / 49.9 % |
| 512 | 51.5 / 52.3 ms | 33.2 / 61.0 % |
| 1,024 | 55.5 / 57.6 ms | 35.4 / 63.7 % |

At 1,024 fixtures the margin to the limit is only 2.4 ms. The benchmark's memory figures (314–332 MB
idle, 541–625 MB with output) appear to be peaks, not current use.

**110-minute service rehearsal (mock USB and loopback, 32 fixtures): passed.**

- 164,680 frames: 0 late, 0 dropped, longest interval 54.4 ms.
- 7 of 7 injected unplugs held blackout, through manual and remote commands, and reopened in blackout.
- 163 blackout checks, 0 failures. 0 action errors, 0 sequence errors.
- The 14 write errors are the 7 unplugs, 2 each, by design.
- Memory sampled by `ps` each minute stayed between about 245 and 254 MB. The harness's 243.8 → 268.9 MB is
  consistent with a peak reading. Widgets 2,084 at start and end. Longest Tk stall 111.5 ms.
- It ran from source at this revision, not from the packaged app.

## 3. Known problems and gaps

1. **The typeface can differ between launches (not fixed; also in `a838f78`).** macOS can take about
   0.1 s to list the bundled Inter font. `design_system._pick_family` reads the list immediately, so
   the console sometimes uses the system font for that session. `test_font_assets` then fails.
   It passes or fails for minutes at a time on the same code; `a838f78` failed 8 of 8 in one such
   period. It affects appearance and text widths, not output. That is why the sweep was run with
   each typeface forced. Which one the rehearsal, benchmark and packaged runs used was not recorded.
2. Skipped tests: 6 need GPU libraries, 1 needs Pillow, and 5 keystroke tests run in their own child process.
3. `verify_remote_browser.py` was not run on this Mac.
4. At 1280×720 and 100 %, earlier runs showed an occasional 18–20 px sideways overflow on Effects
   and Integrations. The last run showed none.
5. Early in this work, some tests ran with the owner's ENTTEC interface attached and probably sent
   RDM discovery queries. No levels or settings were sent. Later runs blocked the interface. The
   packaged self-tests have automatic RDM discovery turned off.
6. Not tested: fade, blackout and unplug on the real rig; Windows; Linux at this revision.

## 4. For Codex: independent verification

Please do not rely on the results above.

1. Check that `git rev-parse a096e8a` gives the full revision above and that
   `git diff a096e8a HEAD -- '*.py' packaging` is empty.
2. Check the DMG with `shasum -a 256` and run the packaged app with `--version`.
3. **Unplug USB DMX interfaces before running tests on a Mac.** With one attached, the Hardware
   page can send RDM discovery queries.
4. Review `git diff a838f78 a096e8a`, chiefly `fluid_text.py` (`Attempts`, `PageWidth`, the slices).
5. On a Mac, run `python3.12 verify_layout_settles.py --step 16`. On `a838f78`, the packaged
   `--measure-interface` froze.
6. Run each `test_*.py` in its own process. A second Tk main window in one process hangs on macOS;
   the console itself only makes one.
7. Run `python3.12 verify_service_rehearsal.py --minutes 110 --fixtures 32 --fault-every 15 --json out.json`.

Report each finding with the revision it was seen on.

## 5. Owner's acceptance on the rig (not done)

A fade, a blackout, and unplugging and replugging the interface, all with this exact installer. Until
these and Codex's checks pass, keep Lightkey as the plan for the service.
