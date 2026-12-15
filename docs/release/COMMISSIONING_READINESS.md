# Commissioning readiness: Mac Mini rig (8 × 19-channel heads)

Status at commit after 88d31ed: **not ready to arm.** Physical DMX output has never been armed for
this rig, and no RDM or DMX was sent for this report. Results are labelled **simulated** (software
only), **loopback** (real packets to this machine), or **physical** (none yet).

## 1. Channel 19 (Reset Zoom / Reset): investigation

### What the original Lightkey project stores

Source: *Ruach to Hybrid-PCL COLOR PICKER V2.lightkeyproj* (Lightkey 5.7.3), profile "Betopper
Mini 7x40W RGBW 4in1 Bee Eye LED Moving Head Light LM0740D copy", personality 1 (19 channels),
patched as MH25–MH32 at addresses 1–134. The decoded raw archive (NSKeyedArchiver) shows:

| Field | Raw | Decoded |
|---|---|---|
| Capability class | `LXCommandCapability` | Lightkey's class for commands (reset, lamp, service) |
| holdTime | 0.0 | no hold required |
| Setting 1 | range `$0 = 0`, `$1 = -12`, name "Reset Zoom" | 0–244 Reset Zoom |
| Setting 2 | range `$0 = -11`, `$1 = -1`, name "Reset" | 245–255 Reset |

Lightkey stores range ends as signed bytes (−12 = 244, −11 = 245, −1 = 255). Every multi-range
channel in the project decodes contiguously with this rule (each range starts at the previous end
+ 1; for example Static Effect 0–127, Zoom Rotation 0–127 / 128–190 / 191–192 / 193–255). So the
decoding is right.

### Pulse import against the Lightkey data

Pulse's imported profile matches the archive on all 19 channels: names, order, every documented
range (slot 19: `[0, 244, "Reset Zoom"], [245, 255, "Reset"]`), the intensity components (7–11)
and the protected slot (19). Two capabilities on one channel are merged correctly (LM0740 18-ch
slot 18: Off 0, Reset 240–244, Sound 245–249, Auto Run 250–255). Pulse leaves out two items, and
neither affects safety:

| Lightkey data | Pulse | Effect |
|---|---|---|
| Zoom minAngle 4°, maxAngle 45° | not kept | information only |
| PanTiltSpeed mode 1, transformation 1 | shown as "(Lightkey mode 1)", not interpreted | speed direction stays unknown |

**This is not an import-parser limitation.** Pulse reproduces exactly what the project says.

### Is it a real command range or a mis-classified capability?

The data cannot settle this. It is anomalous among the 17 command capabilities in both projects
supplied (Ruach and Church-Light):

| Profile (mode) | Reset channel ranges in Lightkey | Values with no command |
|---|---|---|
| **LM0740D copy (19 ch), the rig** | **0–244 Reset Zoom, 245–255 Reset** | **none** |
| LM0740D copy (51 ch), same profile | 251–255 Reset | 0–250 |
| LM0740 (18 / 12 ch) | 240–244 Reset (+ Off 0, Auto Run 245–255) | 1–239 |
| L1015 (7 / 13 / 43 ch) | 150–255 Reset | 0–149 |
| LB295 (16 ch) | 210–255 resets, lamp 100–105 / 200–205 | 0–99 and others |
| Boulder 19PCS (15–28 ch) | 70–74 Reset | 0–69, 75–255 |
| AML Mega Wash (26–321 ch) | 11–126 settings, 201–245 resets | 0–10, 127–200, 246–255 |

Only the rig's channel 19 gives every value a command, so no value of it is idle. A console cannot
avoid sending some value on a patched slot, so a literal reading means the heads would reset all the
time. That points to a profile authoring error: the no-function range was probably entered as a
command named "Reset Zoom". The same author's 51-channel mode of this profile puts Reset at
251–255 only. **This is an inference, not documentation.** The heads do not report it either: the
RDM list shows they do not support DEFAULT_SLOT_VALUE, and they return blank slot descriptions.

**Decision:** channel 19 stays **unresolved**. No value is proposed, and no chart from another
model is used. Pulse now flags this pattern for any fixture: "profile anomaly: its commands cover
every value 0–255…". It still refuses any slot-19 value without a cited source. The anomaly can be
resolved by:

1. the fixture's own DMX chart (a photo of the paper manual), or
2. a supervised observation authorized by the owner (for example the head's response to one held
   value), which is not authorized yet.

## 2. Safe-frame values: verified, suggested, unresolved

