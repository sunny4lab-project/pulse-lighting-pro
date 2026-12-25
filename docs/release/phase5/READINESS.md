# Production readiness report: Phase 5

25 December 2026 · candidate **`d724be7`** (`d724be738b62d7c064177afd1e7fce5540f459fe`) · branch `release/phase5`

## Verdict: ready for acceptance testing. Not ready for a service yet.

It replaces `554a385`. Codex found faults in that version's checks and in its fixture support; they are corrected here. **One long test is still to be
repeated on this exact version**, and four things are not Claude's to give:

| Needed | Who | How |
|---|---|---|
| **The three-hour rehearsal on this version** | Codex, 25 December, 02:55 to 06:15; Claude repeats it afterwards | `QA_FOR_CODEX.md`, row 7 |
| The supervised test at the lights, with this exact installer | Owner | `RIG_CHECKLIST.md`, about 45 minutes |
| Aiming the heads; no aim is stored | Owner | Service guide, section 5 |
| The independent test | Codex | `QA_FOR_CODEX.md` |
| Approval of the new look | Owner | `All pages side by side.pdf` |

**For Sunday 27 December:** if the checklist passes, use this version and its show. If anything fails or time runs out, use
**Lightkey**. `a096e8a`, the earlier working version, is kept in `rollback/`; it has not passed the test at the lights either.

## Results on this Mac (Mac mini, Apple M4, macOS 15.7.9)
| Check | Kind | Result |
|---|---|---|
| Unit tests | simulated | 651 run, 0 failed; the same on GitHub's Windows, Mac and Ubuntu computers |
| Church's show compared with `554a385`: 3 show files, every scene, level, group and blackout | simulated | 7,800 DMX frames, byte for byte the same |
| Mixed installation: 21 lights of 7 kinds, 2 universes | simulated | each light answers alone, on its own channels only; dark in blackout; overlaps refused; saved and reopened the same |
| 17 check scripts | simulated, loopback | all passed; integrations 16 of 16 |
| Service show, every DMX value of 12 scenes | simulated | passed: exact on 8 heads; dark at once in every fade; the 72 channels nothing should drive, reset included, stayed at 0 |
| Program killed in a live show; 12 more times while saving | simulated | passed: show whole, unsaved edit recovered, starts dark |
| Phone and tablet remote | loopback, Chrome | passed |
| 34 combinations of screen, text size and theme | simulated | no cut or sideways content |
| Freeze sweep | simulated | passed; longest pause 0.7 s (was 1.9 s) |
| DMX timing, 8, 32, 128, 512 and 1,024 fixtures, quiet and busy | simulated, loopback | 0 late, 0 dropped; longest gap 54.3 ms (limit 60) |
| **Three-hour service rehearsal** | simulated | **Open for this version.** Passed on `554a385`: 269,571 frames, 0 late, 0 dropped, 11 of 11 unplug recoveries, 359 blackout checks. `REHEARSAL.md` |
| Beside presentation software (a stand-in, not ProPresenter) and at overload | simulated | 0 late; video kept 60 pictures a second. `REHEARSAL.md` |
| Mac installers: start, Intel start through Rosetta | packaged | passed |
| Upgrade, reinstall, go back, forward again | packaged, copied settings | shows, profiles, holds, accounts and preferences unchanged |
| Windows and Ubuntu: tests, build, install, start | GitHub machines | passed |
| Mac: tests and build on GitHub's Apple-chip Mac | GitHub machine | passed, for the first time. Why it failed before, and what is left on an Intel Mac: `TIMING.md` |
| **The church's lights** | **physical** | **not tested with this version** |

Earlier physical results (17 to 19 December, earlier versions) are kept in `../PHYSICAL_ACCEPTANCE_TESTS.md`, section 7: colours,
pan, tilt, zoom, blackout on one head, groups, single heads and effects. Which function has which kind of proof: `FUNCTIONS.md`.

## The service show
`RCN Houston Service 2026-12-27.json`, a new file. The owner's shows were not changed.
- The 8 heads, addresses and corrected colour channels are identical to the owner's show. The one difference is the group
  name: *Heads 1-4* and *Heads 5-8*, by address.
- 12 scenes with their own fades, 12 colours, 4 brightness steps. *Fast praise* moves the heads; no other scene does.
- Every head keeps its straight-ahead aim, because no real position was ever stored.

## What changed since 554a385
- RGB, RGBW and RGBA lights **without a dimmer channel** work: Pulse dims their colours. Amber and UV can be sent, but have no knob yet.
- **Setup › Patch › + Add lights**: lights that cannot be found over the cable can now be added by hand. Before, there was no way.
- The rehearsal's verdict is strict, the run reserves the computer, and a run on a busy computer does not count.
All in `DEFECTS.md`. What other lights can and cannot do: `MIXED_FIXTURES.md`.

## Files
| File | SHA-256 |
|---|---|
| `PulseLightingPro-d724be7-RC-macOS-arm64.dmg` | `f4bc395fba08e9315b714b3e2cb38d1852153e2447e9d61f97172a5787d5a9e9` |
| `PulseLightingPro-d724be7-RC-macOS-universal.dmg` | `7170031b503babc45ec03dc9c63d8c46e3ab7acb3dc995b4c89839686ddb6ba9` |
| Windows installer (GitHub zip) | `f6b97ec4cc28196632d93cb55ef17134a4d0148c91e173ff33ba4dfe16b5f926` |
| Windows portable (GitHub zip) | `0a96b58b7a4d35e029160e7a315446542e0027b1db36d29213cc612ef5729ede` |
| Ubuntu package (GitHub zip) | `77ab8c9cf0703b75ff4215ad1d0ac0f05c991c01bfc416ec3c53014dbf9078a8` |
| Rollback `PulseLightingPro-554a385-RC-macOS-arm64.dmg` | `461bc831bb368ca7f92709df1b31bb8b3881f7bdae3b1d67f6d345d3ee2574b7` |
| Rollback `PulseLightingPro-a096e8a.dmg` | `adab6cf8044b228ed14ace52e60a87416e04094054d3a0ed70c9d895a1b0fd7f` |
| `RCN Houston Service 2026-12-27.json` (unchanged) | `787a2f4ce9e434e483ab24cb2853431c0fe9d57259d232cf86d31a266b92f2be` |

The Windows and Ubuntu files are on GitHub, run 51737979928, and need a GitHub sign-in to download. They were not opened on this Mac.
