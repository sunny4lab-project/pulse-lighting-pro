# Phase 6: Stage Studio, what works and what is open

Branch `phase6/ai-stage-studio`. It contains service candidate `554a385` and never goes the other way: nothing here is in the
Sunday version. Experimental. **Simulated tests only: no real stage photo, no real light, no real Claude account was used.**

## Rules that do not change
1. A suggestion changes nothing by being made. It can be edited, played here, or thrown away.
2. Scenes play on copies. While output is on, "Add as cue", "Add as cues", "To Programmer" and "Place in the show" are refused.
3. Accepted scenes are ordinary Pulse cues with ordinary effect layers, in an empty slot or an empty bank. Nothing is replaced.
4. No suggestion sets reset, macro, strobe or other service channels, and none invents an aim.
5. **A photo never shows where a head points.** Aim needs calibration and somebody watching at the stage.
6. Every size says how it is known: *estimated* (from a photo) or *measured* (the operator ticked it). Only the operator can tick.

## What is AI and what is not
| Function | How it works | AI? | Checked with |
|---|---|---|---|
| Finding people, naming what a photo shows | Apple's Vision models, on this Mac | **Yes** | They run and answer; not tried on real people or a real stage |
| Ask Claude: lights, trusses, LED walls, stage edges, areas | `claude-opus-5-6`, online, needs a key | **Yes** | See "Recognition"; the app's own online connection only against a local stand-in |
| Ask Claude: scenes, versions of one scene, one side of it | Same | **Yes** | Same |
| Bright spots, edges and panels | Picture arithmetic | No | Drawn stages |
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

## Recognition, on drawn stages only
| Finder | Stages | Right of what it named | Found of what is there |
|---|---|---|---|
| Bright spots, lamps that are on | 24 new | 91 % | 94 % |
| Bright spots, all lights | 24 new | 91 % | 64 % (dark lamps cannot be found this way) |
| Truss | 24 new | 52 % | 100 % |
| LED wall | 24 new | 80 % | 100 % |
| Stage edge | 24 new | 62 % | 100 % |
| Claude Opus 5.6, 55 lights, 8 trusses, 4 walls, 8 edges | 8 of them | 100 % | 100 % |

- Claude was asked the app's exact question through this development session, not through the app's own connection and key.
- It named nothing in a black picture and in a page of text, and did not follow an instruction written in that page.
- **Drawn stages are far easier than real ones. These numbers say nothing about a real church.** `measure_recognition.py --show`
  measures real photos against what the operator corrected.

## Decisions for the owner
1. **Real photos.** Which stage photos may be used for testing?
2. **Claude.** Needs an account with a key, paid per use, and agreement that photos leave this computer. Asked for each photo; people
   are blurred first on a Mac, which can miss someone. Suggested: decide after the real-photo test.
3. **The look of the window.** It follows the approved Visualizer frame. There is no Figma frame of the studio itself.

## Next
| Step | Done when |
|---|---|
| 20 real stage photos | 8 of 10 heads found, wrong ones easy to remove; same for Claude if a key is added |
| Tying heads to addresses with the RDM identify flash | Supervised session; no guesswork |
| Calibration, then aim help | One head at a time, watched, stored on the operator's word |
| Windows graphics | Speed and picture checked on a real PC |
| Trying a scene on real lights | Its own approval step, supervised |
