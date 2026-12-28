# How the Phase 7 engine is built

Branch `phase7/universal-engine`. Trial only: the version for services is `d724be7` and has none of this. For whoever changes or checks the code.

## From the show to the light
```
patch.levels, cues, effects, pixel map, masters        the show, changed only by the window's thread
        |
        |  every 40 ms, on a timetable (quick_output.LiveOutput._tick)
        v
Installation.frames()        fewer than 256 lights: light by light (lighting_state.resolve_app)
                             256 and more: all lights of a kind at once (vector_look), the same bytes
        |
        |  one set of frames: {universe: 512 bytes}
        v
InstallationOutput           a thread of its own at real-time priority sends 25 frames a second (production_preview, installation_output)
        |                    no new set for 2 s: the home frame goes out, dark (watchdog)
        +-- Line: USB interface         one universe each
        +-- Line: Art-Net receiver      a socket of its own (network_lines)
        +-- Line: sACN receiver         a socket of its own, a priority
        +-- Line: sACN multicast        a socket of its own on the network that was chosen
```
**Rule 1: the output thread never waits for the window.** Python lets one thread work at a time (its "lock"). Every step that held the lock for
long was found by measurement and changed: packets go out without giving the lock away (`fast_udp`), the graphics card is waited for without
it (`gpu_stage.wait_for_card`), memory is tidied in small steps (`quick_output.tidy_memory`), the set-up file is written before the first frame.

**A sender of its own for each way out** (`output_lanes`, 27 December 2026). With two or more ways out, the output thread only keeps the timetable and lays
the newest frame out; each USB interface, and all network lines of one network interface together, have a thread that sends. A stuck one holds up nobody.
After 0.25 s without an answer it counts as lost and comes back held dark, with a new sender. Output off waits a second or so for it at the most.
Blackout replaces whatever was waiting. The figures "late", "dropped" and "longest gap" are those of the worst line, so a slow interface still fails a
qualification. With one way out, as at the church, or with "independent lines" off, the output thread sends by itself as before.
Network lines without a named interface count as one way out, whatever card the system picks for them.

**Rule 2: a large rig is drawn from what was sent**, not worked out a second time.

## Network lines (`network_route`, `network_interfaces`, `network_lines`)
| | |
|---|---|
| One line is | protocol + receiver + network interface + priority. Universes with the same four share it |
| Written as | `net:sACN:multicast@en5#120`. Without `@` and `#` exactly as before. An older Pulse refuses the new forms; it does not send elsewhere |
| Multicast | Only sACN, only by a network the operator names, one hop (`TTL 1`). Universe 300 goes to 239.255.1.44 (E1.31) |
| Priority | 0 to 200, 100 when nobody chose. The receiver decides by it when two consoles send the same universe |
| Announcement | Every 10 s a multicast line says which universes it sends (E1.31 discovery), so other consoles can warn |
| End | Three packets say that this source ends. A backup console may take over at once, not after 2.5 s |
| Interface gone or with a new address | Asked once a second, because the system goes on accepting packets that no cable carries. The line is taken out, the others go on, it is tried again every second and comes back **held dark** |
| Figures of each line | State, frames, packets and kbit a second, errors, packets the system could not take at once ("queue full"), hand-over time |
| Not visible from here | What the network itself loses. DMX, Art-Net and sACN have no answer |

## The look of a large rig (`vector_look`)
Lights with the same channels form a *kind*; its values are one table. Effects, masters, pixel map, highlight, segments and reviewed limits work on
whole tables. Sine and cosine still come one by one from Python's `math`, because numpy's differ in the last digit and a last digit can turn a rounding.
`test_vector_look.py` compares the bytes with the old way: every effect shape, order, direction, with and without segments, and 150 random mixtures.
Without numpy, or below 256 lights, the old way is used. The church's 8 lights always use it.

## The 3D stage (`large_stage`, `gpu_crowd`)
| Lights | With a graphics card | Without, or with software drawing |
|---|---|---|
| up to 64 | The approved stage, unchanged | Outlines, unchanged |
| more | Every light in one picture: heads, beams, spots on floor and walls, bar segments, rings on selected lights | Every light and the spot it throws; no beams |

- **Detail:** Settings, "3D detail for more than 64 lights": Automatic, Low, Medium, High. It decides sharpness, how many lights light the room
  truly (0 to 64, all others throw a soft spot) and when a head becomes a dot. It never leaves a light out.
- **DMX first:** a picture begins just after a set of values was handed over, takes a fifth of the time at the most while output is on, and
  Automatic gives up sharpness when one takes more than 24 ms.
- **Selecting:** click, or Ctrl-drag (Command-drag on a Mac) for a box. The selection goes to the programmer.
- Lights that nobody placed stand in rows, and the picture says so. No position is invented in the show.
- "Whole rig from above" and the Stage design page also draw thousands as one picture.

