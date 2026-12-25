# Installing d724be7, and going back

First copy your show files and the settings folder somewhere safe. Settings are in `~/.config/PulseLightingPro` (Mac, Ubuntu)
or `%LOCALAPPDATA%\PulseLightingPro` (Windows).

| Computer | File | How |
|---|---|---|
| Mac with Apple chip | `PulseLightingPro-d724be7-RC-macOS-arm64.dmg` | Open it, drag the app to Applications, choose Replace. First start: right-click, **Open** |
| Mac with Intel chip | `…-RC-macOS-universal.dmg` | Same |
| Windows 10 or 11 | `PulseLightingPro-installer-windows-latest`, from the GitHub run | Unzip, run `PulseLightingPro-Windows-x64.exe`. If Windows warns: **More info**, **Run anyway** |
| Windows without installing | `PulseLightingPro-windows-latest`, same run | Unzip, start the program inside |
| Ubuntu 22.04 or 24.04 | `PulseLightingPro-installer-ubuntu-latest`, same run | `sudo apt install ./PulseLightingPro-Ubuntu-x64.deb` |

GitHub run: <https://github.com/sunny4lab-project/pulse-lighting-pro/actions/runs/51737979928>. Sign in, scroll to **Artifacts**. The files stay
there until 24 March 2027.

**Tested with the packaged Mac apps of `554a385`** (the version before this one; the settings code is the same) on a copy of the church's settings: `a096e8a`, then this version, again, the universal
version, back to `a096e8a`, and forward again. Shows, fixture profiles, hold values, accounts and preferences were identical
after each step.

## Going back
The version before this one, `554a385`, is in `rollback/` too. It opens the RCN Houston show and sends exactly the same light. It
cannot open a show that contains a light **without a dimmer channel**: remove such lights first, or stay on this version.

1. Press **BLACKOUT**, turn **Output** off, quit Pulse.
2. Open `rollback/PulseLightingPro-a096e8a.dmg` and drag the app to Applications, Replace.
3. Open the show. The older version opens *RCN Houston Service 2026-12-27* too. In it, touching a slider during a fade stops the
   fade; press **GO** or double-click the scene to finish it.
4. The version between them, `0b2c9ab`, is kept whole in `installers/phase5-0b2c9ab`. Prefer this version: that one can send
   frames late on a busy Mac.
5. If Pulse is not usable at all: quit it and open **Lightkey**. Never run both at once.
