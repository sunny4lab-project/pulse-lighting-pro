# Phase 7: Universal Lighting Engine, what is done and what is left

Branch `phase7/universal-engine`, 26 December 2026, code `0ea5619`, started from Phase 6 `3254b84`. **Not for Sunday, and not released.** The
candidate `d724be7` is unchanged and gets nothing from here. **Everything below is simulated or loopback:** pretended USB interfaces, network output
to receivers on the same computer. **Physically verified: nothing.** No light was used and no RDM was sent. Causes and limits: `AUDIT.md`. How it is
built: `ARCHITECTURE.md`. All measurements, also those that failed: `CAPACITY.md`. How to check it independently: `VERIFY.md`.

## The completion order
| Asked for | State | Proof |
|---|---|---|
| Multicast sACN beside the other ways out | Done. Loopback only | `test_network_routes.py` |
| Universe routing, choice of network interface, source priority, fault recovery | Done. A route can name the interface and a priority: `net:sACN:multicast@en5#120`. A lost interface takes only its own line along; it comes back dark | same |
| Several USB and network interfaces at once | Done with pretended USB and loopback. Never tried with real ones | same, `test_universal_engine.py` |
| Figures for each interface | Hardware shows for each line: frames and traffic a second, errors, queue full, hand-over time, last error | same |
| No limit on lights in the 3D stage | Done: every light is drawn, no pages of 64 | `test_large_stage.py` |
| Adjustable quality and level of detail | Settings: Automatic, Low, Medium, High. Automatic gives up sharpness before it takes time from DMX | same |
| Selecting, camera, large layouts, pixel maps | Click, Ctrl or Cmd and drag a box, orbit; 16 ms for a picture of 16,384 lights on this Mac | `CAPACITY.md` |
| Consistent effects and fades at 8,192 | Done: 25 new values a second, fades too (Phase 6: 8 to 12) | `CAPACITY.md` |
| Hour-long runs in steps | See `CAPACITY.md`, with the runs that failed and why | results |
| Windows and Linux | All tests, the ladder up to 16,384 and three minutes through all pages, on GitHub's shared computers. No hour there, no computer of one's own | `CAPACITY.md` |
| More than 8,192 | 16,384 measured. 32,768 ran for seconds only: late 0, but fades slow to 12 a second. Not a supported size | `CAPACITY.md` |
| Figma designs | Fixture inventory, Bulk patch, Pixel mapping, Network routing, Large stage. Look approved by the owner on 26 December 2026, and **built into the program the same day**, see below | Figma, "Phase 7 - review"; `test_large_rig_pages.py` |
| Installers | Trial 7 for macOS, Windows and Ubuntu: a name and settings of their own beside the Sunday version, no automatic RDM | `INSTALLERS.md` |

## The five approved screens in the program
| Screen | Where | What is new |
|---|---|---|
| Fixture inventory | Fixtures, "Inventory" | 200 lights a page, groups as a tree, "Not placed", "No profile", "Overlaps"; rename in order, another group, another profile and removal for many lights at once |
| Bulk patch | Patch, "Bulk patch" | Plans while one types: universes used, a map of 60 universes, the first and last light. Nothing changes before "Patch ... lights" |
| Pixel mapping | Effects, "Pixel Map" | Preview until "Run on the lights". Speed, brightness, size, direction; as on the stage or in rows; looks kept with the show; a cue can begin a look |
| Network routing | Hardware, "Network routing" | Every line with its traffic; add, change and remove network lines; what happened in this session; other sACN consoles and their priority, only by listening |
| Large stage | Visualizer, from 65 lights on | What the selected lights have in common, detail on the page, words under the picture. With 64 lights or fewer the page is as it was |

Pictures: `pictures/page-*.png`, 2,048 pretended lights; the events and the other console in the network picture are examples.

**Different from the drawings, on purpose**
- The program's own colours (Midnight) stay the default. The blue of the drawings is the new theme "Workbench" in Settings (`pictures/page-inventory-blue.png`).
- Icons in the list on the left, card titles with a line, and a small path above each title, as on every page of the program.
- "Wave" is an eighth pattern, because the old Pixel Map had it. That window is still there under "More". "Remove look", "Queue full" and "With a position" were added.
- "Snake" and "Columns" only change how new lights are drawn on the stage plan. Where they really hang is set in Stage design.
- Adding, changing or removing a network line needs Output off and somebody signed in who may change hardware, as on Hardware.

