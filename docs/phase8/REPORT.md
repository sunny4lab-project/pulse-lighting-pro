# Phase 8: music and automation

Branch `phase8/intelligent-automation`, started 27 December 2026 from `phase7/completion` (`111b158`). **Not for services. Nothing here is connected to a show or to
output yet, nothing was tried with a real sound input, real songs or lights.** All sound in the tests is made by the tests.

## Built
| Part | File | What it does |
|---|---|---|
| Listening | `music_listen.py` | Tempo, place of the beat and of the next one, strength against the last minute, pauses, share of a voice. Tapping sets the count |
| Atmosphere | `atmosphere.py` | A guess: praise, worship, prayer, sermon or transition, with the reason in words. Rules a person can read, not artificial intelligence |
| Rules of the automatic | `auto_lights.py` | Off, Suggest, Automatic; order of service; only ticked scenes; people first; light with the music |

## The promises, each with a test (`test_music_automation.py`)
- Only scenes a person made and ticked are used. A show never opens with the automatic on.
- GO, STOP, a changed value or blackout by hand stops it for 30 s. It never releases blackout.
- At least 20 s (can be set) between two changes, and never into a running fade.
- Following the music only takes light away, at most 60 %, at most 3 times a second: faster flashes can cause seizures.

## Measured (this Mac, simulated)
| What | Result |
|---|---|
| 44 made-up songs, 62 to 168 beats a minute, four styles | Tempo right in 36; half or double in 7; wrong in 1 (168 counted as 56). Beat within 12 ms, usually 1 ms |
| Speech, held chord, noise, silence | No steady beat for at least three quarters of the time |
| Processor | About 2 % of one |
| 34 lights, output on, 30 s | 25.0 frames a second and longest gap 41 ms, listening or not |

**Real songs will be harder** than these: a band slows down, a room echoes. That has to be measured with recordings the owner chooses, before anybody relies on it.

## Design
Figma `95:1340`, "Music and automation · Phase 8 — review", from the parts of the approved Phase 7 frames. **Waiting for the owner's approval; no screen is built before it.**

## Next, after the approval
1. The screen, and keeping its settings with the show.
2. Connecting it: sound input to the listener, proposals to the ordinary GO, following to the light of the chosen groups in both ways Pulse works values out.
3. Ableton Live by MIDI clock and OSC. Ableton Link: to be looked at (licence and size of the library).
4. ProPresenter by its own network interface.
5. Scenes made in the Stage Studio, offered here after they were approved there.
6. A check with real songs, then supervised with lights.

All 110 test files, each by itself: 1,019 tests, 0 failed, 6 skipped. In the full run one test of `test_output_lanes.py` failed once: it looked at the interfaces in the
few milliseconds between the note of a fault and the dark frame that follows. The test waits for the end now; 40 repeats passed.
