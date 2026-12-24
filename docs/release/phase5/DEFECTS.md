# Defects: candidate 0b2c9ab

## Open
| # | Weight | What | What to do |
|---|---|---|---|
| 1 | **Gate** | Never used on the church's lights in this version | `RIG_CHECKLIST.md`, supervised |
| 2 | **Gate** | No independent test by Codex yet | `QA_FOR_CODEX.md` |
| 3 | **Gate** | The owner has not approved the new look | Look at `All pages side by side.pdf` |
| 4 | Gate for Windows only | Windows was tested only on a GitHub machine: no real PC, no USB interface | Test on the PC that will be used |
| 5 | Must do | Heads are not aimed. Every scene points straight ahead | Service guide, section 5 |
| 6 | Low | A theme or text-size change pauses the window up to 1.9 s. Output keeps its timing | Not during a service |
| 7 | Low | At 1280x720 with 200 % text, Programmer hides the zoom, Grid and Stage design keys | Scroll on the stage; Settings; Visualizer |
| 8 | Low | Hardware, Effects and Show Control need a little downward scrolling at 1536x1024 | Scroll |
| 9 | Low | If the program is killed while saving, a small hidden `.pulse-….tmp` file stays beside the show. The show itself is whole | Delete it |
| 10 | Low | Several test windows in one Python process can hang on macOS | `python run_tests.py` |
| 11 | Info | Not notarized (Mac) or code-signed (Windows) | Right-click, Open; More info, Run anyway |
| 12 | Explained | On GitHub's shared Mac the blackout timing test fails (7 late frames). That machine needs 43 to 111 ms for a bare 40 ms wait with none of this program running, so it cannot time DMX. The test is as strict as before; Windows, Ubuntu and this Mac pass | Codex repeats it on a real Mac |

## Fixed since 1514719
| What | Proof |
|---|---|
| **Touching a slider, palette or remote control during a fade stopped the fade for every light.** The others stayed half way between two scenes. `a096e8a` still does this | `test_edit_during_fade.py` fails on the old code; `verify_service_show.py` reads it from the output |
| Undo and Release in a fade could bring back a half-faded look | same |
| On small screens with large text the current and next cue were not named in the bars | the status bar names them |
