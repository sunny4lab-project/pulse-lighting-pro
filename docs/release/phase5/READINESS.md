# Production readiness report: Phase 5

24 December 2026 · candidate **`554a385`** (`554a38595c1503bfeec36012b8cfaa89fe1d25c3`) · branch `release/phase5`

## Verdict: ready for acceptance testing. Not ready for a service yet.

Everything that can be tested without the lights has passed. Four things are missing, and none of them is Claude's to give:

| Needed | Who | How |
|---|---|---|
| The supervised test at the lights, with this exact installer | Owner | `RIG_CHECKLIST.md`, about 45 minutes |
| Aiming the heads; no aim is stored | Owner | Service guide, section 5 |
| The independent test | Codex | `QA_FOR_CODEX.md` |
| Approval of the new look | Owner | `All pages side by side.pdf` |

**For Sunday 27 December:** if the checklist passes, use this version and its show. If anything fails or time runs out, use
**Lightkey**. `a096e8a`, the earlier working version, is kept in `rollback/`; it has not passed the test at the lights either.

## Results on this Mac (Mac mini, Apple M4, macOS 15.7.9)
| Check | Kind | Result |
|---|---|---|
| Unit tests | simulated | 623 run, 611 passed, 12 skipped, 0 failed |
| 13 check scripts | simulated, loopback | all passed; integrations 16 of 16 |
| Service show, every DMX value of 12 scenes | simulated | passed: exact on 8 heads; dark at once in every fade; the 72 channels nothing should drive, reset included, stayed at 0 |
| Program killed in a live show; 12 more times while saving | simulated | passed: show whole, unsaved edit recovered, starts dark |
| Phone and tablet remote | loopback, Chrome | passed |
| 34 combinations of screen, text size and theme | simulated | no cut or sideways content |
| Freeze sweep | simulated | passed; longest pause 0.7 s (was 1.9 s) |
| DMX timing, 8, 32, 128, 512 and 1,024 fixtures, quiet and busy | simulated, loopback | 0 late, 0 dropped; longest gap 54.3 ms (limit 60) |
| **Three-hour service rehearsal, this version** | simulated | **Passed:** 269,571 frames, 0 late, 0 dropped, longest gap 42.2 ms; 11 of 11 unplug recoveries; 359 blackout checks, 0 failed. `REHEARSAL.md` |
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

## What was fixed in this phase
Two faults that could make DMX frames late on a busy Mac, one on Windows; theme changes are five times faster; no keys are
hidden on small screens. Earlier in the phase: touching a control during a fade no longer stops the fade. All in `DEFECTS.md`.

## Files
| File | SHA-256 |
|---|---|
| `PulseLightingPro-554a385-RC-macOS-arm64.dmg` | `461bc831bb368ca7f92709df1b31bb8b3881f7bdae3b1d67f6d345d3ee2574b7` |
| `PulseLightingPro-554a385-RC-macOS-universal.dmg` | `e8b70cd7fbd5521a4ec28c27e20fad8121f318f52f1a33ffa67bd780e51b81a2` |
| `PulseLightingPro-554a385-PREVIEW-macOS.dmg` | `798aec2543145b09794c222131bd534a2b57a180b2bc651ee313953358b27f64` |
| Windows installer (GitHub zip) | `65492f2b41b9f1c2a8bb293231eeca3c20db8220409fe5df07cf0c3604d65ad1` |
| Windows portable (GitHub zip) | `f2b329b2f2cda109633511c55c71c0e199280f2f1a3db96bddcad3ccb4678349` |
| Ubuntu package (GitHub zip) | `fbe137a14605e6a0265a325b451793d985336262dcff432e4d668e40b71cb9e1` |
| Rollback `PulseLightingPro-a096e8a.dmg` | `adab6cf8044b228ed14ace52e60a87416e04094054d3a0ed70c9d895a1b0fd7f` |
| `RCN Houston Service 2026-12-27.json` | `787a2f4ce9e434e483ab24cb2853431c0fe9d57259d232cf86d31a266b92f2be` |

The Windows and Ubuntu files are on GitHub, run 51665329180, and need a GitHub sign-in to download. They were not opened on this Mac.