## The pages for large rigs (Figma 90:1209 to 90:2305)
| Page | Opened from | Files |
|---|---|---|
| Fixture inventory | Fixtures, "Inventory" | `inventory_workspace.py`, `light_changes.py` |
| Bulk patch | Patch, "Bulk patch" | `bulk_patch.py`, on the rules of `add_lights.py` |
| Pixel mapping | Effects, "Pixel Map" | `pixel_workspace.py`, `pixel_looks.py`, `pixel_engine.py` |
| Network routing | Hardware, "Network routing" | `network_workspace.py`, `network_watch.py` |
| Large stage | The Visualizer itself, from 65 lights on | `visualizer_panels.py`; up to 64 lights it is as it was |

`workbench.py` holds what they share. Its table draws only the lines that are seen. The workspace in the list on the left leads back to the page they belong to.

- **Changes of many lights** (names, group, profile, removal) are worked out first and then done whole, in blackout and with Output off, everywhere the show
  mentions a light: cues, palettes, effects, stage, pixel looks. `fixture_rename.rename_fixtures` does one step for any number; two lights may trade names.
- **A network line** is replaced whole or not at all, and only while Output is off. What happens to lines is asked once a second and kept for the session.
- **Pixel looks** stand in the show file under `pixel_looks`: the looks, and which cue begins which. A show without looks is written exactly as before; an older
  Pulse reads past them. A look gives colours only. GO on a cue with a look fades it in, GO on one without fades it out; one begun by hand goes on until it is stopped.
- **From 256 lights on the colours of the map are written straight into the tables of `vector_look`**, all dots at once, the same bytes as light by light.
- **A cue fades its look** over its own fade-in time, after its delay, and Hold stops the fade (`pixel_looks.Fade`). A look that ends fades to the colours of
  the cue. A GO in the middle starts from the mixture of that moment. The same look in the next cue runs on. "Run on the lights" and Stop act at once.
- Other consoles are found by listening. An announcement does not say a priority, so the first universes of each console are joined for 1.5 s and read there.

## Colours with more than three lamps (`color_mix`)
A colour that is picked is made with every lamp the light has: the lamp that can make the largest part goes first, red, green and blue make the rest. White lights
with a warm and a cool lamp follow the picker from cool to warm. Settings, "Color picker uses": *Automatic* leaves lights with red, green, blue and plain white
as they always were (their white is a knob of its own), *All lamps* mixes there too, *Red, green and blue only* is the old way everywhere.
- Not mixed, only by hand: UV, lamps whose name does not tell a colour, and cyan, magenta, yellow (lamps in one light, filters in another).
- The look of each kind of lamp is a usual value, not measured at a light. The stage views use the same values.
- Colour palettes keep every lamp. In the show file the additional ones stand under `palette_lamps`, because an older Pulse refuses a show whose palettes hold
  channels it does not know; it reads past the new part.
- Colour effects and the pixel map still set red, green and blue (the map plain white too): other lamps that are on shine through them.

## Videos on the pixel map (`pixel_video`)
A video is prepared once by a helper program (low priority, a process of its own): 25 pictures a second of 96 x 54 dots in one file under "videos" in the settings
folder, about 23 MB for a minute. Playing reads that file only. macOS reads MOV, MP4 and M4V with its own AVFoundation; Pillow reads GIF, WebP and APNG everywhere;
other kinds, and MOV or MP4 on Windows and Linux, need `ffmpeg` on the computer, and Pulse says so. At most 10 minutes, no sound, it begins again at the end.
- The show keeps where the video is, not the video. On another computer it is prepared again when Pixel mapping is opened, if the original is there.
- An older Pulse leaves out such a look and opens the rest of the show.
- Prepared copies are never deleted by Pulse. Live camera or screen sources are not built.

## Memory (`memory_watch`)
Every 5 s: on macOS the system's own word for how tight memory is, elsewhere what a program could still get. After two looks in a row the header says so, and the
show is saved soon. When it is nearly full, undo steps beyond the last 10 go. Output is never touched. An undo step shares every light that did not change with
the step before it.

## Files
| File | What for |
|---|---|
| `network_route.py`, `network_interfaces.py`, `network_lines.py`, `network_receiver.py` | Where a universe goes, this computer's networks, sending, the window to add a receiver |
| `vector_look.py` | The look of many lights at once |
| `large_stage.py`, `gpu_crowd.py` | The 3D stage for many lights, its part on the graphics card |
| `measure_capacity.py`, `measure_endurance.py` | Capacity; an hour with somebody at the window |
| `packaging/trial_settings.py` | Keeps the trial's settings apart |
