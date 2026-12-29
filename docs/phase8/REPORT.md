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

## Other programs (27 December, late evening)
| Program | What it does here | State |
|---|---|---|
| ProPresenter 7 | Pulse reads the running song and its part and may propose the scene linked to that name; a presentation named like a part of the order of service begins that part | Built after the official description. Tried only with a pretended ProPresenter on this Mac |
| Ableton Live | Its tempo and beat by MIDI clock (that input existed); the part of the service by OSC, `/pulse/part/3` or `/pulse/part/next`, for example from Max for Live | Clock and OSC tried with made-up messages, never with Live |
| Ableton Link | Not built. Its library is free only for programs under the GPL; for any other the owner needs a licence from Ableton. The MIDI clock gives tempo and beat without it | A decision for the owner |

**ProPresenter, what is promised and tested** (`test_propresenter.py`): only GET, three addresses, so no slide can be changed; the words of the slides are dropped when they
arrive; only a private address that a person typed, only after Connect; no answer, a slow or a strange one never holds anything up; when the link is gone nothing of it happens later.

**Scenes of the Stage Studio** that were accepted there are ordinary scenes of the show, so they stand in the "+" lists like any other.

## Any music program, any presentation program (Task 31, 27 December, night)
| Asked for | Done | State |
|---|---|---|
| Any DAW | MIDI clock with start, stop, continue and song position: the first clock after start is beat one, a stop ends the pulsing, a jump keeps the bar. Before, the count began wherever Pulse first heard the clock | Made-up messages |
| Any DAW, pedal or presentation program | **Learn a signal**: MIDI note, control or program change, or an OSC address, leads to a scene or to the next part of the service | Made-up messages |
| Presentation programs that can be asked | ProPresenter 7, OpenLP 3, FreeShow, by what they document or publish. Only questions, only a computer in the building | Pretended programs |
| Programs that tell by themselves | `/pulse/slide` song, part | Made-up messages |

- A signal is somebody's own timing: in Automatic it does not wait for the 20 seconds, only for one second after the change before it, so a stream of signals is no strobe.
  Blackout, a fault and a person's 30 seconds hold as for everything else.
- **Not possible this way:** EasyWorship, MediaShout, PowerPoint and Keynote publish nothing Pulse could ask for that I found. They work when they, or Companion, can send MIDI or OSC.
- FreeShow with a password is refused with words; Pulse keeps no password for it.
- Different from the approved drawing: "Ableton Live" and "ProPresenter" are called "Music program" and "Slides" on the page.

## The rest of the list (27 December, late)
| Asked for | Done | Proof |
|---|---|---|
| Setlist-based show generation | Order of service, "From a setlist…": pasted lines become parts with their minutes; scenes of that name are taken, a tempo decides between a worship and a praise scene. Read by rules, changed by the person before it is kept | `test_setlist.py` |
| Color palettes | "More…": the chosen groups change between stored color palettes every 1, 2, 4 or 8 bars, over one beat. Only lamp colours; a pixel look keeps its own | `test_music_page.py`; the same bytes in both ways of working out (`test_vector_look.py`) |
| Movement limits | Nothing of this touches a position. "Running effects keep the tempo" gives an effect the nearest speed that fits the beat; a movement never faster than it was set, brightness never above three times a second because of it. Reviewed ranges hold as for everything | `test_music_automation.py` |
| Sensitivity | 0.25 to 4, and the light up to 0.2 s earlier or later than the beat | `test_music_page.py` |
| Network audio | As any input the computer shows, for example Dante Virtual Soundcard | Not tried |
| Optional cloud AI | Stays where it was, in the Stage Studio; nothing here needs it or uses it | |

`measure_endurance.py --music` listens to made-up songs all the time while an operator is pretended. Two minutes with 1,024 lights: 0 late, 0 dropped, longest window pause 227 ms, beat known 98 % of the
time. That run does not qualify: other programs used 21.8 % of the computer (limit 15 %).

**One hour, 27 December, 22:36 to 23:36, commit `69373fb`, 1,024 lights, `--music`:** 90,247 frames, 0 late, 0 dropped, longest gap 58.1 ms (60 counts as late), 179 blackout checks with 0 failed,
longest window pause 232 ms, memory +1.6 MB on the worst page, lights coloured by the music in 1,590 of 1,795 steps. **It does not qualify:** other programs (screen sharing and OBS, not
stopped) used 21.0 % of the computer, the limit is 15 %. `results/hour-music-1024-busy.json`.

## Late updates in the hour test (28 December)

All simulated: 1,024 lights, `--music`, no DMX. Limits unchanged. None of these hours qualifies.

| Hour | Commit | Result |
|---|---|---|
| 12:39 | `12e4955` | 0 late, but the folder was not clean |
| 13:40 | `12e4955`, clean | FAILED: 1 late (68.5 ms, minute 41) |
| 16:02 | `82b776b`, clean | FAILED: 2 late (70.3 ms at minute 20, 71.5 ms at minute 52); other programs 15.2 % (limit 15) |
| 19:22 | `c0b0693`, clean | NOT QUALIFYING: the program met every limit (0 late, 0 dropped of 90,249; longest gap 49.9 ms; 179 of 179 blackout checks), but other programs used 17.3 % (limit 15) |

Three causes were found. The output needs Python's lock, and each of these kept it away:
1. The fixture library was read in one piece at the first opening of Fixtures: 26-31 ms, now about 2 ms (`82b776b`).
2. Helper programs were started with a copy of the whole program (fork): 18-24 ms, now under 1 ms (`82b776b`).
3. The thread that listens to music had a lower priority than the window. A sampler inside the program, which does not need the lock, saw it twice in 40 minutes
   (gaps of 90.6 and 63.3 ms): the thread held the lock, was ready to run, and got no processor time at all until the frame was late. All threads now have the
   window's level. Against 12 busy programs of a level in between, three runs of 12 s each: 14 late and 111 ms at worst before, 0 late and 40.0 ms after.

The late updates of the two failed hours were not seen from inside, so that cause 3 made them is likely, not proven.

After the third correction (`c0b0693`): the same 40-minute test at four times the pace had 0 late of 60,544 (longest gap 49.6 ms; 2 late before), and all
113 test files passed (1,063 tests, 6 skipped). The hour's memory growth was 20.7 MB (limit 32), against 3.3 MB in the 16:02 hour; the difference was not
looked into. The record is `results/hour-music-1024-c0b0693-busy-mac.json`. Just after the hour the busiest other programs were macOS's own photo analysis
(`mediaanalysisd`) and search index (`mds_stores`). A qualifying hour still needs a quieter Mac.

## Next
1. A trial installer, then a check with real songs and with the church's ProPresenter outside a service.
2. Supervised with lights.
3. From the owner: is Ableton Link wanted?

All 113 test files, each by itself: 1,060 tests, 0 failed, 6 skipped; the church show, all workspaces and the small-screen check pass. All of it simulated.