| Slot | Channel | Class | Value | Evidence |
|---|---|---|---|---|
| 7 | Dimmer | **Verified** | 0 | Intensity rule (Installation Output requires 0) |
| 8 | Red | **Suggested** | 0 | Declared intensity component; confirm 0 = off |
| 9 | Green | **Suggested** | 0 | as above |
| 10 | Blue | **Suggested** | 0 | as above |
| 11 | White (cool) | **Suggested** | 0 | as above |
| 1–4 | Pan, Pan fine, Tilt, Tilt fine | **Unresolved** (operator choice) | — | Rest position: no fault value exists. The saved config has 128 0 128 0, typed without a source |
| 5 | Pan/tilt speed | **Unresolved** | — | Direction of the scale is not documented |
| 6 | Zoom | **Unresolved** (operator choice) | — | Any value is valid |
| 12 | Linear CTO | **Unresolved** | — | Continuous, meaning of 0 not documented |
| 13 | Static Effect | **Unresolved** | — | Only 0–127 listed, without meaning |
| 14, 15 | Dynamic Effect, Effect Speed | **Unresolved** | — | Not documented; may start a built-in program |
| 16–18 | Background R, G, B | **Unresolved** | — | Not documented |
| 19 | Reset Zoom / Reset | **Unresolved, conflict** | — | Section 1 |

Defaults: the project's Defaults Preset stores none for MH25–MH32. The Mac's `installation.json`
(13 Dec) holds the values typed before the evidence review. Pulse loads it but marks it "typed
without sources", and it must be reviewed again.

**Protection:** slots 12–19 are never transmitted from programmer or controls. Installation Output
only transmits reviewed attributes inside reviewed ranges, so these slots stay at their safe-frame
value. The guided commissioning lists them as held and cannot pass or fail them (simulated tests:
`test_fixture_commissioning.py`).

## 3. Escape-key blackout: verification

The behaviour is the same as *Blackout / disarm*: the console blacks out, then an armed Installation
Output session is blacked out (safe frame queued) and closed.

| Scenario | Result | Kind |
|---|---|---|
| Focus in the main window | Blackout | simulated (test) |
| Focus on the fixture table (its own Esc clears the selection) | Selection cleared **and** blackout | simulated |
| Focus in a text field of a modal (grab) Pulse dialog | Blackout; text unchanged | simulated |
| Combobox drop-down list open | Blackout | simulated |
| Disarm fails (interface error) | **Fixed:** blackout still applied; COMMUNICATION FAULT shown; GO paused | simulated |
| GUI frozen (no submissions) | Esc cannot run; output watchdog sends the safe frame within about 0.5 s and stops | **loopback** (UDP) |
| Installed macOS app, real keyboard | not tested yet | — |

What the keyboard blackout **cannot** protect against:

- **Pulse not focused:** another app in front receives Esc.
- **System dialogs** (file open/save, alerts): on macOS and Windows these are native and Tk does not
  see Esc. Not verified on either platform.
- **Application freeze or crash:** Esc is never processed. A GUI-only stall is covered by the
  0.5 s watchdog. A frozen or killed process, an OS hang or a power loss is not. If the output
  thread stops without sending, the interface may keep repeating the last frame it received. This
  behaviour of the ENTTEC is not verified here.
- **USB failure** (cable pulled, interface crash): no DMX reaches the fixtures at all, and Pulse cannot
  send a blackout.
- **Fixtures holding their last state:** on DMX loss a fixture follows its own menu setting. Many
  hold the last frame, light and movement included. Check this on the fixture before testing.
- **Mechanical faults:** a head that keeps moving or resetting needs its mains power cut.

So the mains power switch, with a person standing at it, remains the final emergency stop. Esc and
*Blackout / disarm* are the first-line stops.

Watchdog side effect (expected on the Mac): a GUI stall over 0.5 s while armed trips the watchdog
into the safe frame and a fault. Earlier, the Fixtures tab took 3–4 s to draw on the Mac Mini. Until
that is re-measured on the installed build, do not switch tabs while armed.

## 4. What is verified, and how

| Item | Simulated | Loopback | Physical |
|---|---|---|---|
| Lightkey 19-ch profile import = archive | yes | — | — |
| Safe-frame classes, anomaly flag, source requirement | yes | — | — |
| Service/effect slots never transmitted | yes | — | — |
| Esc blackout focus states and failing disarm | yes | — | — |
| Watchdog safe frame on GUI freeze | — | yes (UDP) | — |
| 8-head show save/reopen, CPU 2.4 %, 63 MB (Linux) | yes | — | — |
| Mac install, GUI, CPU/RAM on the Mac | — | — | not done (Mac not linked) |
| ENTTEC identity (serial 02309643, fw 2.4) | — | — | seen on 13 Dec, before this build |
| Fixture identities (Jiawei LED WASH, 19 ch) | — | — | RDM list of 8 Dec only |

## 5. Before arming (open items)

1. Install the current macOS build on the Mac Mini and repeat section 4's Mac rows.
2. Confirm MH25's address (001) and 19-channel mode on its own display.
3. Resolve slots 1–6 and 12–18 (operator values with sources) and slot 19 (section 1).
4. Re-run Configure installation, so that no row is unresolved and sources are cited.
5. Check the heads' DMX-loss setting.
6. The owner authorizes arming for MH25 alone (see `MH25_TEST_PROPOSAL.md`), with only MH25 powered.
