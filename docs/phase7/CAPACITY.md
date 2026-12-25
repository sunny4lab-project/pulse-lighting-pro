# Measured capacity, Phase 7

Code `39c6222`, 25 December 2026, M4 Mac mini, 16 GB, macOS 15.7.9, Remote Desktop and OBS present. **Simulated:** the first two lines
are pretended USB interfaces, all others Art-Net and sACN to receivers on this Mac in a process of their own. **This is what was measured, not a
promise:** a real network, real nodes and another computer will differ. No real light was used.

The rig is mixed: 3 of 8 are heads, 2 RGBW washes, 1 PAR without a dimmer, 1 bar of 8 segments, 1 front light. Movement and colour run on
every light that has them. DMX goes out 25 times a second (40 ms); a frame counts as late above 60 ms.

## Every size, 15 seconds each
| Lights | Universes | Channels | Late | Longest gap | New values a second | All lights fading: late / longest gap | Processor, one core = 100 % | Memory |
|---|---|---|---|---|---|---|---|---|
| 8 | 1 | 73 | 0 | 40.3 ms | 22.9 | 0 / 40.3 ms | 18 % | 466 MB |
| 32 | 1 | 292 | 0 | 40.5 ms | 23.5 | 0 / 40.1 ms | 18 % | 463 MB |
| 128 | 3 | 1,168 | 0 | 41.1 ms | 23.5 | 0 / 40.9 ms | 22 % | 468 MB |
| 512 | 10 | 4,672 | 0 | 41.5 ms | 23.4 | 0 / 41.2 ms | 30 % | 473 MB |
| 1,024 | 19 | 9,344 | 0 | 41.2 ms | 24.2 | 0 / 41.1 ms | 31 % | 481 MB |
| 2,048 | 37 | 18,688 | 0 | 42.3 ms | 23.7 | 0 / 41.0 ms | 37 % | 513 MB |
| 4,096 | 74 | 37,376 | 0 | 41.0 ms | 24.5 | 0 / 41.0 ms | 50 % | 558 MB |
| 8,192 | 147 | 74,752 | 0 | 41.3 ms | 22.9 | 0 / 41.0 ms | 80 % | 649 MB |

No network packet was missing at any size.

## While somebody works in the window
Pages, themes, window sizes, saving, cues and effects, one action every 0.4 s, for 15 s.

| Lights | Late | Longest gap | Longest pause of the window | Processor |
|---|---|---|---|---|
| 8 | 0 | 43.2 ms | 199 ms | 30 % |
| 32 | 0 | 41.0 ms | 200 ms | 30 % |
| 128 | 0 | 41.0 ms | 197 ms | 33 % |
| 512 | 0 | 42.1 ms | 195 ms | 39 % |
| 1,024 | 0 | 41.1 ms | 185 ms | 41 % |
| 2,048 | 0 | 41.3 ms | 181 ms | 47 % |
| 4,096 | 0 | 41.3 ms | 171 ms | 58 % |
| 8,192 | 0 | 41.1 ms | 164 ms | 85 % |

## How quickly it answers
| Lights | Output on | Open show | Save show | GO | Select all | Edit all at once | Slowest page to open | Pixel map: dots / time | Whole rig from above |
|---|---|---|---|---|---|---|---|---|---|
| 8 | 11 ms | 61 ms | 1 ms | 1 ms | 3 ms | 1 ms | 306 ms | 14 / 0 ms | 2 ms |
| 32 | 30 ms | 61 ms | 1 ms | 1 ms | 4 ms | 1 ms | 380 ms | 56 / 0 ms | 3 ms |
| 128 | 25 ms | 59 ms | 2 ms | 1 ms | 4 ms | 2 ms | 376 ms | 224 / 0 ms | 3 ms |
| 512 | 50 ms | 66 ms | 4 ms | 1 ms | 9 ms | 6 ms | 370 ms | 896 / 0 ms | 4 ms |
| 1,024 | 88 ms | 73 ms | 5 ms | 2 ms | 14 ms | 10 ms | 412 ms | 1,792 / 1 ms | 5 ms |
| 2,048 | 168 ms | 92 ms | 10 ms | 4 ms | 28 ms | 19 ms | 443 ms | 3,584 / 1 ms | 7 ms |
| 4,096 | 323 ms | 126 ms | 19 ms | 7 ms | 53 ms | 40 ms | 432 ms | 7,168 / 3 ms | 11 ms |
| 8,192 | 736 ms | 192 ms | 37 ms | 14 ms | 111 ms | 83 ms | 276 ms | 14,336 / 47 ms | 20 ms |

The time to open a page does not depend on the number of lights. A show with 8,192 lights **and 40 cues** (51 MB) is saved in 0.3 s (before: 1.5 s) and
read in 0.5 s.

## Longer runs
| Run | Frames | Late / dropped | Longest gap | Memory | Else |
|---|---|---|---|---|---|
| 8,192 lights, 10 minutes | 15,001 | 0 / 0 | 41.7 ms | 643 MB | 2,175,145 packets, 0 missing; 22.3 new values a second |
| 4,096 lights, 10 minutes | 15,000 | 0 / 0 | 41.9 ms | 556 MB | 1,080,000 packets, 0 missing; 24.6 new values a second |
| Church's show, 10 minutes, strict rehearsal | 14,843 | 0 / 0 | 42.7 ms | 298 MB at the end | **PASSED**; 3 of 3 unplugs, 20 blackout checks, 0 failed |
| Mixed show on two lines, 20 minutes, strict rehearsal | 30,089 | 0 / 0 | 45.1 ms | 294 MB at the end | **PASSED**; 7 of 7 unplugs, the other line went on each time, 40 blackout checks, 0 failed |

Memory growth is judged only in runs of an hour or more; none was done for Phase 7 yet.

## Before Phase 7, with the same ruler (Phase 6, `3254b84`, 10 seconds)
| Lights | Late | Longest gap | New values a second | Output on |
|---|---|---|---|---|
| 1,024 | 0 | 55.2 ms | 18.0 | 0.3 s |
| 2,048 | 12 | 63.4 ms | 15.8 | 0.8 s |
| 4,096 | 45 | 81.0 ms | 12.4 | 2.9 s |
| 8,192 | 82 | 125.1 ms | 8.3 | 10.9 s |

Measure again: `python measure_capacity.py`. It stops by itself before a size the computer has no free memory for.

## Where it ends
8,192 lights are the most that was tried, not the most that is possible. At that size one processor core is four fifths busy, and new values come
22 to 23 times a second instead of 25: the next doubling would halve that. The frames themselves would still go out on time.
**That last sentence is an estimate, not a measurement.**
