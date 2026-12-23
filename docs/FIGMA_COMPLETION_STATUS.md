# Figma completion: status of `ui/figma-completion`

Code: `de968d6`. Not part of the Sunday candidate (`a096e8a`) and not in its installer.
Everything here was checked with **simulated or loopback output only**. Nothing was tested physically.

| Frame | Node | State |
|---|---|---|
| Fixtures | 85:1875, 85:2149 | Implemented: three cards over one inventory card with the position presets; "Mixed" for differing values |
| Visualizer | 86:2084 | Implemented: own heading, one toolbar row, inspector, stage layers as tick boxes, full-width saved views |
| Visualizer stage design | 88:1186 | Implemented earlier (`d49e7a6`) |
| Setup steps | 87:1807, 87:1904, 87:2143 | Implemented earlier on this branch |
| Component states | 88:1411 | Mixed pool tile, running cue block, empty states, equal-sized active keys. Effect layers and integration cards already had their states |

Other frames: see `RELEASE_CANDIDATE_STATUS.md`. Two are not exact there: Timeline (86:2426) and Settings (87:1531).

## Kept on purpose, although the frame differs

- Colours come from the app's theme, not the frame's blue. The frames say state colours use theme tokens.
- Saved views keep their thumbnails and their menu (update, rename, delete). The frame draws plain keys.
- The inspector keeps Fixture group and Stage layer as two fields, and shows the DMX footprint.
- Fixture controls keep their sliders and colour wheel. The frame draws keys for Beam, Gobo and the others.
- Position presets keep the app's own names and their "needs setup" marks.

## Also changed

- The freeze correction (`fix/caption-fit-freeze`) is merged into this branch.
- Inter is always used on macOS, also when Tk lists it late.
- The Patch map key counts how many names fit and shortens long ones.

## Known

- Effects is 18 px too wide at 1280 x 720, 100 %, with the owner's show. The candidate has this too.
- At 1280 x 720, 125 %, the fixture control cards are cramped: the pan/tilt pad and some swatches are cut.
