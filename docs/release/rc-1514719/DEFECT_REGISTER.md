# Defect register, candidate 1514719

## Open
| # | Severity | What | Way round |
|---|---|---|---|
| 1 | Release gate | Windows: built and tested only on a GitHub machine, never on a real PC or with a DMX interface | Test on the Windows PC that will be used |
| 2 | Release gate | Not tested on physical fixtures | `docs/RIG_CHECKLIST_2026-12-27.md` |
| 3 | Low | A theme or text-size change pauses the window up to 1.9 s; output timing is not affected | Do not change them in a service |
| 4 | Low | At 1280x720 with 200 % text, Programmer hides the zoom, Grid and Stage design keys | Scroll on the stage; Settings; Visualizer |
| 5 | Low | At 1280x720 above about 125 % text the NOW and NEXT keys step aside | Live and Show Control show both |
| 6 | Low | On Hardware, Effects and Show Control at 1536x1024 the last card needs a little downward scrolling | Scroll |
| 7 | Low | Several test windows in one Python process can hang on macOS (Tk). Older revisions do it too | `python run_tests.py` runs one file per process |
| 8 | Low | `test_escape_blackout_reaches_every_focus_state` can fail when other windows take the keyboard | Run it alone |
| 9 | Info | Ad-hoc signed, not notarized | Right-click, Open |
| 10 | Info | In `a096e8a` the USB listing still pauses the program about 20 ms every 16 s (1 late frame in 24 samples) | Codex to judge |
| 11 | To judge | `test_a_blackout_frame_does_not_make_the_next_frame_late` failed on GitHub's shared Mac (5 to 7 late frames in about a second, twice) and once on its Windows machine. It passes here (8 of 8). It runs without the precise timers the app switches on with output; `production_preview.py` is the same as in `a096e8a`; the rehearsal had 163 blackouts and 0 late frames | Codex: repeat on real machines |

## Fixed in this candidate
Endless layout loops (Stage design after a theme change; Patch at 200 % text) · resizing Effects took 1.4 s a step · USB
listing paused output threads · beams followed the interface theme · "LIVE OUTPUT" and "Physical output session" were shown
while output was off · pink Blackout key in Studio Light · stage shown small in its frame · long folder paths broke Shows.

## Different from Figma on purpose
Navy and cyan of the Effects frame on every page · side menu instead of the Effects frame's top menu, so GO, HOLD, STOP,
Master, Output and Blackout stay visible · the stage is drawn from the show, not a photograph · controls the frames leave out
are kept · Live has no ruled card titles, as in its own frame.
