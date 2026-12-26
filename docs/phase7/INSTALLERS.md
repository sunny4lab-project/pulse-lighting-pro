# Trial 7 installers

**A trial, not for services.** It installs beside the version used on Sunday, as "Pulse Lighting Pro Trial 7", with settings and shows of its own. It starts
empty, in blackout, with Output off, and never looks for RDM lights by itself. It can still send real DMX when somebody assigns an interface and switches
Output on: only do that supervised, and never while the Sunday version or Lightkey is using the same interface.

| System | File | Code | SHA-256 | Where |
|---|---|---|---|---|
| macOS, Apple processors | `PulseLightingPro-Trial7-macOS-arm64.dmg` | `d0c3343` | `6ac37a432a12ebeb18a9ff9b4d9faab2de663b0478341e45d4b2926db8800c55` | In the delivery folder on the church's Mac |
| Windows 10 and 11, 64 bit | `PulseLightingPro-Trial7-Windows-x64.exe` | `4ea094f` | `891a7f6f50a09c1ec723ae1257cacd2a2fdfa070207349c941c85b8dc399bdd1` | GitHub, run 51999201492, `trial7-Windows` |
| Ubuntu, 64 bit | `PulseLightingPro-Trial7-Ubuntu-x64.deb` | `4ea094f` | `80a126979c27035fc703fcdc28f63f569c1acd60c8a05a7a2da6be2c102525c4` | the same run, `trial7-Linux` |

`4ea094f` differs from `d0c3343` only in the test tool `trace_window.py`; the program is the same. The GitHub files need a sign-in, and GitHub deletes them after
30 days, on 25 January 2027. Windows and Ubuntu were installed and started there by a test. The Mac app was started by its self-test, not installed on another Mac.

None is signed by Apple or Microsoft. On the first start macOS wants: System Settings, Privacy & Security, "Open Anyway". Windows wants: "More info", "Run anyway".
