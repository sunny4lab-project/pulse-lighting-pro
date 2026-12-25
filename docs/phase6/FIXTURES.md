# Phase 6F and 6G: recognising lights, reading DMX charts, LED bars

Experimental, on `phase6/ai-stage-studio`. **Not in the Sunday version.** Everything here is simulated: no light was used, no RDM was sent, Claude
was not asked. Open it with **Show menu › Add a fixture (experimental)** and **LED bar segments (experimental)**.

## Seven steps from an unknown light to a working one
| Step | What it does |
|---|---|
| 1 Which light? | Type what is printed on it, open a photo of its label, a fixture file (Lightkey, GDTF, Open Fixture Library, QLC+, Pulse), or use what an earlier RDM check found. RDM itself stays in its own window, which asks first |
| 2 A profile that fits | Searches 5,164 profiles and says how sure it is, and why |
| 3 Its DMX chart | Reads a PDF manual, a photo or screenshot (Mac only), or pasted text, on this computer. Several modes: the operator chooses the one set in the light's menu. Asking Claude is optional and shows its price first |
| 4 Check the channels | Every channel with the chart's words, what Pulse uses it for, how sure that is and why. Each can be corrected or protected. "From channel 4: 8 segments of RGB" fills in a bar |
| 5 Save | A profile already in use is never overwritten: a changed one becomes a new version beside it. Can be saved as a file |
| 6 Add to the show | First free address filled in; lights that would share a channel are refused by name |
| 7 Try the real light | One function at a time, only when a key is pressed, through the Programmer. The operator says what the light did |

## How sure is it?
| Word | Meaning |
|---|---|
| **Confirmed** | The light itself reported this identity and mode, and it is a profile the operator already uses. A label, a photo or an AI model can never reach this |
| **Strong** | Maker and model fit. Several modes: the number of channels decides |
| **Possible** | Part of the name fits, or a sister model. Never used without a person choosing it |
| **Seen working** (a channel) | A named person saw it on the real light, with Output on. An answer given while nothing was sent does not count |
| **From the chart** (a channel) | The chart's words name it |
| **Not known** (a channel) | Never driven, never tried |

**Never driven:** reset, lamp and other service channels, a channel with a service command hidden in one of its value ranges, macros, and every channel
nobody knows. There is no automatic sweep. The guided check moves a head 13 steps of 255 to each side of the middle, no more, and flashes only at a value the chart itself describes.

**What an AI model reads is only a draft.** It passes the same checks as any chart: contradictions, service words, two channels with one function, a fine
channel without its coarse one, impossible numbers. What the Mac cannot read in the same picture is not believed.

## Measured on the bundled library (`measure_fixture_recognition.py`)
Real profiles, made-up labels: an upper limit, not a promise for photos of worn labels.

| Question | Result |
|---|---|
| Label with maker, model and number of channels, 400 lights | the right profile first: 378; in the list: 15; not found or others only: 7 |
| The model is **not** in the library, 200 lights | "possible" 116, "unknown" 78, "strong" 6. All six were the same light spelled another way |
| 33,284 channel names their authors left without a function | the reader names 4,460, nearly all plainly ("Strobe", "Gobo Wheel", "Pan/Tilt Speed"); the rest stays "not known". No service channel among them |

The first version of the reader was too sure ("Dimmer curve" was the dimmer, "Red fine" was red). This measurement found it.
**Not measured:** photos of real labels and charts, and Claude's reading of them. None were available without asking the owner.

## LED bars
| Bar | How Pulse treats it |
|---|---|
| Segments controlled one by one (RGB, RGBW, RGBA, or white) | Each segment is a small light. Whole-bar colour and segment colours mix: the brighter wins |
| One colour for the whole bar | An ordinary colour light |
| No dimmer channel | Pulse dims the colours. That dimmer is calculated and never sent |
| Segments that are not a complete, regular set | Named, never driven |

- **Still pictures:** one colour for each segment, gradients, from the middle outwards, one picture through all bars.
- **Moving:** every colour and intensity effect can run *through the segments*: gradient, rainbow, colour wave, colour and intensity chase, alternating,
  pulse, random; forward, reverse, to and fro; mirrored; odd and even. Heads, bars and PARs in one effect form one line.
- **Stage Studio** draws up to 12 beams for each bar and its suggested colour motion runs through the segments. A bar's length is not in a profile: type it in (View, "Length of the LED bars"); until then it is drawn one metre long.

## One hour with a mixed rig (simulated)
24 made-up lights on two lines: 8 moving heads, 4 bars of 8 segments, RGBA and RGBW PARs, front lights (`mixed_demo.py`). Commit `f23c046`; later commits
changed knobs for amber and UV, chart reading and documents, not the output. Strict verdict **PASSED**.

| Frames | Late / dropped | Longest gap | Unplugged | Blackout checks | Memory growth | Longest window pause |
|---|---|---|---|---|---|---|
| 89,866 | 0 / 0 | 42.9 ms | 4 of 4 recovered, dark until released | 120, 0 failed | 0.7 MB | 304 ms |

Light development work went on beside it (other programs: 6 % of the computer on average, 14 % at most), so it is no isolated qualification.

## What is not there
- Colour wheels and gobos are knobs from 0 to 255; pictures of the gobos are not shown. Frost and iris are never sent.
- Effects use red, green and blue. White, amber and UV follow their own sliders.
- Reading a photo needs a Mac. Windows and Linux read PDF and text.
- Bars across two DMX lines: one fixture must fit on one line. Different fixtures may be on up to 256 lines.
- A show with segments cannot be opened by the Sunday version. It says so and changes nothing.
