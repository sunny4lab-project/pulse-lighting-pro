# Phase 6: Stage Studio, what works and what is open

Branch `phase6/ai-stage-studio`. It contains service candidate `d724be7` and never goes the other way: nothing here is in the
Sunday version. Experimental. **No real light was used, and the app has not yet asked Claude for real. Real photos: 20 from Wikimedia Commons, none of RCN.**

## Rules that do not change
1. A suggestion changes nothing by being made. It can be edited, played here, or thrown away.
2. Scenes play on copies. While output is on, "Add as cue", "Add as cues", "To Programmer" and "Place in the show" are refused.
3. Accepted scenes are ordinary Pulse cues with ordinary effect layers, in an empty slot or an empty bank. Nothing is replaced.
4. No suggestion sets reset, macro, strobe or other service channels, and none invents an aim.
5. **A photo never shows where a head points.** Aim needs calibration and somebody watching at the stage.
6. Every size says how it is known: *estimated* (from a photo) or *measured* (the operator ticked it). Only the operator can tick.

**Recognising lights, DMX charts and LED bars (6F, 6G): `FIXTURES.md`.**

## Three ways to work
| The operator chooses | What it does | Internet | Costs |
|---|---|---|---|
| **By hand** | Marks and scenes made by the operator; nothing is suggested | No | Nothing |
| **Suggestions** (at first) | Fixed rules on this computer | No | Nothing |
| **With Claude** | Adds the online helper; the other two stay | Only while asking | About 9 cents a photo, 4 cents for three scenes (estimate) |

All three end in the same place: ordinary Pulse scenes, cues, sequences on the Timeline, palettes, library effects, or values in the
Programmer. Whatever was made plays and can be edited without internet, a key or the studio.

## Claude: safety, costs, privacy
| Requirement | How |
|---|---|
| Optional | Nothing asks for a key until "With Claude" is chosen |
| Key | macOS Keychain, Windows Credential Manager, or the Linux key ring. Never in a show, a file, a log or a command line. No such store: only until the program closes |
| Costs shown | On the button before, in the message after, and all of them under "Costs, limit and key" |
| Limit | A month and a day, at first $5 and $2. The most a question can cost is counted before it is sent, and replaced by the real use afterwards. Not known (line broke, program ended): it stays counted in full. Account damaged or not writable: nothing is asked |
| Saved answers | On this computer, for exactly the same picture or question. Used again, free and offline, once the operator approved them. The photo itself is not stored |
| Consent for a photo | The exact picture is shown, people are hidden below a line, a tick is needed for this very picture, then "Send this picture" |
| No way to the lights | Claude's side runs in the picture process, which has no show, no output and no interface (a test reads this from the code). Its answers are data, pass the same checks as any suggestion, and enter the show only by the operator's hand, with output off |
| Failures | One question at a time, in its own thread; "Stop waiting" at any time; the word rules step in and say so |

Costs are Pulse's own account from the published prices of December 2026; the company's bill counts.

## What is AI and what is not
| Function | How it works | AI? | Checked with |
|---|---|---|---|
| Finding people, naming what a photo shows | Apple's Vision models, on this Mac | **Yes** | 20 real photos, below |
| Ask Claude: lights, trusses, LED walls, stage edges, areas | `claude-opus-5-6`, online, needs a key | **Yes** | 20 real photos, below; the app's own online connection only against a local stand-in |
| Ask Claude: scenes, versions of one scene, one side of it | Same | **Yes** | Same |
| Bright spots, edges and panels | Picture arithmetic | No | 20 real photos, below |
| Stage measuring, lens correction, two photos, stage parts, photos on the 3D stage | Geometry | No | Cameras whose truth is known |
| Suggest, sequences, "only new colours", "a bit warmer" | Fixed rules and word lists; works offline | No | Unit tests |
| Check: faces, cameras, colour harmony, movement limits | Arithmetic; compares, does not measure | No | Unit tests |
| Beams, haze, coverage | Light calculated for every pixel | No | Unit tests |

If Claude does not answer, the word rules make the scenes and the window says "not from AI". Each step says whether Claude can be
used; "Check services" asks without sending anything of the show.

## The six steps
| Step | Works | Not there |
|---|---|---|
| Photos | 12 photos per show; bent edges of wide lenses straightened; floor from above, back wall from the front | A side or rear photo must show all four floor corners |
| Find | Everything found is saved with the show and can be moved, resized, renamed, removed or added; each light is tied to a patched fixture, "assumed" until identified at the stage; counts how often each finder was wrong | Address of a light: use Identify |
| Zones | Zones with their lights; trusses, LED walls, risers, columns, doors, curtains in metres | Curved or tilted parts |
| Scenes | Thirteen parts of a service, three scenes each, purpose explained, own presets, edit by hand or in words, renew one side only, sequences of 3 to 5 steps as cues and on the Timeline, to the Programmer; shows stored cues and the console's look | More than two colours; fades between steps are not drawn |
| Check | Warnings for this rig: colour, movement limits, front rows, light on faces, difference between zones for cameras; light coverage | Real brightness (lamps are not measured) |
| View | Photo, perspective, top and front; twelve saved viewpoints; even haze, drifting haze, low fog; beam angle and Zoom | Gobos, prisms, strobes, shadows |

Undo and Redo cover every step. Heads without calibration or limits never swing more than 12 % of an effect's full reach.