**Measured with the new pages** (10 seconds each, this Mac, simulated): 0 late frames at 1,024, 8,192 and 16,384 lights; the new pages open in 0.02 to 0.22 s. Fades at
16,384 renewed 22 times a second (24 in the morning). Opening, searching, a plan for 4,000 lights and a running pixel map with 16,384 lights: 0 late, longest gap 45 ms.
On GitHub's shared computers (run 52024706729, `results/github-f4f908b.txt`) all tests pass on Windows, Ubuntu and macOS. Ubuntu: 0 late everywhere. Windows: 1 late
frame (69.8 ms) at 1,024 lights, 0 at all other sizes up to 16,384 and through all pages; its longest window pause was 1.5 s. The virtual Mac, which has no graphics
card: 1 late through all pages, 1 with the 3D stage at 1,024 lights, and 16 with the 3D stage at 8 lights (longest gap 273 ms). On the church's Mac, with its card, that was 0.
The hour-long runs were **not** repeated with this code; they stand for `fa0f2fe`.

## What the engine does
| Asked for | What there is now | Proof |
|---|---|---|
| No artificial limits | Universes up to the protocols' own numbers; no number on lights, groups, copies, timeline steps or imported lights | `test_universal_engine.py` |
| Several USB interfaces, Art-Net and sACN nodes at once | One line for each interface and node. A range of universes goes to a node in one step ("1-64") | same; rehearsal with a mixed show |
| Independent recovery | One line that fails does not stop the others. It comes back held dark until the operator releases it | same; rehearsal |
| Hardware that is missing | Output starts with the lines that are there; a missing one joins, dark, when it is plugged in. It must have been used before | same |
| Diagnostics for each line | Hardware, Routes: state, frames, errors, hand-over time, last error of each line | same |
| Capability-based control | Programmer knobs are those the selected lights have. Any lamp colour a manual names can be a channel (`Emitter Warm white`) | same |
| New kinds of light through profiles alone | Yes, for intensity, colours, movement, beam functions, strobe and segments | same |
| Mixed makers | Heads, washes with and without dimmer, segment bars and front lights together. The library has 5,167 modes; they were not each tried | rehearsal |
| Bulk profiles | Show menu, Fixture profiles: what is in use, another profile for many lights at once with a preview, a folder of makers' files | same |
| Bulk patching, copying, conflicts | Any number, all or none; copies go to free addresses; overlaps are refused | same |
| Groups in groups | "Bars > Left > Upper". Masters multiply on the way down. All groups can be reached on every page | same |
| Large pixel maps | Every segment is a dot; seven patterns or a picture laid over the lights | same |
| Inventory | Search by name, group, model, "U3", "3.101" or "ch24", several words together. The table holds only the page that is shown | same |
| Large stage | "Whole rig from above", and the 3D stage: all lights in one picture, click to select | same |
| Large shows | Written in small pieces with a sign of life to the output, opened with one reading | same |
| Full disk, no memory | The old show file stays whole; autosave says what went wrong and goes on | same, by simulated faults |

## Found on the way
- **A running pixel map at 16,384 lights left the window no time at all.** Colours were worked out dot by dot. Now all at once, with the same bytes.
- After a change of the page around it the large stage could show a picture that did not answer clicks. Found by a new test and fixed.
- Renaming a light did not take along that its values had been set by hand. It does now.
- **Opening the graphics card held the output up for 52 to 59 ms**, one second after output was switched on with 16,384 lights: the one late frame of a
  whole hour. It is now opened before the first frame. The Sunday version also opens the card, about 1.5 s after the program starts; with the church's
  8 lights this never made a late frame in its qualification. Waiting a few seconds before switching Output on avoids it altogether.
- **The Settings page could freeze the window on Windows.** The row of window buttons and the width of the page answered each other for ever. It was rare,
  and it was found by tracing the window (`trace_window.py`). A row now comes to rest after six moves at one width (`test_flow_settles.py`). The same
  row is in the Sunday version; there it was never seen on a Mac, in any test or qualification run. The church runs Pulse on a Mac.
- **On a very slow Windows computer the graphics check stopped the window for over 2 s, and the output went dark.** It runs beside the window now.
- Python's tidying of memory held everything for up to 64 ms with 16,384 lights. It is done in small steps now.
- On Linux without a graphics card the 3D picture delayed DMX by up to 0.4 s. Large rigs get the plain picture there.
- The first drawing of the whole window takes GitHub's Windows computer 1.9 s. It happens when the program opens, before output can be on. Pages opened later took up to 1.5 s there; at 2 s the output goes dark.
- A test on Windows used the computer's own settings folder and waited for ever at the question about an unsaved show. Every test file has a folder of its own now.
- The memory rule of the endurance test compared different pages with each other (`CAPACITY.md`).
- **A save could have blacked out a very large show.** With 8,192 lights and about 55 cues it would have taken longer than the output's
  2-second watchdog. Now 0.3 s with 40 cues. The church's show is saved in a few milliseconds and was never near this.
