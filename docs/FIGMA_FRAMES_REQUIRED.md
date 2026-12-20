# Figma frames required to finish the redesign

Figma file `Jskv4kOlpFENqQ7bgIGAkX` was checked on 19 Dec 2026. It holds three approved frames in the
Studio Workbench / Performance Deck / Guided Setup system:

| Frame | Node | Implemented as |
| --- | --- | --- |
| D · Studio Workbench / Hardware | 80:1036 | Program → Hardware (and the Program shell) |
| E · Performance Deck / Live operator | 80:1358 | Live mode |
| F · Guided Setup / Hardware | 80:1485 | Setup → Connections |

Reusable components already in the file: `Alternative / D / workspace nav` (80:1052), `D / status
summary` (80:1105), `D / channel cell` (80:1196), `E / cue list item` (80:1391), `F / status summary`
(80:1573), `Stage / Fixture marker` (73:977), `Stage / Position target card` (73:1019).

The pages listed below are only drawn in the earlier "Pulse Lighting Enterprise" frames (48:906,
53:907–53:1262, 73:549/73:734) or not drawn at all. The application keeps those earlier layouts inside
the new shell, themes and scaling, and no replacement layouts have been invented for them.

## What every new frame needs

- **Size:** 1536 × 1024 (the size of the existing frames). Also a **1280 × 720** variant for any page
  whose layout changes at that size. The application has to fit 1280 × 720 and 1366 × 768 at 100 %
  text without clipping (checked by `verify_small_screens.py`).
- **Shell (unchanged):** use the 80:1036 control bar (PULSE · show menu · Master · Output · Blackout),
  the LIVE / PROGRAM / SETUP row with GO / HOLD / STOP, the Workspaces sidebar (80:1052, expanded and
  icon-only), and the engine status footer.
- **Typography:** Inter Regular / Medium / Semi Bold / Bold, at the type scale of 80:1036.
- **Themes:** draw in Midnight. The other four themes come from tokens, so no extra frames are needed.
- **States:** for each page, show the empty state (no show, or nothing selected), the normal state,
  and the state named in its row below.
- **Controls:** only the controls listed below. Each one already works in the application and must
  keep a place on the page. Please mark anything to drop rather than leaving it out silently.

## Program pages (Studio Workbench)

