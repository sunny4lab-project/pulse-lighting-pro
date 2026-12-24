# Why frames came late on GitHub's Macs

One frame is due every 40 ms; more than 60 ms counts as late. The limit was never changed. All runs: simulated output.

## Two causes in Pulse, both fixed
1. **The output thread woke late.** macOS delays the timers of ordinary threads when the computer is busy or the program is not
   in front: a 40 ms wait took up to 117 ms. In the real-time class, which audio programs use, it takes 40 to 41 ms.
2. **The output thread woke on time and then waited for Python's lock.** A busy Mac takes the processor from an ordinary thread
   for up to 20 ms at a time. If that thread holds the lock, real time does not help the output thread. Repeated on the owner's
   Mac with 24 busy programs on 10 processors: with nothing else running in Pulse the worst gap is 40.0 ms; with a busy Pulse
   thread 58 to 68 ms. While output runs, the window's thread now keeps level 47 and helpers 31, without the penalty for having
   worked: 40 to 43 ms.

`python diagnose_lock.py 15`, overloaded three times over, 45 s each way:

| Computer | Late before | Worst before | Late after | Worst after |
|---|---|---|---|---|
| GitHub Intel Mac (virtual, 4 processors) | 103 | 553 ms | 1 | 68 ms |
| GitHub Apple-chip Mac (virtual, 3 processors) | 0 | 58.5 ms | 0 | 42.1 ms |
| Owner's Mac mini M4, 45 s each way | 8 | 64.1 ms | 0 | 41.8 ms |

## What is left on the virtual Intel Mac
The blackout timing test passed 62 of 64 times. In both failures Pulse's window thread and its real-time output thread stood
still together. So small real-time programs that share nothing with Pulse ran beside it (`--witness`), 8 x 20 s:

| Late frame | A witness stood still at that moment for |
|---|---|
| 85 ms | 48 ms |
| 62 ms | 21 ms |
| 93 ms | 20 ms |
| 196 ms | 54 ms |
| 70 ms | 55 ms |

Witnesses stood still up to 123 ms. **Conclusion:** the shared computer takes processors away from the whole virtual Mac. No
program inside can prevent that. **What this does not prove:** the two failed test runs had no witnesses, and no real Intel Mac
was tried.

A late frame is not visible by itself: an ENTTEC interface repeats the last frame on its own while the computer is silent.

## Does the higher priority hurt other programs?
A one-off measurement on the M4: 20 programs that also ask for front-window priority, on 10 processors, beside a Pulse thread that never rests (far more
than Pulse really does):

| | Others' total work | Another program's window, typical / 99 % / worst |
|---|---|---|
| No Pulse | 100 % | 7.4 / 10.1 / 11.7 ms |
| Pulse, ordinary priority | 95 % | 7.4 / 11.2 / 13.1 ms |
| Pulse, steady priority | 85 % | 7.4 / 10.1 / 11.7 ms |

One processor at most, because only one thread can hold the lock. Pulse beside presentation software: `REHEARSAL.md`.
