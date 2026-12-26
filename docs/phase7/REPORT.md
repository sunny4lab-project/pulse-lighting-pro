# Phase 7: Universal Lighting Engine, what is done and what is left

Branch `phase7/universal-engine`, 26 December 2026, code `d0c3343`, started from Phase 6 `3254b84`. **Not for Sunday, and not released.** The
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
| Figma designs | Fixture inventory, Bulk patch, Pixel mapping, Network routing, Large stage. **Look approved by the owner on 26 December 2026**; the program has not been changed to match them yet | Figma, "Phase 7 - review" |
| Installers | Trial 7 for macOS, Windows and Ubuntu: a name and settings of their own beside the Sunday version, no automatic RDM | `INSTALLERS.md` |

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

## Left to do
| What | Why it is open |
|---|---|
| **Real interfaces and nodes**: several USB interfaces at once, real Art-Net and sACN nodes, real light | Supervised. Nothing here has touched hardware |
| Multicast on a real network | Switches, IGMP and nodes of several makers. Art-Net broadcast is not built |
| A Windows or Linux computer of one's own | Only GitHub's shared ones. No hour-long run there |
| Second port of a DMX USB Pro Mk2 | Needs the interface |
| A lost line that never was used before | Output still refuses to start until it was plugged in once |
| Each line in a thread of its own | A stuck interface can hold up the others for up to 0.1 s, once, when it fails |
| Light on surfaces in 3D | From 64 lamps at most; all others are drawn with their own beam and colour |
| Pictures as animated cues; pixel maps with named colours; video | Not built. A still frame can be stored in a cue |
| Colour mixing for named emitters | They have knobs; a colour picker does not mix them in |
| Memory of the whole computer running out | Only failures of saving were tried. Pulse does not yet warn before it happens |
| The undo list | Each undo step of a rig this size takes about 0.1 s to store |
| The look | The owner approved the five new Figma frames on 26 December 2026. The pages in the program do not match them yet, and their look is not approved |
| Intel Macs | The Trial for the Mac is for Apple processors. The universal build has no fast way for large rigs |

## Going back
Nothing has to be undone: Phase 7 is a branch and a folder of its own (`~/Downloads/pulse-phase7`). Remove the Trial like any program; its settings are in a folder of their own (`PulseLightingPro-Trial7`).
