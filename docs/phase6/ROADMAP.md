# Phase 6: Pulse AI Stage Studio, roadmap

Branch `phase6/ai-stage-studio`, started from the frozen service candidate `0b2c9ab`. Nothing here goes into the candidate.

## Rules that do not change
1. A suggestion changes nothing by being made. The operator can edit it, preview it or throw it away.
2. Previews run in the visualizer, only while output is off. Trying a suggestion on real lights is a separate, later step with
   its own approval.
3. An accepted scene becomes an ordinary cue in an empty slot. Existing cues, addresses and calibration are never replaced.
4. No suggestion sets reset, macro, strobe or other service channels, and none invents an aim.
5. Speed limits for every suggested effect: movement 0.5, colour and intensity 1 cycle a second.
6. All of this is checked in one place (`stage_proposals.py`), for rules and for any AI model alike.

## What is AI and what is not
| Capability | How it works | AI? | Checked with |
|---|---|---|---|
| Measuring the stage from marks; a light seen in two photos | Geometry | No | Cameras whose truth is known |
| Bright spots (lights that are on) | Fixed picture arithmetic | No | Drawn photos only: 8 of 8 lamps |
| Matching a model name to the fixture library | Likeness of words | No | Unit tests |
| Ten parts of a service, "Suggest" | Fixed rules and word lists | No | Unit tests, the owner's four example requests |
| Beams, pools, haze, 2D and 3D | Light calculated for every pixel | No | Unit tests: place, size, mixing, haze |
| Find people | Apple's Vision model, on this Mac | **Yes** | It runs and answers; **not tried on a photo with real people** |
| Ask Claude: lights, trusses, stage edges, areas, with confidence | `claude-opus-5-6`, online | **Yes** | The connection, against a local stand-in; **never against the real model or a real photo**, because there is no key |
| Ask Claude: scenes | Same model | **Yes** | Same |

Percentages beside a bright spot are a score. Percentages from Claude are the model's own estimate. Neither is a measured
probability; that needs photos of real stages.

## Built (tested in software only)
| Step | What works | Still open |
|---|---|---|
| 6A photos | Up to 12 photos per show: front, sides, rear, elevated. Four floor corners and two known heights fix each camera. Stage size, marks, zones and beam angles are saved in the show; older versions open it and ignore them (an older version that saves it again drops them). Places are corrected by hand, all or nothing, with undo | Lens correction for wide phone lenses; a rear photo must still show all four floor corners; the photo file itself is not copied into the show |
| 6B recognition | Found items with confidence, changed or removed by hand, matched to the library. Zones: pulpit, choir, musicians, altar, worship leader and more, with the lights that reach them | Accuracy on real stages is unknown |
| 6C scenes | Ten parts of a service, three scenes each. Brightness, two colours, movement, colour change, breathing, fade, symmetry, grouping | More than two colours; own templates |
| 6D assistant | "Keep the pastor illuminated while dimming the rest" and the like, by rules or by Claude. Both fill in the same recipe and pass the same checks | Follow-up requests ("a bit warmer") |
| 6E rendering | Photo or 3D stage, six viewpoints, turning and zooming, beam angle and zoom per light, haze, room light, two scenes side by side, three qualities | Gobos, prisms and shutters are not drawn; real brightness of lamps is not known; people and furniture do not cast shadows |

Isolation: pictures and AI run in another process at low priority (`studio_worker.py`). It gets positions and colours, never
the show, the output or the hardware. Scenes play on copies. "Add as cue" fills an empty cue and refuses while output is on.

Tests: `python -m unittest test_stage_studio` (39; 19 of them need numpy, Pillow and anthropic). Speed on an M4 Mac mini, 880 x
560, eight lights, Balanced: about 55 ms a picture; Fast 15 ms; Best 235 ms.

## Next steps
| Step | Done when |
|---|---|
| Real photos: 20 of real stages, with the owner's yes | 8 of 10 heads found, wrong ones easy to delete; the same measured for Claude if the owner adds a key |
| Matching heads to addresses with the RDM identify flash | No address is matched by guesswork. Needs a supervised session |
| Aim help | Checked on real heads, one at a time; saved only on the operator's word |
| Trying a scene on the real lights | Its own approval step, supervised |

## Decisions for the owner before Claude is used
1. **Photos:** may stage photos leave this computer? People and children may be visible. Built: asked for every photo, answer
   "no" by default, people blurred first on a Mac.
2. **Which service and what cost:** an online model needs an account, a key and pays per use. A model on this computer is free to
   run but larger and less able. Built: optional, off without a key. Suggested: decide after the real-photo test.
3. **During a service:** Suggested: AI features are off while output is on.

## Risks
- One photo cannot give heights; they come from the operator or the show's trusses.
- Wide phone lenses bend straight lines. 6.1 needs a lens correction or a warning.
- The photo does not say which address a head has (6.4).
- The heads at RCN Houston have no calibration stored yet, so 6.6 must start with one.
