# Measured capacity, Phase 7

Measured with `fa0f2fe` on 26 December 2026; the final code `d0c3343` differs only in how a row of buttons wraps and in tests.
M4 Mac mini, 16 GB, macOS 15.7.9, Chrome Remote Desktop running. **Simulated and loopback:** the first two lines are
pretended USB interfaces, all others Art-Net and sACN to receivers on this Mac in a process of their own. **This is what was measured, not a promise:** a
real network, real nodes and another computer will differ. No real light was used.

The rig is mixed: 3 of 8 are heads, 2 RGBW washes, 1 PAR without a dimmer, 1 bar of 8 segments, 1 front light. Movement and colour run on every light that
has them. DMX goes out 25 times a second (40 ms); a frame counts as late above 60 ms.

**With the five new pages (`0ea5619`)** only a short run was made: `results/capacity-0ea5619.json`, and `REPORT.md`. The tables below are older code.

## Every size, 15 seconds each
"Start" are the first two seconds after output is switched on. "3D" is the time for one picture with every light in it, output running.

| Lights | Universes | Late: running / start / fading / 3D | Longest gap | New values a second: effects / fades | Processor, one core = 100 % | Memory | 3D picture |
|---|---|---|---|---|---|---|---|
| 8 | 1 | 0 / 0 / 0 / 0 | 40.5 ms | 25.0 / 25.0 | 16 % | 476 MB | 10 ms |
| 32 | 1 | 0 / 0 / 0 / 0 | 41.1 ms | 25.0 / 25.0 | 17 % | 470 MB | 12 ms |
| 128 | 3 | 0 / 0 / 0 / 0 | 41.2 ms | 25.0 / 25.0 | 21 % | 482 MB | 15 ms |
| 512 | 10 | 0 / 0 / 0 / 0 | 41.0 ms | 25.0 / 25.0 | 22 % | 492 MB | 15 ms |
| 1,024 | 19 | 0 / 0 / 0 / 0 | 40.4 ms | 24.9 / 25.0 | 24 % | 505 MB | 15 ms |
| 2,048 | 37 | 0 / 0 / 0 / 0 | 42.6 ms | 25.0 / 25.0 | 28 % | 528 MB | 13 ms |
| 4,096 | 74 | 0 / 0 / 0 / 0 | 41.1 ms | 25.0 / 25.3 | 32 % | 566 MB | 14 ms |
| 8,192 | 147 | 0 / 0 / 0 / 0 | 42.1 ms | 25.0 / 25.3 | 38 % | 657 MB | 14 ms |
| 16,384 | 293 | 0 / 0 / 0 / 0 | 42.2 ms | 25.0 / 24.0 | 51 % | 804 MB | 16 ms |

Packets missing at the receivers: 0. Above 16,384 there were only runs of some seconds: at 32,768 lights 0 late and 24.5 new values a second, but
fades renewed only 12 times a second. That is not a supported size.

## How quickly it answers
| Lights | Output on | Open show | Save show | Select all | Edit all at once | Slowest page to open | Whole rig from above |
|---|---|---|---|---|---|---|---|
| 8 | 12 ms | 55 ms | 1 ms | 3 ms | 1 ms | 310 ms | 3 ms |
| 32 | 40 ms | 62 ms | 1 ms | 4 ms | 1 ms | 317 ms | 3 ms |
| 128 | 34 ms | 63 ms | 1 ms | 4 ms | 2 ms | 287 ms | 14 ms |
| 512 | 55 ms | 76 ms | 4 ms | 9 ms | 6 ms | 292 ms | 15 ms |
| 1,024 | 87 ms | 70 ms | 5 ms | 15 ms | 10 ms | 291 ms | 15 ms |
| 2,048 | 162 ms | 88 ms | 9 ms | 27 ms | 20 ms | 294 ms | 17 ms |
| 4,096 | 328 ms | 118 ms | 18 ms | 54 ms | 41 ms | 296 ms | 18 ms |
| 8,192 | 710 ms | 190 ms | 37 ms | 107 ms | 81 ms | 301 ms | 28 ms |
| 16,384 | 1354 ms | 408 ms | 73 ms | 222 ms | 167 ms | 318 ms | 121 ms |

## One hour each
Every 2 seconds something is done: open a page, GO, turn the camera, master, select, effect, blackout; a save every 5 minutes. Limits as in `qualification.py`:
0 late, 0 dropped, 0 packets missing, window pause 500 ms, memory growth 32 MB.

