# Phase 8, status by part (30 December 2026)

Measured against the owner's Phase 8 brief. Tasks 28 and 31, branch `phase8/intelligent-automation`, published for testing. **Everything here is simulated.** No real sound input,
real song, camera, other program or light was used, and no DMX was sent.

| Part | State | There | Missing |
|---|---|---|---|
| **8A** Listening | Engine mostly built | Tempo, beat, tapping, sensitivity, strength, pauses, voice. **New:** shares of bass, middle and high; speech, music or silence with how sure; build-up and peak; history of 200 lines at most; song files (`song_file.py`); a picture of the last minute and a typed tempo | Real songs |
| **8B** Automation | Engine mostly built | Off (manual), Suggest (assisted), Automatic. Hybrid, protected groups, a chosen scene when the sound is lost, scenes linked to a build-up, a peak, speech, music or silence. Presets for every show (fade, depth, how often), four of Pulse and own ones. **New:** lowest and highest brightness and an own way of following the music for each group; a window for all of this | Real lights and a real service. Drawings of the two windows. An own fade time for each group |
| **8C** Show designer | Engine and page built | Stage Studio: photo, suggestions by rules or by an AI the person allows, preview and approval. A whole show in one go, a song file as a reference, cue times, order of service. Usual orders for eight kinds of show. **New:** another version of one part, undo inside the designer, own orders kept by name | A drawing of the page. Its look on real lights. A whole show by an AI model (single scenes only) |
| **8D** Other programs | Built for macOS, tried without any real program | MIDI, clock, MTC, LTC and OSC in; learned signals; ProPresenter 7, OpenLP, FreeShow; Companion by OSC. Linked keys, MIDI out, MIDI clock out, OSC state, profiles, ports that come back, commands while output is on (see below). **New:** the timeline as MIDI timecode (MTC) out | Any real program or controller. Pulse Studio's side. LTC out. Ableton Link. OSC from another computer. Windows and Linux |
| **8E** Stage tracking | Geometry and rules only | `stage_tracking.py`: a point in a picture to metres on the floor from four or more marks, people as numbers, lost and found again, "somebody is at the pulpit" | Opening a camera, finding people in its picture, the page, the owner's yes to a camera. No light is moved by it, and it cannot |
| **8F** Nocturne look | Begun; approved by the owner on 29 December 2026 | Its colours, keys, typefaces its frame (rail, bar above, bar below) and its Performance and Programming pages as a look of its own in Settings, "Nocturne"; the dialogs "Group levels" and "Record a cue"; **new:** the page "Show control". The other looks stay | 17 of the 20 pages in their new arrangement, 11 dialogs, and the drawings listed below |
| **8G** Speed | Partly | Phase 7 capacity; an hour with music at 1,024 lights met every limit of the program but does not qualify (busy Mac) | The same table with music for 8 to 8,192 lights; 1, 3 and 8 hours; Windows, where hours at `f4f908b` failed |
| **8H** Checks, delivery | Partly | Full suite; the same bytes with the automatic off (`test_switched_off_the_frames_are_the_same_bytes`) | Trial installers, upgrade and rollback, quick start, Codex's check |

## What the new parts promise, each with a test
- **Hybrid** changes only the groups it was given. The person's scene, its place in the stack, its follow time and its effects stay. GO, STOP, blackout and masters by hand
  stop it for 30 s as always; changing one of the person's own lights does not. It never cuts into a running fade, not even for a signal.
- **A protected group** keeps its values, its effects and its speed in every mode, also after Release. If no light is in it any more (renamed?), the automatic stops and says so.
- **A lost sound:** the lights stay as they are, unless a person chose a scene for it. It is taken once, after the chosen time. Closing the input by hand is no loss.
- **Links to a build-up or a peak** propose, or take, only a scene a person made.
- With the automatic off, every setting filled in, the output is byte for byte the same.

Found on the way: Release would have started the effects of a scene on protected lights; corrected before it was ever saved. The first way to find a build-up could not work
(strength is measured against the loudest moment so far, which in a build-up is always now); it now uses loudness in five steps.

