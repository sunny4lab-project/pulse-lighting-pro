# Long runs: service rehearsal and background load

All **simulated**: a mock ENTTEC interface and network output to this computer only. No light was used. Owner's Mac mini, Apple
M4, macOS 15.7.9, with OBS open. The run plays the real service show without pause: GO, looks, effects, remote, blackout,
saving, resizing the window; every 15 minutes the interface is unplugged and put back.

## Three hours
**On `d724be7`: open.** The table is for the versions before it. The church's show gives the same bytes in both, but only a run on the exact version
counts.

| | `0b2c9ab` (before the timing fix) | **`554a385` (the version before this one)** |
|---|---|---|
| Frames sent | 269,574 | 269,571 |
| Late (over 60 ms) / dropped | 0 / 0 | 0 / 0 |
| Longest gap between frames (40 ms is exact) | 45.3 ms | 42.2 ms |
| Unevenness (jitter) | 2.74 ms | 2.81 ms |
| Processor use, share of one of 10 | 15.2 % | 15.3 % |
| Memory really used, start / highest / end | 183 / 264 / 247 MB | 183 / 268 / 254 MB |
| Window: longest pause | 307 ms | 312 ms |
| Unplugged and put back | 11 times, 11 correct: dark until the operator released blackout | 11 times, 11 correct |
| Blackout checks | 360, 0 failed | 359, 0 failed |
| Errors in the program | 0 | 0 |

While this version was rehearsed, the Mac was also used to write and test other software (short full loads of the processor and
graphics chip). The run was not paused, restarted or repeated.

The "resident" memory in the raw file (up to 1.22 GB) counts pictures of the window that macOS shares; it is a peak, not use.

## Beside presentation software
**ProPresenter itself was not used:** the copy on this Mac is incomplete and cannot start. The stand-in draws a moving 1920 x 1080
background with song text and records it at the same time, in Chrome. It is not ProPresenter; the real one belongs in the
supervised session.

| Load beside Pulse | Minutes | Late / dropped | Longest gap | Pulse's window, longest pause | Video before / with Pulse |
|---|---|---|---|---|---|
| None, for comparison: 0b2c9ab three-hour run | 180 | 0 / 0 | 45.3 ms | 307 ms | |
| One full-HD video, recorded | 8 | 0 / 0 | 40.5 ms | 301 ms | 60.0 / 60.0 pictures a second, worst 16.8 ms |
| Three of them | 6 | 0 / 0 | 40.2 ms | 311 ms | 60.0 / 60.0, worst 16.8 ms |
| Two, and 20 programs using all processors | 6 | 0 / 0 | 40.9 ms | 330 ms | 60.0 / 60.0, worst 16.8 ms |
| The same with the old `0b2c9ab` | 4 | 0 / 0 | 43.1 ms | 368 ms | 60.0 / 60.0, worst 16.8 ms |

**Reading:** the higher priority does not slow Pulse's own window or the video. On this Mac the old version was on time in these
runs too; its fault showed on smaller, more crowded Macs and in the harder test of `TIMING.md`.
