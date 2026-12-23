# Figma completion: status of `ui/figma-completion`

Code: `7b21039`. Not part of the Sunday candidate (`a096e8a`) and not in its installer.
Everything here was checked with **simulated or loopback output only**. Nothing was tested physically.

| Frame | Node | State |
|---|---|---|
| Fixtures | 85:1875, 85:2149 | Implemented: three cards over one inventory card with the position presets; "Mixed" for differing values |
| Visualizer | 86:2084 | Implemented: own heading, one toolbar row, inspector, stage layers as tick boxes, full-width saved views |
| Visualizer stage design | 88:1186 | Implemented earlier (`d49e7a6`) |
| Setup steps | 87:1807, 87:1904, 87:2143 | Implemented earlier on this branch |
| Timeline | 86:2426 | Implemented: heading with the selected cue, one transport row, six tracks with Markers, cue inspector with the fields stacked |
| Settings | 87:1531 | Implemented: Interface, Workstation & sign-in and Workspace layout over Window and Preview settings. No Density field (below) |
| Component states | 88:1411 | Mixed pool tile, running cue block, empty states, equal-sized active keys. Effect layers and integration cards already had their states |

Other frames: see `RELEASE_CANDIDATE_STATUS.md`.

## Kept on purpose, although the frame differs

- Colours come from the app's theme, not the frame's blue. The frames say state colours use theme tokens.
- Saved views keep their thumbnails and their menu (update, rename, delete). The frame draws plain keys.
- The inspector keeps Fixture group and Stage layer as two fields, and shows the DMX footprint.
- Fixture controls keep their sliders and colour wheel. The frame draws keys for Beam, Gobo and the others.
- Position presets keep the app's own names and their "needs setup" marks.

- Timeline: blocks are as long as their time, not all equal. The inspector also has Delay, the bank and executor,
  and the effects a cue recorded; in a window under 960 px high its fields go two in a row.
- Timeline: the Markers track replaces the Triggers track and the Cue markers card with its tick box. It shows
  when each cue fires and its wait or follow. The cue number is in the inspector and the heading.
- Settings: **Density** is drawn in the frame, but the application has no such setting, so no field is shown.
- Settings keeps 3D renderer, Save operator preferences and short explanations, which the frame does not draw.

## Also changed

- Rows that wrap keep the theme's colour. They were nearly black in Studio Light.
- Tick boxes that cannot be used no longer have a pale box behind them.

- The freeze correction (`fix/caption-fit-freeze`) is merged into this branch.
- Inter is always used on macOS, also when Tk lists it late.
- The Patch map key counts how many names fit and shortens long ones.

## Known

- Effects is 18 px too wide at 1280 x 720, 100 %, with the owner's show. The candidate has this too.
- At 1280 x 720, 125 %, the fixture control cards are cramped: the pan/tilt pad and some swatches are cut.
- Live is 2 % too wide at 1366 x 768, 125 %. It was so before Timeline and Settings were changed.

## Checks of `7b21039` on this Mac (23 December 2026)

- Simulated: 590 unit tests ran, 12 skipped, none failed. `verify_layout_settles.py`: 5,909 steps, no freeze.
- Simulated: small screens have only the Effects and Live widths listed above.
- Simulated: a show written by the previous revision opens the same.
- Loopback: `verify_integrations.py` 16/16.
- Physical: nothing. Serial ports were blocked in every run.
- Pages were compared with the frames from pictures the app drew of its own window.
