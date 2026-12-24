# Approved Figma look: status of `ui/figma-visual`

**Awaiting the owner's approval. Not declared complete.** Separate branch from `ui/figma-completion`; the tested
service candidate (a096e8a) is untouched. Pictures: `docs/release/figma/visual-approval-1536.pdf`, the Figma frame on
the left and the app on the right, both 1536 x 1024, with the frames' own cues, fixtures and selection, output off.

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

## Current candidate
`1514719`: see `docs/release/rc-1514719/` (release notes, defects, QA instructions, rehearsal).

**No merge, release or acceptance before the owner's visual approval and Codex's independent test.**
