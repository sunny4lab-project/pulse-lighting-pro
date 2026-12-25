# Independent test for Codex: candidate d724be7

Claude wrote this program and these tests. Do not rely on Claude's results: repeat them. Claude fixes what you find.

**Test** `d724be738b62d7c064177afd1e7fce5540f459fe` on `release/phase5`. Later commits on that branch change only
documents (`git diff d724be7 release/phase5 --stat`).

**Rules.** Separate clone, throwaway `XDG_CONFIG_HOME`, copies of shows and settings. An ENTTEC is attached to the church's Mac:
unplug it, or run everything through `installers/test-guard/guarded.sh`. No light output, merge, release or paid build. Keep
simulated, loopback and physical results apart. `SHOW` below is a **copy** of `RCN Houston Service 2026-12-27.json`, `PROFILES` a copy
of the settings folder's `fixture_profiles`.

| # | Look at | How | Accept when |
|---|---|---|---|
| 1 | Identity | `SHA256SUMS.txt`; `--version` of each app | They match; every app says d724be7 |
| 2 | Unit tests | `python run_tests.py` | 651 run, 0 failed on macOS |
| 3 | **Thread priorities (newest code, first priority)** | `output_scheduling.py`, `quick_output.py` (`_tick`), `production_preview.py` (`_pace`); `test_output_scheduling.py`; `diagnose_lock.py 15`; read `TIMING.md` critically | Late frames fall as stated; priorities are put back when output stops; other programs and Pulse's window stay responsive |
| 2b | **What changed since 554a385** | `git diff 554a385 d724be7`; `test_calculated_dimmer.py`, `test_add_lights.py`, `test_qualification.py`; read `fixture_pixels.py` (segments are switched off here: `SEGMENTS = False`) and `qualification.py` | A light without a dimmer goes fully dark with dimmer 0, master 0, group 0 and blackout; its neighbours' channels never change; the RCN show's bytes are those of 554a385; adding a light changes nothing on the 8 heads, never overlaps, never replaces a profile the owner corrected |
| 3b | Hand changes in a fade | `test_edit_during_fade.py`; read `cue_playback.py` (`hold_in_fade`, `settled_levels`) and `enterprise_console.py` | The rest of the fade finishes; hold, undo, Release, follow and remote commands behave |
| 4 | The service show | `verify_service_show.py SHOW PROFILES`; open it and compare with the owner's show | Mapping, addresses and aim unchanged; channels 5, 8, 13 to 19 stay at 0 |
| 5 | Crash | `verify_crash_recovery.py SHOW PROFILES` | Show whole, edit recovered, starts dark |
| 6 | Output safety | `verify_live_show.py`, `verify_hardware_output.py recover`, `benchmark_console.py --concurrent` on a quiet computer | 0 late, 0 dropped; blackout held through faults |
| 7 | Long run | `verify_service_rehearsal.py --minutes 180 --fault-every 15 --window-work --show SHOW --profiles PROFILES --json out.json`, from a clean clone of the commit, with nothing else running | Ends with `PASSED`, exit 0. `FAILED` (1): a limit was missed. `NOT QUALIFYING` (2): the computer was busy or the source is not a clean commit, so it has to be repeated. The limits are printed and stored with the result |
| 7b | Both 3D drawing paths | `verify_workspaces.py` with and without `moderngl` installed | It names the paths it checked; master and blackout hold on the canvas path and on the graphics card's |
| 8 | Older files | `verify_show_compatibility.py`, `verify_config_persistence.py`, `verify_show_restart.py`; save here, open in `a096e8a` | Nothing lost |
| 9 | Screens | `verify_small_screens.py`, `verify_layout_settles.py --step 16`; every page against `All pages side by side.pdf`, five themes | Nothing cut; Blackout, Output and GO always in reach |
| 10 | Remote and integrations | `verify_integrations.py`, `verify_remote_browser.py`; a real phone, Companion and Stream Deck if you have them | No unsupported integration claims to work |
| 11 | Installers | Install over `a096e8a` with copied settings, reinstall, go back | Shows, profiles, holds, accounts and preferences unchanged |
| 12 | Windows | Install and run on a **real** PC, with a USB interface if there is one | Starts, opens the show, finds the interface |
| 13 | Defect 5: Intel | On a **real** Intel Mac: `test_production_preview.py` 40 times, `diagnose_lock.py --witness 20`, row 7 for 30 minutes | 0 late, or a new defect |
| 14 | Theme change, leftovers | `test_depth_theme.py`, `test_leftovers.py`, `test_phase4_ui.py`; read `leftovers.py`: it deletes files | Only Pulse's own unfinished files, older than 10 minutes, are removed |
| 15 | Beside ProPresenter | Row 7 for 30 minutes while ProPresenter plays video | 0 late; video stays smooth |

Answer each row with accept or reject, with steps for every defect. Physical tests belong to the owner (`RIG_CHECKLIST.md`).

**Design reference.** Figma file `Jskv4kOlpFENqQ7bgIGAkX`: Effects 53:1120 sets the look; pages 80:1036, 80:1358, 80:1485 and 85 to 88.
Differences made on purpose: `docs/release/rc-1514719/DEFECT_REGISTER.md`, last section.

## Release checklist
- [ ] Codex accepts rows 1 to 11 and 14 (12 for Windows, 13 for Intel Macs, 15 if ProPresenter shares the Mac)
- [ ] The owner approves the look
- [ ] The owner signs `RIG_CHECKLIST.md` for this exact installer
- [ ] No open defect marked "Gate"
- [ ] The owner approves the merge
