# Approved Figma look: status of `ui/figma-visual`

**Awaiting the owner's approval. Not declared complete.** Separate branch from `ui/figma-completion`; the tested
service candidate (a096e8a) is untouched. Pictures: `docs/release/figma/visual-approval-1536.pdf`, the Figma frame on
the left and the app on the right, both 1536 x 1024, simulated show, output off.

The Effects frame (53:1120) sets colours, type, cards with a ruled title, one-piece setting rows, icons, buttons,
sliders and graphs for every page. Each page's arrangement comes from its own frame (80:1036, 80:1358, 80:1485, 85-88).

## Different from the frames on purpose
- Colours on the other pages follow Effects (navy and cyan), not each frame's own palette.
- Effects keeps the side menu and the Live / Program / Setup row instead of the frame's top menu, so GO, HOLD, STOP,
  Master, Output and Blackout are on screen on every programming page.
- The stage preview is drawn from the real fixtures and levels, not the frame's illustrative photograph.
- Controls the frames leave out are kept (for example Pixel Map, Favorite looks, Limits, bank and master settings).
- Live has no ruled card titles: its own frame has none, and the keys need the height.
- At 1280 x 720 Programmer folds its executors, as frame 85:1684 does.

## Known
- Fixtures scrolls sideways at 1280 x 720 with 150 % text.
- Windows has not been run. Nothing on this branch has been tested on physical fixtures.

## Checks (macOS, Apple M4, 23 December 2026)
- Unit tests: 601 run, 589 passed, 12 skipped, 0 failed (one file rerun on 3b5be75 after a missing test import).
- 13 check scripts passed (simulated and loopback only): show compatibility, live show, restart, settings, integrations 16/16.
- No-freeze sweep on adf6580: 18 of 18, 11,818 steps; longest pause while resizing 0.55 s, on a text-size or theme
  change 1.8 s. Only packaging and the USB listing changed afterwards.
- DMX timing from the preview build (mock USB, loopback), 8 to 1,024 fixtures: 0 late, 0 write errors, longest gap 55.5 ms.
- Listing USB devices paused every thread for 20-37 ms each 16 s (fork). Fixed; the earlier versions have the shorter form.
- The 110-minute rehearsal was not repeated on this branch.
- Physically verified: nothing on this branch.

## Preview installer
`PulseLightingPro-macOS-PREVIEW-3b5be75.dmg`, built with `PREVIEW=1 packaging/build_local_macos.sh`, SHA-256
`4c2ff171a9488ef25286afbc6dc15c6ad9915df4101f09ce5cdc8e2e1d99afdf`.
A separate app, "Pulse Lighting Pro Preview", with its own identifier and settings folder. Ad-hoc signed, Apple Silicon.

**No merge, release or acceptance before the owner's visual approval and Codex's independent test.**
