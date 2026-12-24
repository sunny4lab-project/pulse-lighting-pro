# Independent test for Codex: candidate 0b2c9ab

Claude wrote this program and these tests. Do not rely on Claude's results: repeat them. Claude fixes what you find.

**Test** `0b2c9abaf997f94ef72a10b956fafc7ba7ff6e8e` on `release/phase5`. Later commits on that branch change only
`test_production_preview.py` and documents (`git diff 0b2c9ab release/phase5 --stat`).

**Rules.** Separate clone, throwaway `XDG_CONFIG_HOME`, copies of shows and settings. An ENTTEC is attached to the church's Mac:
unplug it, or run everything through `installers/test-guard/guarded.sh`. No light output, merge, release or paid build. Keep
simulated, loopback and physical results apart. `SHOW` below is a **copy** of `RCN Houston Service 2026-12-27.json`, `PROFILES` a copy
of the settings folder's `fixture_profiles`.

| # | Look at | How | Accept when |
|---|---|---|---|
| 1 | Identity | `SHA256SUMS.txt`; `--version` of each app | They match; every app says 0b2c9ab |
| 2 | Unit tests | `python run_tests.py` | 616 run, 0 failed, 12 skipped on macOS |
| 3 | **Hand changes in a fade (new code, first priority)** | `test_edit_during_fade.py`; read `cue_playback.py` (`hold_in_fade`, `settled_levels`) and `enterprise_console.py` | The rest of the fade finishes; hold, undo, Release, follow and remote commands behave |
| 4 | The service show | `verify_service_show.py SHOW PROFILES`; open it and compare with the owner's show | Mapping, addresses and aim unchanged; channels 5, 8, 13 to 19 stay at 0 |
| 5 | Crash | `verify_crash_recovery.py SHOW PROFILES` | Show whole, edit recovered, starts dark |
| 6 | Output safety | `verify_live_show.py`, `verify_hardware_output.py recover`, `benchmark_console.py --concurrent` on a quiet computer | 0 late, 0 dropped; blackout held through faults |
| 7 | Long run | `verify_service_rehearsal.py --minutes 180 --fault-every 15 --window-work --show SHOW --profiles PROFILES` | Ends with "passed" |
| 8 | Older files | `verify_show_compatibility.py`, `verify_config_persistence.py`, `verify_show_restart.py`; save here, open in `a096e8a` | Nothing lost |
| 9 | Screens | `verify_small_screens.py`, `verify_layout_settles.py --step 16`; every page against `All pages side by side.pdf`, five themes | Nothing cut; Blackout, Output and GO always in reach |
| 10 | Remote and integrations | `verify_integrations.py`, `verify_remote_browser.py`; a real phone, Companion and Stream Deck if you have them | No unsupported integration claims to work |
| 11 | Installers | Install over `a096e8a` with copied settings, reinstall, go back | Shows, profiles, holds, accounts and preferences unchanged |
| 12 | Windows | Install and run on a **real** PC, with a USB interface if there is one | Starts, opens the show, finds the interface |
| 13 | Defect 12 | `test_production_preview.py` on a real Mac, 10 times | Passes, or a new defect |

Answer each row with accept or reject, with steps for every defect. Physical tests belong to the owner (`RIG_CHECKLIST.md`).

**Design reference.** Figma file `Jskv4kOlpFENqQ7bgIGAkX`: Effects 53:1120 sets the look; pages 80:1036, 80:1358, 80:1485 and 85 to 88.
Differences made on purpose: `docs/release/rc-1514719/DEFECT_REGISTER.md`, last section.

## Release checklist
- [ ] Codex accepts rows 1 to 11 and 13 (and 12 for Windows)
- [ ] The owner approves the look
- [ ] The owner signs `RIG_CHECKLIST.md` for this exact installer
- [ ] No open defect marked "Gate"
- [ ] The owner approves the merge
