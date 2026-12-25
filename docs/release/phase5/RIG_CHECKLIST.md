# Checklist at the lights: candidate d724be7

**Nothing here has been done yet with this version.** Only the owner fills this in, at the church, with someone watching the
heads. Until every "must" line passes, use Lightkey.

Installer: `PulseLightingPro-d724be7-RC-macOS-arm64.dmg`, SHA-256 `f4bc395f…87d5a9e9`.

Name: ________________  Date and time: ________________

| # | Must | Do this | It passes when | Pass / Fail | Notes |
|---|---|---|---|---|---|
| 1 | ✔ | Install the DMG, then run the command below | It prints `d724be7…` | | |
| 2 | ✔ | Open **Hardware** | The ENTTEC DMX USB Pro is listed, on universe 1 | | |
| 3 | ✔ | Open *RCN Houston Service 2026-12-27* | 8 lights at 1, 20, 39, 58, 77, 96, 115, 134 and 12 scenes | | |
| 4 | ✔ | Output ON while in blackout | Lights stay dark. **No head moves or resets** | | |
| 5 | ✔ | Release blackout. In **Fixtures** raise the dimmer of one light, then the next, through all 8 | Only that light answers each time | | |
| 6 | ✔ | On one light: only red, then green, blue, white | Each shows its own colour | | |
| 7 | ✔ | **LIVE › Group levels**: *Heads 1-4* off, then full | Only those four go dark and return. Write down which they are | | |
| 8 | ✔ | GO through all 12 scenes | All 8 match; fades are smooth, no jumps | | |
| 9 | ✔ | Watch *Fast praise* for one minute | Heads move gently and hit nothing | | |
| 10 | ✔ | Press `Esc` in the middle of a fade | Dark at once | | |
| 11 | ✔ | Press `Esc` during *Fast praise* | Dark at once | | |
| 12 | ✔ | Change one light's colour during a fade | That light holds; the others finish the fade | | |
| 13 | ✔ | Unplug the ENTTEC while a scene is on | Pulse says so | | |
| 14 | ✔ | While unplugged, press BLACKOUT and GO | Nothing comes back on | | |
| 15 | ✔ | Plug it back in | Lights stay **dark** until you release blackout and press GO | | |
| 16 | ✔ | Quit Pulse during a scene, open it again | Nothing lights by itself | | |
| 17 | ✔ | Aim and store Pulpit; update *Scripture reading* and *Sermon* | Both point at the pulpit | | |
| 18 | | Aim and store Choir; update *Choir ministration* | It points at the choir | | |
| 19 | ✔ | GO through the 12 scenes again, start to end | All correct, in order, no reset at any time | | |
| 19b | ✔ | Only if you add other lights (bars, PARs, front lights): add **one**, follow *Adding other lights* in `MIXED_FIXTURES.md`, raise its dimmer, then each colour, then press `Esc` | Only that light answers, colours are right, `Esc` makes it dark | | |
| 20 | | If ProPresenter runs on this Mac on Sunday: play a video in it while you GO through three scenes | Lights and video both stay smooth | | |
| 21 | ✔ | Quit Pulse, open Lightkey | Lightkey still controls the lights | | |

```bash
/Applications/PulseLightingPro.app/Contents/MacOS/PulseLightingPro --version
```

What the lights do right after the cable is pulled, or Pulse quits, depends on the box and the lights (hold or go dark).
Write down which: ________________

The tests that passed on 17 to 19 December stay on record in `docs/release/PHYSICAL_ACCEPTANCE_TESTS.md`, section 7. They were on
earlier versions: colours, pan and tilt, zoom, blackout on one head, groups and effects.

Accepted for Sunday:  yes / no    Signed: ________________
