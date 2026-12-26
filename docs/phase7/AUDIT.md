# Phase 7A: what limited Pulse, and what still does

Written on 25 December for the first part. What came after (multicast, the 3D stage, speed) is in `REPORT.md` and `ARCHITECTURE.md`.

Branch `phase7/universal-engine`, started from Phase 6 `3254b84`. The Sunday candidate `d724be7` is not touched and gets nothing
from here. Everything was tested with pretended interfaces and receivers on this computer: **no light, no RDM.**

## Limits that Pulse had set itself
| Where | Was | Now |
|---|---|---|
| Universes: patch, output plan, network packets, USB routes, discovery, RDM, windows (15 places) | 256 | The protocol's own: 32,768 for Art-Net, 63,999 for sACN (`capacity.py`, one place) |
| "Add lights", bulk adding, several dialogs | 128, 256 or 512 lights at a time | Any number |
| Art-Net nodes with port addresses above 256 | Left out of the list | Shown |
| Show file | 64 MB. A larger show **could be saved but not opened again** | 1 GB, only to refuse a wrong file |
| Remembered output set-up | 4 MB: a few hundred lights more, and it was silently not kept | 512 MB |
| Timeline 1,000 steps; imported RDM lights 4,096; drawn dynamic cues 1,024 lights | Fixed | No number |

## Limits that are real
| What | Limit | Why |
|---|---|---|
| One DMX line | 512 channels, about 44 frames a second | DMX512. A light never spans two lines |
| Art-Net / sACN | 32,768 / 63,999 universes | Size of the address field |
| USB interface | One line each for the four supported kinds | The hardware. DMX USB Pro Mk2: port 1 only |
| Open DMX (FTDI) | The computer makes the timing | No processor of its own; several of them were never tried |
| USB on one hub | Not known | Depends on hub and driver: needs real interfaces |
| Whether a light received a frame | Cannot be seen | DMX has no answer |
| Lights on one computer | Measured, `CAPACITY.md` | Processor, memory, network |

## Head-only and dimmer-only assumptions
| Found | Now |
|---|---|
| Colours were a fixed list of ten | Any lamp colour the manual names: `Emitter Warm white`, `Emitter Indigo`. It gets a knob, is dimmed, goes dark, rests at 0 |
| "Dimmer" had to be a channel | Already solved in Phase 5: calculated from the colours. Also for named colours now |
| Kinds of light: four, from channels | The engine asks what a light *can do* (`capabilities.py`). LED bars have their own kind in Fixtures. What a light *is* can be stated in its profile (`kind`); it is never guessed |
| Pictures and words speak of moving heads in some places | Open. No effect on output |

## What did not grow well
| Found at 4,096 lights | Cause | Now |
|---|---|---|
| Late DMX frames from 2,048 lights | Python hands its lock over for every network packet, and the output waited behind the window each time | Packets of a frame go out in one go (`fast_udp.py`) |
| Output needed 2.9 s to start, 10.9 s with 8,192 | Every limit of every channel was checked by building all lines anew: 68,609 times | Checked directly |
| Values renewed 12 times a second | Sorting all lights, reading the whole patch and three copies of every value for every frame | Worked out once and kept; one step from values to bytes. A test compares the bytes with the old way |
| Adding lights one by one compared each with all others | | A batch is checked once, and goes in whole or not at all |
| Copying a light many times searched from the beginning each time | | Goes on where the last copy went |

## One interface that fails
Before, any failed interface stopped the whole output. Now, **with two or more lines**, the others go on. Pulse tries the lost one every
second. It comes back **held dark** until the operator releases it (Hardware: "Release returned lines", or Blackout on and off). Only the
interface that was reviewed comes back, by its serial number. With one line, or when all are gone, everything is as before: output stops in
blackout. `independent_lines: false` in the preferences keeps the old rule for any number of lines.

## Older and newer shows
The file format is still version 1. Shows of every earlier version open unchanged. An older Pulse opens a new show unless it uses
universes above 256, which it refuses. Groups inside groups appear there as ordinary groups with long names; named colours stay at 0.
