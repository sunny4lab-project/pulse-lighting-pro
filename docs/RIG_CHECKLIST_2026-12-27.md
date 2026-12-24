# Checklist at the lights: RCN Houston

**Nothing here has been done yet with this version.** Only the owner fills this in, at the church, with someone
watching the heads. Until every "must" line passes, Lightkey runs the service.

Installer: `PulseLightingPro-macOS-local.dmg`, version **a096e8a**, SHA-256 `adab6cf8…0fd7f`.
Name: ________________  Date and time: ________________

To see the version (this only prints it):

```bash
/Applications/PulseLightingPro.app/Contents/MacOS/PulseLightingPro --version
```

| # | Must | Do this | It passes when | Pass / Fail | Notes |
|---|---|---|---|---|---|
| 1 | ✔ | Install the DMG. Run the command below in Terminal | It prints `a096e8a…` | | |
| 2 | ✔ | Open the show "with positions" | 8 lights and 12 cues are listed | | |
| 3 | ✔ | Output ON while in blackout | Lights stay dark and still | | |
| 4 | ✔ | Release blackout, press GO | *Pre-service* fades in evenly on all 8 | | |
| 5 | ✔ | Press GO through all 12 cues | Colours match on all 8; fades are smooth, no jumps | | |
| 6 | ✔ | Watch *Praise* | Heads move gently and hit nothing | | |
| 7 | ✔ | Press `Esc` in the middle of a fade | Dark at once | | |
| 8 | ✔ | Press `Esc` during *Praise* | Dark at once | | |
| 9 | ✔ | Unplug the ENTTEC while a look is on | Pulse says so; Output goes off | | |
| 10 | ✔ | While unplugged, press BLACKOUT and GO | Nothing comes back on | | |
| 11 | ✔ | Plug it back in | Lights stay **dark** until you release blackout and press GO | | |
| 12 | ✔ | Quit Pulse during a look, open it again | Nothing lights by itself | | |
| 13 | ✔ | Aim and store Pulpit; update *Scripture reading* and *Sermon* | Both cues point at the pulpit | | |
| 14 | | Aim and store Choir and Stage | Each points where you want | | |
| 15 | ✔ | Run the 12 cues again, start to end | All correct, in order | | |
| 16 | ✔ | Quit Pulse, open Lightkey | Lightkey still controls the lights | | |

What the lights do right after the cable is pulled depends on the lights themselves (hold or go dark).
Write down which: ________________

Tests that already passed on 17–19 December stay valid as recorded in `release/PHYSICAL_ACCEPTANCE_TESTS.md`,
section 7. They were on earlier versions: colours, pan and tilt, zoom, blackout on one head, groups and effects.

Accepted for Sunday:  yes / no    Signed: ________________
