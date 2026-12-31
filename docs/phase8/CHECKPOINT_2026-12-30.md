# Checkpoint, 30 December 2026, night

**A development state, not for services.** Code `e0939ed244c698a11521acda5ec08998b81a8fbf`, tree `43e68058f68db7d9dbebb649729bcfd9ec153674`, branch `phase8/intelligent-automation`, Tasks 28 and 31. The commit after it changes documents only. The version used in services was not
touched, there is no merge into main, and no installer was built from this code.

## Added since `32e7a99`
| Part | What |
|---|---|
| 8A Listening | A picture of what Pulse hears, how sure it is, a tempo typed by hand |
| 8B Automation | For each group: lowest and highest brightness, own way of following the music. A window for groups, Hybrid, protected groups, lost sound and moments of the music |
| 8C Show designer | Another version of a part, undo inside the designer, own orders. These are fixed rules, not artificial intelligence |
| 8D Synchronization | The timeline as MIDI timecode out |
| 8F Nocturne | The dialog "Record a cue"; no cut text at 150 % on 1536 x 960 |

## Faults corrected
1. In the show designer "Remove" and the list of kinds of part did not work (also in Trial 10).
2. `32e7a99` let links of old shows to ATEM, WING or Pulse Studio events start cues, although no page shows them. They do nothing again; "Learn" is the way.
3. 22 lines about cut text or keys in the check at 150 %, in Nocturne and Midnight; some name the same key twice.

## Evidence, this Mac (M4), Python 3.12
| Check | Result | Kind |
|---|---|---|
| `run_tests.py` | 123 files, 1,231 tests, 0 failed, 6 skipped | simulated |
| Frames with the automatic off, every setting filled in | the same bytes | simulated |
| Both ways of making frames, with group rules | the same bytes, 20 random mixes | simulated |
| `verify_service_show.py`, a copy of the church show | passed, 4,554 frames read | simulated interface |
| `verify_crash_recovery.py`, `verify_workspaces.py` | passed | simulated |
| `verify_show_designer.py`, a copy of the second rig (before the last two code commits) | passed | simulated |
| `verify_layout_settles.py --quick`, Midnight and Nocturne (before the dialog and the last two code commits) | passed | windows |
| `verify_small_screens.py`: Nocturne 100 % (1280 x 720, 1366 x 768) and 150 % (1536 x 960, 1920 x 1080), before the last two code commits; Midnight 100 % (1280 x 720, 1366 x 768, 1536 x 960) and 150 % (1536 x 960) | 26 pages each, 0 problems | windows |
| `verify_integrations.py` | 16 of 16 | loopback |
| `verify_midi_loopback.py --seconds 10` | passed; clock 128.01 for 128; timecode 2 ms off | loopback |
| Time the group rules take in each frame | 0.03 ms at 34 lights, 0.10 ms at 1,024, 1.1 ms at 16,384 (without rules 0.02, 0.06, 0.7) | measured, no output, not a qualifying run |

**Physically verified: nothing.** No light, controller, music or presentation program, real song or camera was used.

## Open
- **Windows and Linux:** nothing of Phase 8 checked there. Task 61 (Codex, Windows) is blocked: its turn was read-only and could not fetch the branch.
- **Phase 7, with Codex (Task 27):** late updates in the Windows hours at `f4f908b`; the corrections since then were not measured on Windows. No Windows result yet for `test_network_routes.py` and `test_leftovers.py`.
- **8A, 8B:** real songs, a real service. **8C:** a whole show by an AI model. **8D:** real programs, Pulse Studio's side, LTC out, Ableton Link.
- **8E:** camera, finding people, the page. **8F:** 18 pages, 11 dialogs, 17 drawings to be made. **8G:** the size table with music, 1, 3 and 8 hours. **8H:** installers for three systems, upgrade and rollback.
- Versions before `32e7a99`, the installed one too, can close when MIDI ports are looked for on macOS (`COMPATIBILITY.md`).
