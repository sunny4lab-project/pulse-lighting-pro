# Pulse Lighting Pro, interface release candidate 1514719

24 December 2026 · branch `ui/figma-visual` · code `1514719382525025a7d91a199b8c02b0f630fcce`

**State: release candidate for independent QA and the owner's visual approval. Not accepted, not merged, not production
ready. Sunday 27 December uses the separate service candidate `a096e8a`, which is unchanged.**

## Installers
| File | For | SHA-256 |
|---|---|---|
| `PulseLightingPro-1514719-RC-macOS-arm64.dmg` | Apple Silicon | `33f1e4c711914c8087aed427ce4ab3827844a3decd85cec4ec9fea45a74839bb` |
| `PulseLightingPro-1514719-RC-macOS-universal.dmg` | Apple Silicon and Intel | `8b3a8b49a79c8b70b5f68cec54788674282ab8e24fa025991c49088b352cfc3c` |
| `PulseLightingPro-1514719-PREVIEW-macOS.dmg` | Looking and trying beside the installed app (own name and settings) | `52e36f4072b871c30543359b6eedfdbef4887694c97b52814411b2d173107948` |
| `PulseLightingPro-installer-windows-latest.zip` (GitHub run 51614019098) | Windows x64 installer; its files' checksums are inside | zip: `d32a559aa0a08dbb88af41eb43c10c560272feb4ef040f9b52ba5f338f003ce5` |
| `PulseLightingPro-windows-latest.zip` (same run) | Windows x64 portable | zip: `c6d24e039e6f7666ff1abb362793cfd1fb7658106152e33022d9c51a1d74d844` |

The RC installers replace an installed Pulse Lighting Pro. Before Sunday, use only the PREVIEW. All are ad-hoc signed and
not notarized: the first start needs right-click, Open. The Windows build is not code-signed (SmartScreen asks) and reports
revision `dfd3be1`: the program code of 1514719 plus test and build files only. The universal build uses cryptography 48.0.1 (the newest for Intel).

## What changed since the preview 3b5be75
- **Reading:** body, buttons and fields 14 px, small notes 13, card titles 16, sections 17, page titles 28.
- **Controls:** larger buttons, fields, tables, tick boxes, slider handles and dials; console-style faders with a scale.
- **Status:** NOW and NEXT cue in the bar on every programming page; output green when on, amber while reconnecting;
  Blackout is a red key, full red with an outline while active; Live says on stage, held, fading or stopped.
- **Live:** next cue in amber, larger quick looks, playback state beside the keys at every text size.
- **Programmer:** larger tiles, dials, position pad, swatches and stage.
- **Fixtures:** one row of selection keys with a "Halves & order" menu, more inventory rows, no sideways scrolling.
- **Executors:** two rows of five where ten strips would be too narrow.
- **Stage (all previews):** fills its frame; trusses and moving heads drawn from the show; brighter beams. A beam now keeps
  its colour in every theme (cyan was lime in Graphite).
- **Visualizer:** eight standard cameras; larger saved views. **Stage design:** name and address tiles, trusses, targets.
- **DMX monitor:** larger values, lit channels. **Shows:** file, folder, saved or changed, autosaves, previous file.
- **Layouts** follow the window from 1280x720 to 2560x1440 at 100-200 % text.
- **Timing:** listing USB devices no longer pauses the program every 16 s (since 73380f6).

Show files, fixture profiles, settings and accounts keep their formats. No output, encoding or fault-handling code changed.

## Results on 1514719 (Church Mac mini, Apple M4, macOS 15.7.9)
| Check | Kind | Result |
|---|---|---|
| Unit tests | simulated | 611 run, 599 passed, 12 skipped, 0 failed |
| 13 check scripts, with old and current shows, settings, restart | simulated, loopback | all passed; integrations 16 of 16 |
| 21 page states at 5 window sizes x 5 text sizes, plus the other 4 themes at 2 sizes | simulated | 34 of 34 without cut or sideways content |
| No-freeze sweep | simulated | 18 of 18, 11,818 steps; longest pause 0.75 s resizing, 1.9 s on a theme or text change |
| DMX timing, 8 to 1,024 fixtures, quiet and loaded | mock USB, loopback | 0 late, 0 dropped, 0 write errors, longest gap 55.9 ms |
| Installers: image, signature, revision, 3 starts each; Intel start through Rosetta | packaged | passed |
| 110-minute service rehearsal | mock USB, loopback | passed: 164,681 frames, 0 late, 0 dropped, longest gap 43.3 ms, 163 blackout checks and 7 USB unplugs without failure |
| Windows: unit tests at 1920x1080, installer built, installed, started, check scripts on it | GitHub Windows machine, simulated | passed; one timing test passed on its second try (defect 11) |
| Linux: unit tests, package | GitHub machine, simulated | passed |
| Physical fixtures, a real Windows PC, a real Intel Mac | physical | **not tested** |
