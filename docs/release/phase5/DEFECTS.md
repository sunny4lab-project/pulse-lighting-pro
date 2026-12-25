# Defect register: candidate d724be7

## Open
| # | Weight | What | What to do |
|---|---|---|---|
| 1 | **Gate** | Never used on the church's lights in this version | `RIG_CHECKLIST.md`, supervised |
| 2 | **Gate** | No independent test by Codex yet | `QA_FOR_CODEX.md` |
| 3 | **Gate** | The owner has not approved the new look | Look at `All pages side by side.pdf` |
| 4 | Gate for Windows only | Windows was tested only on a GitHub machine: no real PC, no USB interface | Test on the PC that will be used |
| 5 | Gate for Intel Macs only | No real Intel Mac was tried. On GitHub's shared Intel Mac a frame is still late now and then (`TIMING.md`): in the measured run every one came while an unrelated real-time program stood still too, so that computer stops its processors | Run `diagnose_lock.py --witness 20` and the rehearsal on a real Intel Mac |
| 6 | Must do | Heads are not aimed. Every scene points straight ahead | Service guide, section 5 |
| 7 | Not tested | ProPresenter itself: the copy on this Mac is incomplete and cannot start (its Info.plist and resources are missing). A stand-in was used | Reinstall ProPresenter, then run it beside Pulse in the supervised session |
| 7b | Limit | LED bars are controlled as one light, not segment by segment. Amber and UV have no knob. Frost and iris are never sent | `docs/MIXED_FIXTURES.md` |
| 7c | **Gate** | The three-hour run has not been done on this exact commit (it passed on 554a385, whose bytes for the church's show are identical) | Codex's run, 25 December 02:55, or Claude's after it |
| 8 | Low | Hardware, Effects and Show Control need a little downward scrolling at 1536x1024 | Scroll |
| 9 | Low | Opening a page or resizing a window can pause the window for up to 0.7 s. Output keeps its timing | None needed |
| 10 | Low | Several test windows in one Python process can hang on macOS | `python run_tests.py` |
| 11 | Info | Not notarized (Mac) or code-signed (Windows) | Right-click, Open; More info, Run anyway |

## Fixed since 554a385
| What | Cause | Proof |
|---|---|---|
| **RGB bars and PARs without a dimmer channel could not be added** (found by Codex) | A dimmer channel was required | Pulse dims their colours; `test_calculated_dimmer.py` |
| **Lights could not be added by hand to a show that drives lights.** Only RDM worked; the file import makes a show simulation-only, for good | No such window | **Setup › Patch › + Add lights**; `test_add_lights.py` |
| Amber and UV were never sent | Missing from the list of colours that may be sent. They can be sent now, but only a remote command (OSC) can set them: there is no knob yet | same |
| **The rehearsal said "passed" with late or dropped frames** (found by Codex); write errors were excused by any unplug test, memory growth was not judged | A lenient verdict | Every limit must be met; `test_qualification.py` turns the verdict with every single miss |
| A qualification run could share the computer with builds and tests (found by Codex) | No reservation, no record | The run reserves the computer, measures other programs each minute, and does not count when they were busy |
| `verify_workspaces.py` failed falsely with the graphics card (found by Codex) | It watched only one of two drawing paths | Both are checked |

The church's show is untouched: 7,800 frames of three show files (every scene, brightness, group level and blackout) are byte for byte those
of 554a385.

## Fixed since 0b2c9ab
| What | Cause | Proof |
|---|---|---|
| **DMX frames up to 117 ms late on a busy Mac** or with Pulse behind other windows. `a096e8a` and `0b2c9ab` have this. It was first put down to GitHub's Mac; that was wrong | macOS delays the timers of ordinary threads. The output thread now runs in the real-time class | GitHub's Macs, 5 s: 42 and 31 late frames before, 0 and 0 after |
| **Late frames when another part of Pulse is busy on an overloaded Mac** (63 ms on the Intel Mac) | A thread that lost the processor while it held Python's lock kept the output thread waiting. While output runs, Pulse's threads keep a steady priority; it is put back afterwards | GitHub's Intel Mac, 3 x 15 s: 103 late frames before (worst 553 ms), 1 after (68 ms) |
| Windows: frame times rounded to 16 ms steps | A coarse clock. Frames now follow the fine one | GitHub's Windows: the blackout test 4 of 5 before, 8 of 8 after |
| A theme or text-size change paused the window up to 1.9 s | Round shapes were drawn again each time | 0.7 s to 0.15 s; 243 pictures identical in five themes |
| At 1280x720 with 200 % text, Programmer hid zoom, Grid and Stage design | No room | They are in a "…" menu; `test_phase4_ui.py` |
| The stage-size caption covered lights in small panes | | Hidden there |
| A killed run left hidden `.pulse-….tmp` files beside the show | | Removed at the next save or start, only Pulse's own names, older than 10 minutes; `test_leftovers.py` |

## Fixed in 0b2c9ab, since 1514719
| What | Proof |
|---|---|
| **Touching a slider, palette or remote control during a fade stopped the fade for every light.** The others stayed half way between two scenes. `a096e8a` still does this | `test_edit_during_fade.py` fails on the old code; `verify_service_show.py` reads it from the output |
| Undo and Release in a fade could bring back a half-faded look | same |
| On small screens with large text the current and next cue were not named in the bars | the status bar names them |