**Limits.** These are rules, not artificial intelligence, and they guess. A very soft song may be recognised only when it gets louder. A pixel look belongs to the whole show, so a
scene for a part of the lights never starts or ends one. A show that uses these settings opens in an older Pulse, which reads past them; a link to a build-up or peak makes
an older Phase 8 trial leave out all links of that show.

## The Nocturne design (Figma page `25:199`)
Looked at as pictures and by its list of layers; not compared word for word. 20 workspaces, 13 dialogs and 2 small-screen examples are there. **There is no page for music and automation.** Before that can be built in this look, drawings are needed for:
1. Music and automation: the page itself, with Manual, Assisted, Automatic, Hybrid.
2. Choosing the automatic's own groups and the protected groups; what it says when a protected group is gone.
3. "You have the lights", the 30 seconds, and a proposal that waits for a yes.
4. The sound input: listening, no beat, sound lost, and the scene chosen for that.
5. Links from a build-up or peak to a scene; a song file being read, and its result.
6. Order of service and setlist.
7. Stage tracking: camera off, allowed, person found, person lost, calibration.
8. Warnings for an output fault, reconnected but dark, and low memory.
9. A small-screen example for the automation page.

Since 30 December (night) Hybrid, protected groups, group rules, the lost-sound scene and the links from the music can be chosen in a window of their own, "Groups and safety", made of the cards and keys the
console has. It waits for a drawing like the others.

## Windows findings of Codex on `f4f908b` (messages 355, 367)
| Finding | What is known now |
|---|---|
| Recovery check stopped at `LIVE True True 0` | Passes on the Mac with the same show. When the window is held for 2.6 s here, the same state appears: the 2 s watchdog stops the output, it reconnects, and stays dark on purpose. Likely the cause on Windows, not proven. The check now prints the fault |
| Programmer executor buttons clipped | Not seen on the Mac from 1536 x 900 down to 1280 x 600. The check now says which ones, the window, the screen and the scaling |
| "No operator accounts" cut | Most likely a mistake of the check, not of Pulse. Codex's numbers (message 406): drawn 148 wide, "needed" 159. The check measured with a copy of the typeface, which on Windows was another one; it now measures with the typeface itself. To be repeated on Windows. About 26 of the 51 problems in each of those lists have not been seen here yet |
| Hours with 2 to 10 late updates | Corrections for late updates came after `f4f908b`; none was measured on Windows |

## Checked at `49db2d7`, this Mac, simulated
All 114 test files, each by itself: 1,082 tests, 0 failed, 6 skipped. The workspace check, the crash recovery check (at `7badd08`) and the small-screen check (1280 x 720 and 1366 x 768,
26 pages, 0 problems) pass. Five faults put in on purpose, in a copy, were each caught by the new tests. No endurance or speed run was made with the new parts.

## Nocturne, first step (29 December 2026)
The colours and the five kinds of key of Figma `35:216`. Chosen under Settings, Theme; Midnight stays the look a new installation starts with. **Every page still has its old arrangement.** Two colours are not in the drawing: a dark violet behind a chosen row, and a lighter red for warnings that have to be read. The pictures of the 3D room keep their own colours.

Found on the way: the look "Workbench" was never remembered from one start to the next, because the settings file had a list of looks of its own. Corrected; there is no second list any more.
The small-screen check now stops when the look or text size it was asked for is not the one in use.

**Typefaces (29 December, evening).** IBM Plex Sans and Mono, downloaded with the owner's approval from IBM's releases, unmodified, with their licence (`THIRD_PARTY_NOTICES.md`). Only Nocturne
uses them; every other look keeps Inter. Mono is used for the status bar and the executor values so far. Tried on this Mac only, not on Windows or Linux, and in no installer yet.

**A key that nobody could see.** On the Programmer page the "+" and, on narrower windows, the "−" or "More" of the stage preview had no room and were not shown, in every look, since "3D room" was added
to that row. Now every key of the approved row stays and "3D room" is in a small menu ("…", or "More" on narrower windows). The small-screen check did not notice, because it passed over what is not shown at all; it now reports keys without room and keys squeezed
to their text. With that: Midnight at 1280 x 720, 1366 x 768, 1536 x 960 and 1920 x 1080; Nocturne at 1280 x 720 (100, 150 and 200 % text), 1366 x 768 and 1536 x 960: 26 pages each, 0 problems.
This may be related to the clipped keys Codex saw on Windows, but those were other keys (the executors), so that finding stays open.