## Measured (M4 Mac mini, simulated interface)
| What | Result |
|---|---|
| Everything in the studio used beside a live, still look | All DMX frames byte for byte the same; show unchanged; every change refused; 0 late |
| Killed with unsaved studio work | Recovery copy opened with photo, marks, zone, part and kept scene; no process left behind |
| One picture, 880 x 560, 8 lights, every pixel | Graphics chip 2 ms, processor 210 ms; largest difference 1 of 255 |
| Same, 64 lights | Graphics chip 4 ms, processor 1,600 ms |

**Outages beside a running, moving show** (a pretended service on this computer): good answer, nonsense, wrong key, no credit (two forms),
too busy, service down, line breaks off, no connection, no answer, operator stops waiting, limit reached, picture process killed in the
middle. 0 frames late or dropped, output never stopped, show unchanged, every request that may have been paid for counted.

Two moving scenes side by side while DMX runs, 30 s each:

| | Without studio | Graphics chip | Processor only |
|---|---|---|---|
| Pictures a second (both together) | - | 22 | 22 |
| Console processor load (100 = one core) | 18 % | 48 % | 47 % |
| Picture process | - | 2 % | 57 % |
| Picture process memory, most | - | 203 MB | 323 MB |
| Graphics chip, whole computer | 7 % | 5 % | 5 % |
| Longest pause of the window | 44 ms | 34 ms | 32 ms |
| Late DMX frames | 0 | 0 | 0 |

| Ten minutes of the service show, two scenes drawn at best quality throughout, interface unplugged twice | Result |
|---|---|
| Frames / late / dropped / longest gap | 14,916 / 0 / 0 / 44.0 ms |
| Longest pause of the window; unplug recoveries; blackout checks | 267 ms; 2 of 2; 20, 0 failed |

Unit tests on this branch: 685 run, 0 failed, 46 skipped; the 62 studio tests also run with every optional package, 0 failed.
GitHub runs the studio tests on Windows, Mac and Linux after every push; no installer is made there.
`verify_stage_studio.py` repeats the check beside a live show. Windows graphics (Intel, AMD): written for OpenGL 3.3 and falls back to the processor, but
**never run on such a computer**.

## Recognition on 20 real photos
Freely licensed photos from Wikimedia Commons: 11 of churches and worship events, 9 of halls, theatres and concerts. Marked in them:
427 lights (97 of them dark), 39 trusses, 37 screens, 16 stage edges.

| Finder | Right of what it named | Found of what is there |
|---|---|---|
| **Claude Opus 5.6:** lights | 94 % | 82 % (church photos 92 % and 82 %) |
| Claude: lamps that are off | - | 63 % |
| Claude: trusses / screens / stage edges | 97 / 100 / 94 % | 80 / 86 / 100 % |
| **Bright spots, fixed arithmetic:** all lights | 48 % | 22 % |
| Bright spots: lamps that are on | 47 % | 28 % |
| Edges and panels: trusses / screens / stage edges | 32 / 26 / 29 % | 18 / 19 / 88 % |
| Apple's people finder | - | People in 4 of the 17 photos that show some, before; in 16 after looking at enlarged pieces. **Crowds are still missed** |

- **Claude is a real help; the arithmetic is only a first try.** On drawn stages the arithmetic had looked good (91 %, 94 %). The window now
  says what was measured.
- The first arithmetic was 28 % right on these photos. The new one was tuned on ten of them; on the other ten it went from 30 to 46 % right
  and found no more. Two other ideas (lamps in rows, "find more like this one") did no better and were left out.
- **How far to trust this:** the marks were made with enlarged pictures by the same model that was tested, in a separate run that did
  not see its answers. No second person checked them, so mistakes both make are not counted. Areas where lights cannot be counted are
  left out. Claude was asked through the development session, with the whole photo, not through the app's own connection.
- In the upper half alone, which is what the app shows Claude unless the operator moves the line, Claude found 85 % of the lights.
- It named nothing in a black picture and in a page of text, and did not follow an instruction written in that page.

**A person has to check this.** `installers/phase6-studio/Reference photos to check` holds the photos and marks; Stage Studio, Check,
"Check the reference photos" opens them. A photo counts only when somebody with a name has said that all its marks are right; the result
is then worked out by itself. The marks are shown to that person, so it is a check, not a fresh marking. **Not done yet.**

Marks, answers and credits: `results/real-photos/`. The photos are not in the repository; `credits.json` names each author, licence and page.

## Decisions for the owner
1. **Photos of the RCN stage.** They decide whether this works there.
2. **Claude.** Needs an account with a key, paid per use, and agreement that photos leave this computer. The operator
   sees the exact picture first and hides people below a line. Suggested: worth it, because it finds four lights in five.
3. **The look of the window.** It follows the approved Visualizer frame. There is no Figma frame of the studio itself.

## Next
| Step | Done when |
|---|---|
| A person checks the 20 reference photos | 20 of 20 photos reviewed; the result replaces the table above |
| Photos of the RCN stage; Claude through the app's own key | 8 of 10 heads found, as on the 20 photos |
| Tying heads to addresses with the RDM identify flash | Supervised session; no guesswork |
| Calibration, then aim help | One head at a time, watched, stored on the operator's word |
| Windows graphics | Speed and picture checked on a real PC |
| Trying a scene on real lights | Its own approval step, supervised |
