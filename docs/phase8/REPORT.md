# Phase 8: music and automation

Branch `phase8/intelligent-automation`, started 27 December 2026 from `phase7/completion` (`111b158`). **Not for services. Nothing was tried with a real sound
input, real songs or lights.** All sound in the tests is made by the tests.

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

## The page and its connection (27 December, evening)
Figma `95:1340` was approved by the owner on 27 December 2026 and is built: `music_workspace.py`, under Operate, "Automation". `music_deck.py` connects it.
| | |
|---|---|
| Scenes | Taken with the ordinary GO, with the fade chosen on the page. Permission to play is asked when a mode is chosen and when a proposal is taken |
| Light | One number per frame, multiplied into the brightness of the chosen groups last of all, in both ways Pulse works values out (`test_vector_look.py`: the same bytes) |
| Beat | From the sound input; from another program's MIDI clock when that is the tempo source (Ableton Live can send one); or tapped |
| With the show | Under `music`. The mode is never kept: a show opens with it off. A show that does not use it is written as before; an older Pulse reads past it |
| Different from the drawing | "Every beat / second beat / bar" was added beside On; "Sound level" is a bar without a handle; the icons and colours of the program |

**Found by a test:** a proposal that waited behind an output fault was taken at the moment the fault was acknowledged, also when the music was long gone. Now nothing
waits: what is proposed during a blackout, a fault or a person's 30 s, and what is left when the sound is gone, is dropped.

With 34 lights, following switched on and a made-up song: 25.0 frames a second, longest gap 41.5 ms, 0 late (30 s, simulated). The church show passes its check.

The Mac package gets the sound input part (`sounddevice`) and the words macOS shows when it asks for permission. **Such a package was not made yet**, so opening a real
input on a Mac is untried.

## Next
1. ProPresenter by its own network interface; Ableton Live by OSC; Ableton Link: to be looked at (licence and size of the library).
2. Scenes made in the Stage Studio, offered here after they were approved there.
3. A trial, a check with real songs, then supervised with lights.

All 111 test files, each by itself: 1,031 tests, 0 failed, 6 skipped. In the full run one old test failed because it lists the entries of the menu; "Automation" was
added to it and it passes. All 26 pages fit at 1280 x 720 and 1366 x 768.