- A show above 64 MB could be saved but not opened again.
- The Patch and Show Control pages read the whole stored output set-up from disk at every refresh.
- The pixel map showed some colours muddied by the theme. The light itself was right.
- On the Live page and in the Programmer only the first six groups could be reached.

## Since then, on branch `phase7/completion` (27 December 2026, not in Trial 7 or 8, simulated only)
| What | Proof |
|---|---|
| A stuck interface no longer delays the others, nor the end of output. Before, one that never answered stopped all output and Output off for ever | `test_output_lanes.py`: a hanging port, 1 s, the others stay under 60 ms. With the senders switched off the same test never ended |
| No cost: 128 to 16,384 lights, 0 late frames and 25 new values a second before and after, longest gap 47.9 ms (before 42.8) | `measure_capacity.py`, 10 s each, this Mac |
| The colour picker uses every lamp of a light: white, warm and cool white, amber, lime. White lights go from cool to warm. Lights with red, green, blue and plain white stay as they were unless Settings says "All lamps" | `test_color_mix.py`: 125 colours on 5 kinds of light, at most 2 of 255 off by calculation. Not measured at a light |
| Colour palettes keep amber, UV and named lamps (they were left out without a word). An older Pulse still opens the show | `test_color_mix.py` |
| The stage views draw warm white warm, and amber, lime and UV also with 64 lights or fewer | same |
| A warning in the header when the computer runs short of memory; the show is saved soon | `test_memory_watch.py` |
| An undo step of 16,384 lights: 3 ms instead of 119, and 15 MB for 20 steps instead of 145 | measured on this Mac |
| Raspberry Pi and ARM64: research | `ARM64_RESEARCH.md` |
| Videos on the pixel map | `test_pixel_video.py`; a 4K video of 90 s at 240 pictures a second: 108 s to prepare, 77 MB of memory. With 34 lights, a video running and another being prepared: 25.0 frames a second, longest gap 40.6 ms, 0 late (30 s, simulated) |
| 3D stage with 16,384 lights while the camera turns: 12.3 pictures a second (before 6.6), 0 late, longest gap 45.8 ms. 1,024 lights: 14.9, the limit is 15 | measured on this Mac, 10 s each |
| The five approved Figma screens compared again with the program, frame by frame (90:1209, 1483, 1757, 2031, 2305) at 1536 x 1024 | Same cards, order, controls and words. Differences: those listed below under "on purpose", "Video…" beside "Picture…", and "3D room" on the stage |
| Pixel looks fade with their cues | `test_large_rig_pages.py`, `test_vector_look.py` (the same bytes one by one and all at once) |
| **Fault found in Trial 7 and Trial 8:** "Gradient" with a size below 100 % gave values outside 0 to 255. With fewer than 256 lights output stopped with an error, with more a colour jumped to full. The Sunday version has no size setting and is not affected | `test_no_pattern_of_any_size_leaves_what_a_channel_can_hold` |

All 109 test files, each by itself: 1,004 tests, 0 failed, 6 skipped. The church show, all workspaces and the small-screen check pass (simulated). No installer was made from this code yet.

## Left to do
| What | Why it is open |
|---|---|
| **Real interfaces and nodes**: several USB interfaces at once, real Art-Net and sACN nodes, real light | Supervised. Nothing here has touched hardware |
| Multicast on a real network | Switches, IGMP and nodes of several makers. Art-Net broadcast is not built |
| A Windows or Linux computer of one's own | Only GitHub's shared ones. No hour-long run there |
| Second port of a DMX USB Pro Mk2 | Needs the interface |
| A lost line that never was used before | Output still refuses to start until it was plugged in once |
| Light on surfaces in 3D | From 64 lamps at most; all others are drawn with their own beam and colour |
| Pixel maps with named colours | Not built |
| Video from a camera or another program | Not built; files only |
| MOV and MP4 on Windows and Linux | Only when the computer has ffmpeg. That way is written but was not tried: this Mac has no ffmpeg |
| Hour-long runs with the new pages | Only short runs so far |
| Memory of the whole computer running out | Pulse warns now (`memory_watch.py`). Tried with pretended readings, not by filling a computer |
| Colour effects and pixel maps on lights with more lamps | They set red, green, blue (the map plain white too); warm white or amber that is on shines through. Changing it would change scenes of existing shows |
| The look | The owner approved the five Figma frames on 26 December 2026. The pages built from them wait for the owner to look at them in the program |
| Intel Macs | The Trial for the Mac is for Apple processors. The universal build has no fast way for large rigs |

## Going back
Nothing has to be undone: Phase 7 is a branch and a folder of its own (`~/Downloads/pulse-phase7`). Remove the Trial like any program; its settings are in a folder of their own (`PulseLightingPro-Trial7`).