## The frame of Nocturne (29 December, night), `nocturne_frame.py`
After Figma `26:199`, `26:432`, `41:460` and, for small windows, `43:449` and `43:635`. It stands only in the look Nocturne; another look brings the older frame back, also while output runs.

**Pulse has things that are not in the drawing. They have a place, and the owner may want them elsewhere:**
| What | Where |
|---|---|
| Automation | Perform, last |
| Lock, Switch operator, Help | Foot of the rail |
| Open, save and the other show commands | A click on the name of the show |
| What the output says | Under the name of the show, where the drawing has the name of the church: a show does not hold one |
| The cue on stage and the next one | Beside Stop |
| GO, Hold, Stop | On every page but Live and Setup. The drawing has them on the four Program pages only; before, they were on all of these |
| Version | The first letters of the source revision; the drawing says 2.0 |
| Very large text on a small screen | "Menu" in the bar above in place of the rail |

A click beside the thumb of the master moves it 5 %, never all the way: a slip of the hand must not make the stage jump.

**Two mistakes found by the layout check, `verify_layout_settles.py`.** "Source priority" (this morning's correction, `7df8f19`) could make Network Routing change its widths for ever, which freezes the
program; it now goes by the text size. And the one-piece rows kept their height when the text size was changed, in every look, until the next start. The check has `--theme`; before, windows were only resized in Midnight.

Checked, simulated: 26 pages at 1280 x 720, 1366 x 768, 1536 x 960 and 1920 x 1080, and with 150, 175 and 200 % text, 0 problems; the layout check in Nocturne (all sizes) and its text-size and look changes from Midnight;
changing the look while a pretended interface gets DMX: no interruption; blackout and output from the new bar. Not tried on Windows or Linux.

## Performance and Programming of Nocturne (29 December, late)
`nocturne_live.py` after Figma `26:199` and `43:449`, with the group levels of `45:477`; `nocturne_programming.py` after `26:432` and `43:635`; `stage_plot.py`, the flat map both use.
Performance gives every order to the Performance Deck of the other looks, so cues, looks and the keyboard are the same. Programming sends values through the ordinary programmer: permission,
movement limits, one undo step for each move of a slider.

**Different from the drawing, on purpose**
| Drawing | Here | Why |
|---|---|---|
| The stage fills the map | It keeps the shape of the real stage; the grid is a true metre | A stretched stage would show false distances |
| "Drums", "Pulpit", "Keys" | Only stage targets that were set in the show | Nothing on the map is invented |
| | "not placed yet, shown in order" where lights have no place. The Sunday show has none | The same |
| | Front and 3D beside Plot; Presets, tempo and Release beside the quick looks; "More looks" | The deck has them |
| 3 upcoming cues | The whole stack: scroll up for earlier cues, click to jump | The deck can jump to any cue |
| Six values | "More" where the lights can do more | A light must not lose a function |
| | "Detailed view": the Programmer of the other looks, with tiles, aiming pad, knobs and executors, and "Simple view" back | Nothing is gone |
| Dialogs "Record cue" and others | Not built yet: Record cue stores into the first free place of the bank, as "Store cue" did | Next |

With no light chosen, a change goes to all lights, as before; the page now says so.

**Found on the way.** On the Stage Design page the words "Upstage" and "Audience" stood the wrong way round: depth is counted from the audience in every show, in 3D and for the aiming, so a light placed
"upstage" there was at the audience's edge everywhere else. The words are corrected and no show is changed; whoever has placed lights by those words should look at them once in 3D.

**Measured** (this Mac, a pretended interface, 20 s for each page, not a qualifying run): 0 late in every case.
| Lights | Page | Before: longest gap, processor | Nocturne |
|---|---|---|---|
| 34 | Performance | 40.8 ms, 36 % | 40.1 ms, 33 % |
| 34 | Programming | 40.9 ms, 58 % | 40.2 ms, 34 % |
| 1,024 | Performance | 40.6 ms, 40 % | 43.9 ms, 32 % |
| 1,024 | Programming | 41.2 ms, 65 % | 44.8 ms, 32 % |

The map draws up to 1,024 lights, over 64 as dots and in parts; for more the 3D view is taken.

## A joystick aims the chosen lights (29 December, night; asked for by the owner)
`joystick.py`, `gamepad.py`, `joystick_window.py`; Connect, card "Joystick". Off until it is switched on.
- **The stick says how fast, not where to.** Let go and the lights stay, although the stick springs back. Each light moves from its own place, in 65,536 steps. Slow, Normal, Fast: the whole range in
  24, 12 or 6 seconds at a full push; half a push is a fifth of that; the left shoulder key of a game controller makes a quarter of it.
- **Only lights that were chosen**, at most 256. Without a choice nothing moves. It never touches a cue, brightness, blackout or output.
- Permission to play, the movement limits of the show, one undo step for each push. It stands still when the stick is unplugged, when the console is locked, and when a MIDI stick was silent for 10 s.
- **Sticks:** the left stick of a game controller (macOS: Apple's GameController; Windows: XInput; Linux: `/dev/input/js*`; nothing to install) and any MIDI stick that sends pitch bend or
  control changes, learned by pushing it in the four directions. On a Mac a game controller works only while Pulse is the window in front.
- **Ordinary USB joysticks** (`usb_joystick.py`): flight sticks and the desk joysticks of camera operators, read with IOKit on macOS, winmm on Windows, `/dev/input/js*` on Linux; never a
  keyboard or a mouse. A person pushes it in the four directions once. It is known by its name: another one does nothing until it was taught. On Windows the name is only a number, so there two
  different sticks in the same place cannot be told apart.
- **Zoom:** "Learn zoom" takes a twist or a knob that springs back, of a USB or a MIDI stick. A throttle or a dial that stays where it is left is refused: it would move the lights for ever.
- "Right" is a higher pan value. For heads that hang the other way round there is "Swap left and right"; a choice with both kinds moves them against each other.

**No real stick was used yet**: made-up ones in 21 tests, and the questions to macOS's own game controller and HID parts, which answered that none is there. That a real USB stick can be opened and read on
macOS is therefore written after Apple's description and not proven. At 200 % text on a screen of 720 pixels the window is higher than the screen. Windows and Linux were tried with made-up data on this Mac.
With output to a pretended interface, 20 s: 17 heads of 34 lights moving, longest gap 40.1 ms; 256 of 1,024, 42.5 ms; 0 late. There is no drawing for the window.

## Staying signed in (29 December, night; asked for by the owner)
The sign-in was remembered only after a setting under Settings, Workstation & sign-in, was found and switched on; it never was, so Pulse asked for the password after every start and after 15 idle minutes.
- The sign-in window and the form for the first account have the box **Keep me signed in on this computer**. It is off until somebody ticks it. An Administrator ticking it switches it on for the
  computer: no idle lock, and signed in again after a restart. Others can use it from then on; before that the window tells them who can switch it on. Unticked on such a computer: only this time.
- The 30 days now count from the last use, not from the password.
- A wrong password no longer signs out the person who is signed in.
- "Lock console", "Switch operator" and "Forget this workstation" still end it. Accounts and workstation settings still ask an Administrator for the password. No password is stored, only a random token
  in the Keychain (macOS), protected by Windows, or in a file of this user only (Linux). Blackout and Output off never need a sign-in.

Tried on this Mac with a throwaway account: sign in, restart, restore, lock. Windows and Linux only with made-up data. There is no drawing for the sign-in window.

## The show designer (30 December 2026)
`show_designer.py` (rules), `light_roles.py` (what a group is for), `studio_show_steps.py` (page), `verify_show_designer.py` (check with a real show file). Stage Studio, Scenes, "Design a whole show…".
**Fixed rules, not AI, and the page says so.** The same words always give the same show.
- **The parts:** a usual order for each of four kinds of show, or own lines with minutes, a tempo and wishes after a comma. A name without a known part is taken as a song, and the card says that it is a guess.
  Words that are not understood are named, not passed over.
- **Lights:** a group lights people, makes colour and movement, or is left alone. The person chooses; without a choice a group protected from the automatic is left alone, and a group that cannot move counts as
  light on people when its own name says so ("Key lights"). That guess is shown. Lights left alone are not in the new cues at all, so they stay as they are when one plays.
- **Lights without red, green and blue** are held at 35 % of the brightness in scenes of strong colour, and named.
- **Aim** is never made up: a stored position with Pulpit, Choir or Altar in its name is used, otherwise the heads keep the aim of the Programmer, and the page says so.
- **A song file** is read in a process of its own on this computer; the scenes of that part then change where it grows and peaks. They fit when GO is pressed as the song begins.
- **Into the show:** ordinary cues in empty banks, all or nothing, one undo step, only with output off. Every part waits for GO. The order of service is set only when the show has none; Undo takes it away too.

Found with the owner's second show: a light with a **lime** lamp made Stage Studio refuse every suggestion, since the colour mixing of Phase 7. Corrected; the picture shows such lamps too.

**Limits.** Simulated only, no light was seen. Channels that are not colour, brightness or aim (shutter, zoom, colour wheel, cyan/magenta/yellow) are recorded as they stand in the Programmer; a closed shutter stays closed. How a
strobe, wheel or filter channel should stand is not guessed. An older Pulse opens the show and its cues; single scenes kept in the studio from a designed show are left out there.
There is no drawing for this page; it uses the cards and keys the studio has.

## Aiming and colours by hand (30 December 2026, asked for by the owner)
`live_hand.py` (what a drag does to the lights), `aim_colour.py` (the two pads, their cards and the window), `stage_teach.py` (the corners of the stage). On the Programmer under Position and Color, on
Fixtures, on Nocturne's Programming page, and large in a window: "Aim & colour" at the top of the Programmer.

**What was wrong.** The aim pad moved the lights only when the finger let go, and sent every chosen head to one direction, so a fan collapsed. Nocturne had only sliders for pan, tilt, red, green and blue.
And a colour left the separate white lamp as it was: with the white on, as in both of the owner's shows, blue came out pale.
- **Aim:** the lights move while the finger moves; one drag is one step to undo. *Together*: each from its own place. *All the same*: one direction, as before. One light alone goes where the finger is. *Fine*, and the arrow keys.
- **On stage:** the pad is the floor of the stage and the light goes where the finger is; in Nocturne the large stage picture does the same. For that a hanging head is shown three or four corners of the stage once. From these the
  program works out where it hangs, how high and how it is turned; it says how many metres it is off, and refuses corners that do not fit. Made-up heads aimed up to 15 cm beside the corners then hit other spots within 0.15 m in
  99 of 100 cases, 0.66 m at worst. Heads that stand on the floor or hang tilted cannot be taught. Kept with the show; an older Pulse reads past it.
- **Colour:** one field, across the colour, down from white to strong, whites from warm to cool below, twelve named colours, the last eight chosen. The lights change while the finger moves. With "Color picker uses: Automatic"
  the pickers of these pages now use the white lamp as well; "Red, green and blue only" still leaves it alone. Lights that cannot make a colour are named.
- **More:** save an aim under a name, faces instead of floor, swap left and right or up and down (the same setting as for a joystick).

**A change for people who know the old pad:** with several lights chosen a tap no longer sends all of them to one direction; that is now the key "All the same".
Simulated only: no real head was taught or moved. 20 s of dragging with output to a pretended interface: 34, 256 and 1,024 lights, 0 late, longest gap 45.0 ms. There is no drawing for these pads.

**The clipped FLASH keys, Codex's finding on Windows, now seen on the Mac too:** at 1440 x 900 the word was cut to "FLAS". The key had room only if the margin of its style was counted. Corrected, and the small-screen
check looks for such keys; it reports them on the version before. Whether that settles it on Windows has to be seen there. Nocturne at 150 % text on 1536 x 960 still had cut texts; corrected on 30 December, night (below).

## Trial 10 (30 December 2026)
macOS, Apple chip, from `21868d2`: 119 test files, 1,171 tests, 0 failed, 6 skipped. The finished app started, drew light, read a song file in its own helper process, and both of the owner's shows opened, were designed for and
aimed on copies; the check of the church show passed. All simulated. Its settings and its sign-in, in the Keychain too, are apart from the installed console's. A first build, from `4e620de`, lacked the joystick window, was never installed and is deleted; a test now finds modules the build tool cannot see. No installer for Windows, Ubuntu or Intel Macs was made.

## Keys, signals out and profiles (30 December 2026, Task 31)
`key_triggers.py`, `signal_output.py`, `sync_desk.py`, `sync_window.py`; Connect, card "Keys and signals out", or the key on Integrations. What was tried and how: `COMPATIBILITY.md`.
- **Linked keys:** F2 to F10, the number block and the letters Pulse does not use, each also with Shift, for any action a MIDI or OSC link can have. New actions: GO, Previous, Hold, Stop, Release, Tap tempo, a quick
  look, a part of the service. Nothing happens while somebody types or another window is in front; a key held down is one press. Pulse's own keys cannot be taken.
- **MIDI out:** which cue started (the same messages Pulse understands), own messages for chosen cues, and Pulse's tempo as MIDI clock. Written by a thread of its own.
- **OSC state** to this computer: cue, master, blackout.
- **Profiles:** links, ports, tempo and signals under a name; to a file and from a file, old mapping files too. Taking one opens nothing. Permissions are never in it.
- **Recovery:** a port that was pulled out is opened again when it is back; an echo starts no circle; a GO that waited more than a second is left out, a blackout never.

**Faults found and corrected**
1. **The control mappings were forgotten at every end of Pulse**, unless somebody had exported them. They are kept now.
2. **While real output was on, everything from outside but blackout was thrown away without a word:** GO from Companion, a MIDI pad, OSC. The lock was meant for safety and stays, but it is told and counted now,
   and a person who may switch the output on can lift it for the session. Then GO, cues, faders, master and tempo work; single lights, the automatic, ending a blackout and switching output on never do.
   Events of ATEM, WING and Pulse Studio (`/pulse/pulse-studio/...`) start a cue only when a person linked the address with "Learn". `32e7a99` also let links of old shows do it. That was wrong and is undone:
   this was removed on purpose on 5 December, and no page shows such links, so a forgotten one could have started a cue. Found by `verify_workspaces.py`, which had not been run on `32e7a99`.
3. **Looking for MIDI ports could end Pulse at once on macOS**, by chance and only at that moment; every earlier version makes the same call. Found by the loopback check, explained by the crash report, details in
   `COMPATIBILITY.md`. One thread without windows asks the MIDI system now (`midi_system.py`). The versions already delivered are unchanged: look for ports before a service, not in it.
4. In today's new work, before anybody had it: a damaged profile file could stop Pulse from opening, and "stop" was not always sent when the MIDI port was closed.

**Checked:** all 123 test files, 1,215 tests, 0 failed, 6 skipped; the layout check; the small-screen check in Midnight and Nocturne (1280 x 720 and 1366 x 768, 26 pages each, 0 problems); the integration check, 16 of 16;
MIDI loopback on macOS. The window was looked at in Midnight, Nocturne (100 and 150 %) and High Contrast (200 %): nothing cut. In High Contrast at 200 % its tick boxes stay small. No real controller, program or light.

**Tests that hung.** Codex's run of 30 December stood still in `test_show_designer`, and a run of ours in a test not named. Tk's `update()` returns only when nothing is due, and with a clock that is due again at once it
never does. Some tests now use `tk_pump.py`, which always comes back; others still call `update()`. Both runs had many test files in one process, which `run_tests.py` avoids for this reason; whether that was the cause is not
proven. Since then no test hung in one targeted and one full run.

There is no drawing for this window.

## Groups with rules of their own, and more (30 December 2026, night)
**Rules for a group** (`auto_lights.rules_of`, `scene_part.limited`, `music_deck`; window `automation_windows.GroupsWindow`):
- **Lowest and highest brightness** hold in scenes the automatic takes, or that a person takes from its proposal. They are written into the light values at that moment, so a fader, a value or a GO by hand is never
  held back and nothing jumps when a person takes over. A light that is off in the scene stays off. The recorded scene is not changed.
- **Following the music:** a group may have its own shape, how often and how much. Its lowest brightness holds here too, but never makes a light brighter than its scene.
- A group inside another may have its own rule; the nearest one counts. A protected group is reached by no rule. A rule for a group that is not in the show now is kept for it.
- With the automatic off, the frames are the same bytes as without Phase 8, with rules filled in too. Both ways the engine makes frames give the same bytes (20 random mixes).
- **Limits:** a cue that follows by its own follow time after an automatic scene is the person's running show and has no limits. Effects can only darken a limited light, as before.
- The key "Hybrid" appears on the page when a group is Pulse's own; without one the page is as drawn.

**What Pulse hears:** strength of the last minute, bass, middle, high, how sure it is, its last moments, and a tempo typed by hand, which is then looked for in the sound. "Let Pulse listen" judges anew.

**Show designer:** "Another version" of one part (three, always the same: these are rules), "Undo this change" (20 steps), own orders by name on this computer. **Two keys never worked** since the page was
made: "Remove" ended in an error and the list of kinds changed nothing, because the photo steps of the studio have functions of the same names. Corrected; a test now refuses such pairs. Trial 10 has this fault.

**MIDI timecode out** (24, 25 or 30 frames): where the timeline stands, while it plays by its own clock. It says anew where it is after a jump or a held-up computer, and stops with Hold and Stop. Never while Pulse
follows timecode. Pulse's own receiver reads any timecode 1.75 frames late, since it does not add the time the eight messages take; for the timeline only differences count.

**Nocturne:** "Record a cue" after Figma `42:552`. Different from the drawing: "Stack" is a bank and the number a place from 1 to 10, as cues are kept in a show; the key says "Replace cue" when there is one.
At 150 % text on 1536 x 960 nothing is cut any more, in Nocturne and in Midnight (keys take shorter words; no text is made smaller).


**Checked:** `CHECKPOINT_2026-12-30.md`.

## Show control of Nocturne (31 December 2026)
`nocturne_cues.py` after Figma `36:490`: the cues of a stack with times, effects and state; name and times of the chosen cue; playback. It uses the console's own commands (permission, undo, blackout, GO).
| Drawing | Here | Why |
|---|---|---|
| "Import" | Not there | Pulse cannot take cues from another file. Nothing pretends to |
| | "Detailed view" and "Simple view" back | The page of the other looks has the output check, the fault notice, universes and overrides |
| "Update cue" | Stores name and times, never the light, and says so | On the Programming page the same words store the light. To store new light in a cue: Programming, or the detailed view |
| "Run after previous cue" | Is the follow time of the cue before, 0 s after its fade | That is how cues follow each other in a show. Not for the first cue of a stack, nor in the timeline, which has times of its own |
| "New stack" | Records its first cue; what GO plays does not change by it | A stack exists when it holds a cue |
| Lavender wash, Pulpit … | The names of the cue's effects and pixel look, or "—" | A look has no other name in a show |

A click chooses, a double click plays. What was typed and not stored stays with its cue while another is looked at. "Remove" takes a cue out of the show, in the timeline only out of the sequence; Undo brings it back.
A follow time that is taken away while it runs down does not fire any more. On very small windows the page scrolls, and GO, Hold and Stop are in the bar below instead: there is always one of each in sight.

**Checked** at `f57e3f1`, this Mac, simulated: 124 test files, 1,242 tests, 0 failed, 6 skipped; a copy of the church show; workspaces; integrations 16 of 16; the layout check in Nocturne. Small screens in Nocturne, 26 pages
each, 0 problems: 100 % at 1280 x 720, 1366 x 768 and 1536 x 960, 150 % at 1536 x 960 and 1920 x 1080, 200 % at 1280 x 720. Not on Windows or Linux, and with no real light.

## Stage tracking, first part (30 December 2026)
`stage_tracking.py` has no camera, no recognition and no way to a light: a test holds that it imports nothing of Pulse. With marks set 6 picture points beside their place (1,920 wide, made-up camera), half of the places
are within 0.15 m and 95 of 100 within 0.5 m. With exactly four marks the fit cannot be checked, and it says so. Two people who came within 0.9 m of each other may have swapped numbers; it says that too.

## Drawings needed, beside the list above
10. Keys, signals out and profiles. 11. The show designer. 12. Aim and colour. 13. The sign-in window with "Keep me signed in". 14. Joystick. 15. Automation presets. 16. Groups and safety. 17. What Pulse hears.
