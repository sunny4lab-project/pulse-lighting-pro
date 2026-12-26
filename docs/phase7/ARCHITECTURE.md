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

## Files
| File | What for |
|---|---|
| `network_route.py`, `network_interfaces.py`, `network_lines.py`, `network_receiver.py` | Where a universe goes, this computer's networks, sending, the window to add a receiver |
| `vector_look.py` | The look of many lights at once |
| `large_stage.py`, `gpu_crowd.py` | The 3D stage for many lights, its part on the graphics card |
| `measure_capacity.py`, `measure_endurance.py` | Capacity; an hour with somebody at the window |
| `packaging/trial_settings.py` | Keeps the trial's settings apart |
