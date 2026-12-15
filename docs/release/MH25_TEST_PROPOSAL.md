# MH25 first-fixture test: proposal for the owner's approval

Status: **proposal only. Physical DMX output is not authorized.** No RDM request and no DMX level
has been sent for this proposal. Every value below is what Pulse *would* send after the owner
approves the safe frame and authorizes arming.

Fixture: MH25 (first of MH25–MH32), universe 1, address 1, 19-channel personality, through the
ENTTEC DMX USB Pro serial 02309643 (firmware 2.4).

## 1. Safe frame: proposed values and the decisions they need

Values in the "Existing" column are those already stored in the Mac Mini's `installation.json`
(typed before the evidence review, with no sources). Nothing here is documented by the
manufacturer of these heads: no matching 19-channel manual has been found.

| Ch | Channel | Existing | Evidence class | Decision needed from the owner |
|---|---|---|---|---|
| 1, 2 | Pan, Pan fine | 128, 0 | Operator choice | Confirm centre (half of 540°) as the rest position |
| 3, 4 | Tilt, Tilt fine | 128, 0 | Operator choice | Confirm centre (half of 270°) as the rest position |
| 5 | Pan/tilt speed | 0 | Missing | Undocumented direction: on many such fixtures 0 is fastest. Confirm or choose a value from the chart |
| 6 | Zoom | 0 | Operator choice | Confirm |
| 7 | Dimmer | 0 | Verified (rule) | none |
| 8–11 | Red, Green, Blue, White | 0 | Suggested | Confirm 0 = emitter off |
| 12 | Linear CTO | 0 | Missing | Undocumented |
| 13 | Static Effect | 0 | Missing | Only 0–127 is listed, without meaning |
| 14, 15 | Dynamic Effect, Effect Speed | 0 | Missing | Undocumented; a wrong value may start a built-in program |
| 16–18 | Background R, G, B | 0 | Missing | Undocumented |
| 19 | Reset (protected) | 0 | Missing, conflict | See section 2 |

## 2. Channel 19: the reset-range discrepancy

- The Lightkey profile (author unknown, named "LM0740D copy") labels **0–244 "Reset Zoom"** and
  **245–255 "Reset"**. Taken literally, every value triggers a reset, which no controller could
  avoid sending. A label error is more likely.
- Charts of comparable fixtures put the reset in a small top range and give the rest as no
  function: the generic Spacelights 7×40 W 19-channel chart (0–244 no function, 245–255 reset),
  Betopper LM1940 and Amixled 19×40 (0–250 no function, 251–255 reset after 5 s), and Betopper
  LM0740 18-channel (0–239 no function). These are other models. They are pattern evidence, not
  documentation for these heads.
- The heads answer RDM, but they do not support DEFAULT_SLOT_VALUE and return blank slot
  descriptions, so they cannot settle it.

Pulse refuses slot 19 = 0 unless a source is cited. Options for the owner:

1. Photograph the paper manual's 19-channel table (settles it).
2. Cite the owner's operating history ("ran these heads in Lightkey with channel 19 at rest
   without resets") together with the comparable charts above, and accept the residual risk.
3. Keep output disarmed.

## 3. Proposed test values for MH25 (full 19-slot frames)

Ranges as currently reviewed on the Mac: Dimmer 0–255, Pan 0–65535, Tilt 8192–57343, RGBW 0–255,
Zoom 0–255. **Recommended for the first run:** narrow Pan and Tilt to 24576–40959 (about ±34° pan
and ±17° tilt around centre), so the first moves are small. Both variants are listed below.

Slots: 1 Pan, 2 Pan fine, 3 Tilt, 4 Tilt fine, 5 Speed, 6 Zoom, 7 Dimmer, 8 R, 9 G, 10 B, 11 W,
12–18 effects/background (held), 19 Reset (held).

