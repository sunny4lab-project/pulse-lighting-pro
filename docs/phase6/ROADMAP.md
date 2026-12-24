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

## Built so far (tested in software only)
| Part | File | What works |
|---|---|---|
| Measuring a stage in a photo | `photo_stage.py` | Four floor corners and two known heights fix the camera. Places on a truss are then measured from the photo. Exact marks: within 1 cm. Marks 3 pixels off: within 0.5 m. Impossible marks are refused |
| Placing fixtures | same | Suggested places with an error margin and the warning that left-to-right order is a guess |
| Scene suggestions | `scene_suggest.py` | Three editable scenes from a sentence, for praise, worship, sermon, prayer, reading, choir and room. Fixed rules, offline. **Not an AI model** |
| Safe preview and accept | `stage_proposals.py` | The rules above |

| Stage Studio window | `stage_studio.py` | Show menu, "Stage Studio (experimental)". Photo (JPG, PNG, and HEIC on a Mac), marks that can be dragged and are remembered, lights drawn over the photo, places clicked in it, three scene cards to play, dim, brighten and add as a cue. Playing works on copies: it never touches the console, even while output is on |

17 tests: `python -m unittest test_stage_studio`.

Still open in 6.1 and 6.2: lens correction, a truss that is not at the back edge, editing colour and effects on the card, and a
try with real photos and real volunteers.

## Steps
| Step | Result | Done when |
|---|---|---|
| 6.1 Studio page (first version built) | Import a photo, mark corners and trusses with the mouse, see fixtures and beams drawn over it | A volunteer marks a stage photo in under 5 minutes; the photo stays on this computer |
| 6.2 Scene suggestions on screen (first version built) | Sentence in, three cards out, edit, preview, accept | Every rule above holds on screen; undo removes an accepted scene |
| 6.3 Finding fixtures in the photo | Bright-spot and shape detection on this computer suggests where heads hang | On 20 photos of real stages: 8 of 10 heads found, wrong ones easy to delete |
| 6.4 Matching fixtures | The existing RDM identify flash, one head at a time, joins each head in the photo to its address | No address is matched by guesswork. Needs a supervised session |
| 6.5 3D stage | Floor, platforms, screen and trusses built from the marks; the photo as backdrop | Agrees with a tape measure within 25 cm at 5 points |
| 6.6 Aim help | Suggested pan and tilt for a target, from place and calibration (`position_presets.aim` exists) | Checked on real heads, one at a time, slowly; saved only on the operator's word |
| 6.7 AI model (optional) | Better scenes and recognition behind the same checks | Decisions 1 to 3 below; the console works fully without it |

Steps 6.1 to 6.3 and 6.5 need no lights. 6.4 and 6.6 need a supervised session.

## Decisions for the owner before 6.7
1. **Photos:** may stage photos leave this computer? People and children may be visible. Suggested: no, unless chosen per photo.
2. **Which service and what cost:** an online model needs an account, a key and pays per use. A model on this computer is free to
   run but larger and less able. Suggested: decide after 6.3 shows how far the free way gets.
3. **During a service:** Suggested: AI features are off while output is on.

## Risks
- One photo cannot give heights; they come from the operator or the show's trusses.
- Wide phone lenses bend straight lines. 6.1 needs a lens correction or a warning.
- The photo does not say which address a head has (6.4).
- The heads at RCN Houston have no calibration stored yet, so 6.6 must start with one.
