# Physical acceptance tests: Mac Mini rig (8 × 19-channel moving heads)

Status: **partly run on physical output by the owner** (17 Dec 2026, supervised; confirmed again in the
Phase 4 brief, 19 Dec 2026). Section 7 records what the owner reported. Claude did not observe the
fixtures: every physical result below is the owner's report. Tests not listed in section 7 are not run.
Every test below needs the owner's explicit authorization for supervised hardware testing, an
operator signed in as Lighting Engineer or Administrator, and a person watching the fixtures.

Rig under test (from the original Lightkey project *Ruach to Hybrid-PCL COLOR PICKER V2*, Lightkey
5.7.3, and the Mac Mini's `installation.json`):

| Item | Value |
|---|---|
| Interface | ENTTEC DMX USB Pro, serial 02309643, firmware 2.4, universe 1 |
| Fixtures | MH25–MH32, RDM manufacturer Jiawei (009B), model "LED WASH", personality 1 of 2, 19 channels |
| Addresses | 1, 20, 39, 58, 77, 96, 115, 134 (universe 1) |
| Profile | "Betopper Mini 7x40W RGBW 4in1 Bee Eye LED Moving Head Light LM0740D copy", 19-channel |

## 1. Channel map and safe-frame evidence

Recovered exactly from the Lightkey profile (every capability and range it stores). The project's
Defaults Preset was read: it stores **no default values** for MH25–MH32.

| Ch | Function (Lightkey capability) | Documented ranges | Safe value | Evidence class |
|---|---|---|---|---|
| 1 | Pan | 0–255 continuous | — | Missing: operator's rest position |
| 2 | Pan fine | 0–255 | — | Missing: operator's rest position |
| 3 | Tilt | 0–255 continuous | — | Missing: operator's rest position |
| 4 | Tilt fine | 0–255 | — | Missing: operator's rest position |
| 5 | Pan/tilt speed (Lightkey mode 1) | 0–255 | — | Missing |
| 6 | Zoom (4°–45°) | 0–255 | — | Missing: operator's choice |
| 7 | Dimmer | 0–255 | 0 | Verified (intensity rule) |
| 8–11 | Red, Green, Blue, Cool white | 0–255 each | 0 | Suggested: confirm against the chart |
| 12 | Linear CTO (custom) | 0–255 continuous | — | Missing: needs the chart |
| 13 | Static Effect (custom) | only 0–127 documented | — | Missing: needs the chart |
| 14 | Dynamic Effect (custom) | 0–255 | — | Missing: needs the chart |
| 15 | Effect Speed (custom) | 0–255 | — | Missing: needs the chart |
| 16–18 | Background R, G, B (custom) | 0–255 | — | Missing: needs the chart |
| 19 | Reset (command, **protected**) | 0–244 "Reset Zoom", 245–255 "Reset" | — | Missing: every value is documented as a command; a value needs a cited source |

No values were guessed. Channels 1–6 are positions and beam size the operator chooses. Channels
12–19 need the fixture's own DMX chart (photo of the paper manual or the seller's listing). On
slot 19 Pulse refuses any value without a cited source, because the profile labels the whole range
as a reset command.

## 2. Preconditions (all must hold before arming)

1. Owner authorization for supervised testing recorded (name, time).
2. Pulse open with the saved show `Documents/Light-Preset.json`; 8 fixtures at the addresses above.
3. Hardware Manager: ENTTEC detected, identity verified, assigned to universe 1. Automatic RDM
   discovery off.
4. Installation Output → Configure installation: every slot of every head resolved (no Missing or
   Suggested left), sources cited for operator-entered values; transmitted attributes and ranges
   reviewed (Dimmer, Pan, Tilt, Red, Green, Blue, White, Zoom).
5. Console in blackout. People clear of the heads' movement range.

## 3. Single-fixture tests (Installation Output → Commission fixtures (guided), One fixture)

Run on **MH25 first**, with the other seven at their safe frames. Arm at safe frame, then Enable
levels. Each step is applied by the guide; the observer records Pass or Fail.

