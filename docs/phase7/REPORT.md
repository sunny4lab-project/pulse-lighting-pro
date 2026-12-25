# Phase 7: Universal Lighting Engine, what is done and what is left

Branch `phase7/universal-engine`, 25 December 2026, code `39c6222`, started from Phase 6 `3254b84`. **Not for Sunday.** The candidate
`d724be7` is unchanged and gets nothing from here. **Everything below is simulated:** pretended USB interfaces, network output to receivers
on this Mac. No light was used and no RDM was sent. Causes and limits: `AUDIT.md`. All measurements: `CAPACITY.md`.

## Done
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
| Large stage | "Whole rig from above": all lights in one picture, click to select | same |
| Large shows | Written in small pieces with a sign of life to the output, opened with one reading | same |
| Full disk, no memory | The old show file stays whole; autosave says what went wrong and goes on | same, by simulated faults |

## Found on the way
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
| Windows and Linux | Only this Mac was measured. The quick network way is not used on Windows, so its capacity will be lower |
| Multicast sACN and Art-Net broadcast | Only unicast to a named address. Many nodes expect multicast |
| Second port of a DMX USB Pro Mk2 | Needs the interface |
| A lost line that never was used before | Output still refuses to start until it was plugged in once |
| Each line in a thread of its own | A stuck interface can hold up the others for up to 0.1 s, once, when it fails |
| The 3D stage | Draws a few dozen lights at a time, page by page, and lights surfaces from 64 lamps at most. The view from above is the one for all |
| Pictures as animated cues; pixel maps with named colours; video | Not built. A still frame can be stored in a cue |
| Colour mixing for named emitters | They have knobs; a colour picker does not mix them in |
| Memory of the whole computer running out | Only failures of saving were tried. Pulse does not yet warn before it happens |
| The undo list | Each undo step of a rig this size takes about 0.1 s to store |
| Figma frames | None exist for Fixture profiles, Whole rig from above and the line message. The owner decides about the look |

## Going back
Nothing has to be undone: Phase 7 is a branch and a folder of its own (`~/Downloads/pulse-phase7`). There is no installer of it.
