# Production readiness report: Phase 5

24 December 2026 · candidate **`0b2c9ab`** (`0b2c9abaf997f94ef72a10b956fafc7ba7ff6e8e`) · branch `release/phase5`

## Verdict: ready for acceptance testing. Not ready for a service yet.

Everything that can be tested without the lights has passed. Four things are missing, and none of them is Claude's to give:

| Needed | Who | How |
|---|---|---|
| The supervised test at the lights, with this exact installer | Owner | `RIG_CHECKLIST.md`, about 45 minutes |
| Aiming the heads; no aim is stored | Owner | Service guide, section 5 |
| The independent test | Codex | `QA_FOR_CODEX.md` |
| Approval of the new look | Owner | `All pages side by side.pdf` |

**For Sunday 27 December:** if the checklist passes, use this version and its show. If anything fails or time runs out, use
**Lightkey**. `a096e8a`, the earlier candidate, is kept in `rollback/`; it has not passed the test at the lights either.

## Results on this Mac (Mac mini, Apple M4, macOS 15.7.9)
| Check | Kind | Result |
|---|---|---|
| Unit tests | simulated | 616 run, 604 passed, 12 skipped, 0 failed |
| 13 check scripts | simulated, loopback | all passed; integrations 16 of 16 |
| Service show, every DMX value of 12 scenes | simulated | passed: exact on 8 heads; dark at once in every fade; the 72 channels nothing should drive, reset included, stayed at 0 |
| Program killed in a live show; 12 more times while saving | simulated | passed: show whole, unsaved edit recovered, starts dark |
| Phone and tablet remote | loopback, Chrome | passed |
| 34 combinations of screen, text size and theme | simulated | no cut or sideways content |
| Freeze sweep | simulated | passed; longest pause 1.9 s, on a theme change |
| DMX timing, 8, 32, 128, 512 and 1,024 fixtures, quiet and busy | simulated, loopback | 0 late, 0 dropped; longest gap 55.3 ms (limit 60) |
| **Three-hour service rehearsal** | simulated | REHEARSAL |
| Mac installers: start, Intel start through Rosetta | packaged | passed |
| Upgrade, reinstall, go back, forward again | packaged, copied settings | shows, profiles, holds, accounts and preferences unchanged |
| Windows and Ubuntu: tests, build, install, start | GitHub machines | passed |
| GitHub's shared Mac | GitHub machine | 1 timing test fails; that machine cannot keep time itself (defect 12) |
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
Touching a control during a fade no longer stops the fade for all lights; `DEFECTS.md` has the rest.

## Files
| File | SHA-256 |
|---|---|
| `PulseLightingPro-0b2c9ab-RC-macOS-arm64.dmg` | `71040eb5443f570604d67d9b438e7d63c257537138e608ac59f515616b7a3439` |
| `PulseLightingPro-0b2c9ab-RC-macOS-universal.dmg` | `51c55299971787c22226a08ff5f893cb16563f76109e2deed5b2ceb4bf7f136c` |
| `PulseLightingPro-0b2c9ab-PREVIEW-macOS.dmg` | `5239ad5cc08d04e3924cf20284cce23f27944fac76486ba8019dffa8a940f418` |
| Windows installer (GitHub zip) | `6431806ec4e523131f072f9d22d207b62d66adf087c7e426a1c9e38059da17c0` |
| Windows portable (GitHub zip) | `9c788e3c56d5cbf27625c3791de5acf89cdb3a0ac93d41c6f877102a0f414c3d` |
| Ubuntu package (GitHub zip) | `9db81c84d66cf58c12562554e1acff880ec78fc552441254154b2450aecd8123` |
| Rollback `PulseLightingPro-a096e8a.dmg` | `adab6cf8044b228ed14ace52e60a87416e04094054d3a0ed70c9d895a1b0fd7f` |
| `RCN Houston Service 2026-12-27.json` | `787a2f4ce9e434e483ab24cb2853431c0fe9d57259d232cf86d31a266b92f2be` |

The Windows and Ubuntu files are on GitHub, run 51621744828, and need a GitHub sign-in to download. They were not opened on this Mac.