| Step | Test | Expected | Pass criterion |
|---|---|---|---|
| S1 | Dark at the safe frame | Dark, not moving | No light, no movement, no reset cycle |
| I1–I3 | Intensity 25 / 50 / 100 % (white) | Even rise | No flicker, no colour shift |
| C1–C4 | Red, Green, Blue, White only | Single emitter colour | Only that colour lights |
| MP25, MP75 | Pan to ¼ and ¾ of the reviewed range | Smooth move, stop | No jitter, no end-stop knock |
| MT25, MT75 | Tilt to ¼ and ¾ of the reviewed range | Smooth move, stop | As above |
| BZ0, BZ1 | Zoom low end, high end | Beam narrows / widens | Visible and stable |
| E1 | Effects (ch 5, 12–18) | **Held, not driven** | No built-in program starts |
| P1 | Reset (ch 19) | **Held, not driven** | The head never re-homes during the test |
| K1 | Emergency blackout from full | Dark at once | Under one second, no residual output |
| S2 | Back to the safe frame | Dark, parked | Matches S1 |

## 4. Group tests (Commission fixtures (guided), Group → All reviewed fixtures)

| Step | Test | Pass criterion |
|---|---|---|
| A1–A8 | Address check: one head at a time | Only the named head lights (proves the address and the patch order) |
| GI | All at 50 % | All eight light evenly |
| GR, GG, GB | All red, green, blue | Same colour on every head |
| GPan, GTilt | All pan / tilt to ¼ | Every head turns the same way by the same amount |
| GK | Group blackout | All dark at once |

## 5. Scenes, cues and recovery (Hardware acceptance checklist section C)

| Test | Pass criterion |
|---|---|
| Three cues with fades (Show Control) | Each cue reproduces; fades are smooth |
| Emergency blackout during a fade | Immediate dark |
| Unplug the ENTTEC while armed | Output fault shown, GO paused; heads follow their DMX-loss setting |
| Replug | Output stays disarmed; re-arm from blackout required |
| Disarm | Hardware Manager gets the port back |

## 6. Recording

Save the guide's record (Markdown or JSON) for each run. Results are tagged **Physical output
(armed, levels enabled)** or **Simulated (output disarmed)**. Only physical results count as
acceptance. A run is accepted when every drivable step passed on physical output.

## 7. Results recorded (owner-reported physical output)

Show: `Documents/Light-Preset-corrected.json` (the corrected copy; the original `Light-Preset.json`
is kept unchanged). Interface: ENTTEC DMX USB Pro, universe 1. Fixtures MH25–MH32.

| Step | Result | Source |
|---|---|---|
| S1 Dark at the safe frame | PASS: heads centred and went dark | Owner, 17 Dec, supervised |
| C4 White only | FAIL in the original profile: "White" lit **blue**. Owner approved remapping the colours in a corrected copy of the show (Red 9, Green 10, Blue 11, White 12; channel 8 unassigned; no Linear CTO). | Owner, 17 Dec |
| C1–C4 after the remap | PASS: colours matched on all eight heads | Owner, 17 Dec |
| MP / MT (first head) | PASS: pan and tilt | Owner, 17 Dec |
| BZ (first head) | PASS: zoom | Owner, 17 Dec |
| K1 Blackout (first head) | PASS | Owner, 17 Dec |
| GI, GR/GG/GB, GPan/GTilt | PASS: all eight heads lit, matched colours, panned and tilted together smoothly | Owner, 17 Dec |
| Individual fixture control | PASS | Owner, Phase 4 brief, 19 Dec |
| Pan / tilt | PASS | Owner, Phase 4 brief |
| Effects | PASS | Owner, Phase 4 brief |
| Group control | PASS | Owner, Phase 4 brief |
| A1–A8 address check, one head at a time | Not recorded separately | — |
| Section 5: cues with fades, blackout during a fade, unplug / replug, disarm | **NOT TESTED** on physical output | — |
| P1 Reset (ch 19) held | Not recorded (channel 19 was at 0; the owner reports Lightkey also runs with 0) | Owner, 15 Dec |

Open item: both fixture profiles in the settings folder (`fixture_profiles/`) still carry the
**original** mapping (Red 8 … White 11, Linear CTO 12). A head patched from the library would get the
mapping that lit blue for white. Pulse now asks at patch time when a show's tested mapping and the
library profile differ (it offers the show's mapping). The library files were not changed: correcting
them is the owner's decision.