| Step | Test | Frame (slots 1–19) | Expected behaviour |
|---|---|---|---|
| S1 | Arm at the safe frame | 128 0 128 0 0 0 **0** 0 0 0 0 0 0 0 0 0 0 0 0 | Dark. Head may travel to centre once. No reset cycle |
| I1 | Intensity 25 % | 128 0 128 0 0 0 **64** 0 0 0 **255** 0 … 0 | Dim white |
| I2 | Intensity 50 % | … **128** … **255** … | Brighter, no flicker |
| I3 | Intensity 100 % | … **255** … **255** … | Full white. Do not look into the beam |
| C1 | Red | … 128 **255** 0 0 0 … | Red only |
| C2 | Green | … 128 0 **255** 0 0 … | Green only |
| C3 | Blue | … 128 0 0 **255** 0 … | Blue only |
| C4 | White | … 128 0 0 0 **255** … | White only |
| MP25 | Pan ¼ | Reviewed: **64 0** · Narrowed: **112 0** | Pans 135° (narrowed: 34°) one way, stops |
| MP75 | Pan ¾ | Reviewed: **191 255** · Narrowed: **143 255** | Pans the other way, stops |
| MT25 | Tilt ¼ | Reviewed: **80 0** · Narrowed: **112 0** | Tilts about 51° (narrowed: 17°) |
| MT75 | Tilt ¾ | Reviewed: **175 255** · Narrowed: **143 255** | Tilts the other way |
| BZ0 / BZ1 | Zoom low / high | slot 6 = **0** / **255**, dimmer 128, white 255 | Beam narrows / widens (4°–45°) |
| E1, P1 | Effects, reset | not driven, held at the safe frame | Nothing happens |
| K1 | Blackout from full | dimmer 255, white 255, then **Esc** | Dark at once |
| S2 | Back to the safe frame | as S1 | Dark, centred |

Every movement and beam step also sends dimmer 128 and white 255 so that the beam is visible. All
other slots stay at the S1 values.

## 4. Important: arming addresses the whole universe

Installation Output reviews every patched fixture and sends the safe frame to all eight heads
when it arms. The guide then drives only MH25, but **MH26–MH32 also receive their safe frames**:
pan and tilt at centre and channel 19 at its approved value. For the first session, power only
MH25 (or connect only MH25 to the DMX line), so that only one head can move or reset.

## 5. Emergency stop procedure

1. **Esc** in any Pulse window, or *Blackout / disarm (Esc)* in Installation Output: dimmer 0,
   then the output session closes.
2. If Pulse does not respond: unplug the ENTTEC USB cable. The head then follows its own DMX-loss
   setting (unknown: hold last frame or blackout). Check this setting on the fixture menu first.
3. Movement or reset that will not stop: switch off the fixture's mains power. Keep a person at
   the power switch for the whole test.

## 6. Remaining risks

| Risk | Effect | Mitigation |
|---|---|---|
| Channel 19 value undocumented for this fixture | Zoom or full reset when armed | Section 2; first run with only MH25 powered |
| Speed channel 5 direction unknown | Fast travel to centre on arm | Clear the area; narrowed ranges; power switch |
| Channels 12–18 at 0 undocumented | Built-in effect or colour may start | Watch S1; stop with Esc / power |
| Unknown DMX-loss behaviour | Head may hold the last look after a cable pull | Check the fixture menu before testing |
| Identity confirmed only by the 8 Dec RDM list (4 of 8 rows seen) | Wrong address or mode | Read address 001 and 19CH mode on MH25's own display |
| New build (Esc stop, guide, layout fixes) is verified only in simulation | Untested behaviour on the Mac | Install and test commit-built DMG on the Mac before arming |

## 7. Approval needed

- Safe-frame values for channels 1–6 and 8–18 as listed (or replacements with sources).
- A decision on channel 19 (section 2).
- Reviewed or narrowed pan/tilt ranges (section 3).
- Explicit authorization to arm Installation Output for MH25 alone, with the stop procedure above.