| Run | Commit | Frames | Late | Longest gap | Packets, missing | Longest window pause | Memory growth | Processor | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| 1,024 | `91b43dd` | 90,240 | 0 | 54.5 ms | 1,533,213, 0 | 257 ms | -5.8 MB | 33 % | **PASSED** |
| 4,096 | `91b43dd` | 90,243 | 0 | 46.5 ms | 6,493,824, 0 | 245 ms | -24.1 MB | 43 % | **PASSED** |
| 8,192 | `91b43dd` | 90,242 | 0 | 46.5 ms | 13,077,695, 0 | 252 ms | -45.4 MB | 50 % | **PASSED** |
| 16,384, first | `91b43dd` | 90,242 | 0 | 56.7 ms | 26,245,581, 0 | 265 ms | 38.9 MB | 68 % | FAILED |
| 16,384, second | `ec80135` | 90,241 | 1 | 60.4 ms | 26,245,290, 0 | 299 ms | 0.6 MB | 68 % | FAILED |
| 16,384, third | `fa0f2fe` | 90,241 | 0 | 47.4 ms | 26,245,290, 0 | 264 ms | 0.5 MB | 69 % | **PASSED** |
| 8,192, again | `fa0f2fe` | 90,244 | 0 | 45.5 ms | 13,077,985, 0 | 274 ms | 4.3 MB | 50 % | **PASSED** |
| The church's show, strict rehearsal | `91b43dd` | 89,787 | 0 | 43.6 ms | none out of order | 296 ms | 10.6 MB | 15 % | **PASSED**; 5 of 5 unplugs, 120 blackout checks, 0 failed |

**The two runs that failed, and why**
- *First: memory growth 38.9 MB.* Memory follows the page on the screen: about 780 MB while the 3D stage shows, 505 MB on the others, given back each time. The
  test read it once a minute and met other pages in one quarter of the hour than in the other; the mean rose by 3.4 MB. The limit is unchanged. Memory is now
  read every 5 seconds, each page is compared with itself, and the worst page counts. `test_endurance_limits.py` shows that a leak of 36 MB is found, also
  on one page only. The verdict of that run stays FAILED. The
  runs of `91b43dd` that passed were judged by the old, coarse reading (growth −5.8, −24.1 and −45.4 MB is the same effect the other way round); only the
  runs of `ec80135` and `fa0f2fe` have the finer one.
- *Second: 1 late frame, 60.4 ms*, one second after output was switched on. The graphics card was opened just then, which holds Python for about 30 ms. It
  is now opened before the first frame. Six fresh starts before: 44 to 59 ms. Six after, with the 3D stage open: 42 to 47 ms.

## Windows and Linux
GitHub's shared computers, without a graphics card and without a guarantee: this shows that it works there, not what a computer of one's own can do. 10 seconds each.

| Lights | Windows: late / longest gap / new values / processor | Linux: late / longest gap / new values / processor |
|---|---|---|
| 8 | 0 / 41.2 ms / 25.0 / 8 % | 0 / 40.3 ms / 25.0 / 4 % |
| 128 | 0 / 41.3 ms / 25.0 / 8 % | 0 / 41.4 ms / 25.0 / 7 % |
| 1,024 | 0 / 41.4 ms / 25.0 / 12 % | 0 / 40.1 ms / 25.0 / 10 % |
| 4,096 | 0 / 42.9 ms / 25.0 / 20 % | 0 / 41.0 ms / 25.0 / 23 % |
| 8,192 | 0 / 41.9 ms / 25.0 / 32 % | 0 / 41.2 ms / 25.1 / 42 % |
| 16,384 | 0 / 44.6 ms / 25.0 / 66 % | 0 / 50.7 ms / 24.5 / 84 % |

**Three minutes through every page, output on, 128 lights:** Windows and Linux 0 late, output on to the end, every blackout check right. GitHub's Mac (a
virtual one, drawing by software) had 2 late frames, the longest gap 139 ms; the Mac here had one in the eight hours above. The longest pause of the window was 1.5 s
on that Windows computer; the output goes dark at 2 s. **A slow Windows computer has little room there:** try it on the real one before relying on it.
No hour-long run was done on Windows or Linux.

## Before Phase 7, with the same ruler (Phase 6, `3254b84`, 10 seconds, this Mac)
| Lights | Late | Longest gap | New values a second | Output on |
|---|---|---|---|---|
| 1,024 | 0 | 55.2 ms | 18.0 | 0.3 s |
| 2,048 | 12 | 63.4 ms | 15.8 | 0.8 s |
| 4,096 | 45 | 81.0 ms | 12.4 | 2.9 s |
| 8,192 | 82 | 125.1 ms | 8.3 | 10.9 s |

Measure again: `python measure_capacity.py`. It stops by itself before a size the computer has no free memory for.