| # | Frame name | Content the frame must place (all implemented) | Extra states |
| --- | --- | --- | --- |
| 1 | D · Studio Workbench / Dashboard | Current cue, fixture inventory count, active universes, output state; live stage preview (3D) with Open Visualizer and Edit stage (F12); cue queue; universe output meters; recent activity log; Open show control | Output live; output fault |
| 2 | D · Studio Workbench / Programmer | Groups and fixture pool (group chips, 32-tile pages with ‹ ›, name + universe.address per tile); stage preview (Perspective / Top / Front, Grid, Fit, zoom − +, Stage configuration, Snap to grid); attribute programmer (Dimmer, Position, Color, Gobo, Beam, Focus; XY pad; dials; colour swatches); executor bank (bank, grand master, fade seconds, ten executors with GO / FLASH / Store / fader); cue stack and output monitor | Fixtures selected; 1280 × 720 variant (today the densest page) |
| 3 | D · Studio Workbench / Fixtures | Fixture library (search, type filters with counts); fixture preview (Test, Identify, Home, Default); fixture controls with the tabs Control, Attributes, DMX Map, Macros, Limits, Advanced (intensity fader, pan/tilt pad and readouts, colour wheel, beam / gobo / prism / iris / shutter / zoom / focus cards); patch inspector (name, universe, address, personality, group, stage layer, Apply, Patch Manager); fixture inventory table with selection tools (All, None, Invert, Odd, Even, 1st ½, 2nd ½, Out→In, In→Out, Reverse), Clone, Copy values, Highlight, Export, paging; position presets (9 targets, + Target); header actions Test fixtures, Import RDM fixtures, Profile library, + Add fixture | 2 fixtures selected (mixed values); 1280 × 720 variant: the fixture controls card is cramped there today |
| 4 | D · Studio Workbench / Scenes | Service look picker and Store current look; group master; Undo / Redo; palettes (category, name, Store, Recall, Pick colour); fade in / out, effect phase, HOLD / Resume fade, Save snapshot; cue stack and timeline list with bank / executor / delay, Add cue, Remove, Up, Down, Stack GO, Play timeline, Reset; timeline clock source (Internal, MIDI Timecode, SMPTE LTC) | Waiting for timecode |
| 5 | D · Studio Workbench / Effects | Effect library (type filter, 16 effects, + New preset, Delete); editor (movement curve graph, Apply to selection / Apply as new layer, Use current selection, New effect, Stop all); parameters (target, effect, rate, depth, phase, spread, group offset, direction, grouping, colours, animate slow strobe); effect assignments (layers with pause / remove); header Movement curve, Pixel Map, Favorite looks | Three layers running |
| 6 | D · Studio Workbench / Visualizer | Stage view (Perspective / Top / Front, Grid, Fit stage, zoom); saved views (12, Save view); stage layers (Stage and room, Beams, per-group ON/OFF, LED screen image / default); fixture inspector (patch, position, intensity, mounting, ‹ ›, Open fixture controls) | Fixture selected; stage-design mode (73:734 content) |
| 7 | D · Studio Workbench / Patch | Selected universe, assigned addresses, patched fixtures, address conflicts (summary cards → 80:1105); DMX channel map (universe, 001–256 / 257–512, 32 per row → 80:1196); universes list with state; output routing (protocol, node, universe, Edit routing); suggested fix box; fixture assignments table; header actions Import / bulk edit, Import RDM fixtures, Review RDM channel mapping, Export | Address conflict with suggested fix (59:63 content) |
| 8 | D · Studio Workbench / Show Control | Current cue and next cue cards; master output (grand master, BLACKOUT, output disarmed / live); cue stack table (stack picker, Follow active, timing edit with Apply timing / Update cue); playback controls (GO NEXT CUE, Previous, Hold, Stop, Release programmer); output monitor; live preflight checklist; Open output arming, Open Timeline | Live preflight not ready (59:303) |
| 9 | D · Studio Workbench / Timeline | Transport (play, hold, stop, start, loop, snap, zoom − / + / %, Fit timeline, clock state); timeline sequence (cue blocks with fades, markers row, effects row, drag to move / resize); cue inspector (start, wait, fade in / out, follow, Apply timing, Update cue, GO this cue, Earlier / Later, Remove); + Add cue; Hide inspector | Running at 00:12 with the playhead; inspector hidden |
| 10 | D · Studio Workbench / Executors | Executor bank (bank number, ten faders with GO / FLASH / Store, labels from cues), Blackout, HOLD / Resume, Restore preview. Today this is the former Live page's fader bank, kept as a Program page because 80:1358 has no executors | — |
| 11 | D · Studio Workbench / Shows | Current show, Save show, Open show, Recover an autosave, autosave interval and retained versions, recovery folder status, show file details | Recovery available |
| 12 | D · Studio Workbench / Settings | Interface (theme, text size 100–200 %, density); workstation and sign-in (status, trusted workstation, idle lock, Administrator step-up, Sign in, Switch operator, Lock console, Forget this workstation, Manage accounts); workspace layout (Live panels, sidebar, Reset layout); window (Fit to screen, Fullscreen, Maximize, Restore); preview settings (stage refresh, grid, snap, slow strobe) | Locked console; step-up requested |
| 13 | D · Studio Workbench / Integration Center | One card per path with live state and Settings: OSC, Companion and Stream Deck, MIDI, control mappings, tempo and sync, timecode, browser remote, audio input; "Not available in this version" list; Integration Monitor. The current page uses the 80:1036 card language without its own frame | OSC listening; MIDI not available |

## Setup steps (Guided Setup)

80:1485 draws only step 1, Connections. Today the other steps open Program pages:

| # | Frame name | Content | Today |
| --- | --- | --- | --- |
| 14 | F · Guided Setup / Fixture patch | Step 2: add fixtures (profile library, RDM import, Lightkey / GDTF import), universe and address assignment, conflict check, the guided address check for non-RDM fixtures (one fixture lit at a time, operator confirms) | Opens Patch Manager |
| 15 | F · Guided Setup / DMX monitor | Step 3: 48-channel paged monitor per universe, fixture-presence (RDM reply / no reply / not checked), pause | Opens Hardware at the monitor |
| 16 | F · Guided Setup / Advanced | Step 4: driver choice, refresh rate, sACN priority, RDM discovery options, engineering tools, supervised acceptance session | Opens Hardware → Advanced |

## Live (Performance Deck)

80:1358 is implemented. Two items need a decision in Figma:

| # | Item | Today |
| --- | --- | --- |
| 17 | E · Performance Deck / 1280 × 720 | Tighter keys and folded cue cards, so playback and quick looks stay side by side (built from 80:1358 proportions; please confirm or redraw) |
| 18 | Executors on Live | 80:1358 has no fader bank; it is the Program → Executors page (#10) |

## Remaining components to draw

- Fixture pool tile (selected / unselected / mixed) for #2.
- Attribute dial and XY pad for #2 and #3.
- Timeline cue block (normal / selected / running, with fade handles) for #9.
- Effect layer row (running / paused) for #5.
- Executor (fader, GO, FLASH, Store, label) for #10.
- Integration card (state colours: good, warning, muted) for #13.
