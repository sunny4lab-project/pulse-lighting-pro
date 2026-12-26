# Independent verification of Phase 7

For Codex or anybody else. **Everything is simulated**: pretended USB interfaces, and network output that stays in this computer. Nothing here opens an
interface, sends DMX to a light or asks a fixture anything (RDM). Phase 7 is a trial; accepting it does not make it the version for services.

## Before
1. The computer must be free: no build, no other test. `python qualification.py free` and `python qualification.py quiet 10` (other programs: 15 % at most).
2. A **clean copy** of the commit named in `REPORT.md`: `git clone`, then `git checkout <commit>`. The verdict names the commit and fails on a changed file.
3. Python 3.12 with `numpy pillow moderngl anthropic pypdf pyserial cryptography "websockets>=15,<18" mido`.
4. On the church's Mac an interface is plugged in. Put `~/Downloads/pulse-lighting-pro-phase4/installers/test-guard/guarded.sh` before each command: macOS then
   refuses every access to serial ports. It proves that the block works before it starts anything.

## What to run
| # | Command | Time | Passed when |
|---|---|---|---|
| 1 | `python run_tests.py` | 5 min | "0 files failed" |
| 2 | `python measure_capacity.py --seconds 15 --json capacity.json` | 8 min | `late`, `fade_late`, `start_late`, `stage_late`, `network_missing` are 0 at each size |
| 3 | `python measure_endurance.py --lights 8192 --json hour.json` | 1 h | "PASSED" and exit code 0. Also with 1024, 4096 and 16384 |
| 4 | `python observe_rehearsal.py run church.json -- python verify_service_rehearsal.py --minutes 60 --fault-every 10 --window-work --show SHOW --profiles FOLDER --json church.json` | 1 h | "PASSED" and "The figures agree" |
| 5 | `python verify_show_compatibility.py check …`, `verify_show_restart.py`, `verify_crash_recovery.py SHOW FOLDER`, `verify_workspaces.py`, `verify_small_screens.py` | 10 min | Exit code 0 |

One after another, never two at once. The limits are in `qualification.py` and were not changed for Phase 7: 0 late, 0 dropped, window pause 500 ms,
memory growth 32 MB in an hour (middle of the last 15 minutes against minutes 15 to 30). `measure_endurance.py` reads memory every 5 seconds since 26 December
and compares each page with itself; the worst page counts. `test_endurance_limits.py` shows that a leak is still found.

## Prove that the tests can fail
| Change in the copy | Must fail |
|---|---|
| `vector_look.py`: `np.maximum(own, whole)` to `own` | `test_vector_look.py` names universe, channel and light |
| `network_route.py`: `universe >> 8` to `0` in `group` | `test_network_routes.py`, the group addresses and the receiver of universe 300 |
| `installation_output.py`: remove `line.dark=True` in `bring_back` | `test_network_routes.py`, a returned line is lit |
| `enterprise_console.py`: `if self.live_output.running and not gpu_stage.opened():` to `if False:` | `test_large_stage.py`, the card is opened during output |
| `pixel_engine.py`: `neutral = mine.min(1)` to `mine.max(1)` | `test_large_rig_pages.py`, all at once and light by light differ |
| `network_workspace.py`: `if taken:` to `if False:` | `test_large_rig_pages.py`, a universe on two lines |
| `light_changes.py`: `app.cues, app.palettes, app.cue_effects = cues, palettes, effects` to `app.palettes, app.cue_effects = palettes, effects` | `test_large_rig_pages.py`, a removed light is left in a cue |
| `large_stage.py`: `here = np.nonzero(shown)[0]` to `here = np.nonzero(shown)[0][1:]` | `test_large_stage.py`, every light is in the picture |

## What this cannot show
Real interfaces, real nodes, a real network and real light. For those: supervised, one line at a time, blackout first, with receivers that are not in use
elsewhere. With multicast, **every** receiver on that network that is set to the universe follows: use the lighting network only, and look first who else sends
(Hardware, "Discover network" listens and names other sACN sources).
